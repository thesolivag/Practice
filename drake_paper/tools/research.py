#!/usr/bin/env python3
"""Filter / entry research for the DakeTradesFX '1:1' concept (honest, mechanical).

Usage:
  python tools/research.py train   # diagnostics + full grid on TRAIN, picks finalists by fixed rule
  python tools/research.py test    # evaluates the frozen finalists ONCE on TEST (+GBPUSD, martingale)
  python tools/research.py meta    # post-hoc: whole grid on TEST vs TRAIN (rank correlation; selects nothing)
  python tools/research.py all     # train, test, meta in that order
Env: RESEARCH_GRID_OUT (train grid csv), RESEARCH_FINALISTS (frozen finalists json); default findings/.

Conventions
  * Chart clock = UTC+1 fixed. All times below are chart time. Day = chart midnight to midnight.
  * Costs: XAUUSD 0.25 price round trip, GBPUSD 0.00012 (half entry, half exit) -> r is net.
  * TRAIN = 2025-06-01..2026-06-30, TEST = 2026-07-01..2026-12-04 (by chart day).
  * 1R = distance entry -> stop. Max 4 trades/day per config. All trades flat at 17:00 chart.
  * Intrabar ambiguity is resolved against us (SL before TP in the same M1 bar; on a limit-fill
    bar only the SL can be hit).

Entry models (signal = tf-bar close beyond high/low of previous N tf bars, inside the window):
  break   market at the signal close.                          SL = far side of range (+buffer)
  retest  limit at the broken edge, 30 min, cancelled if 1R target trades first.
  fib50 / fib618  limit at 50% / 61.8% retrace of the impulse (range far side -> running extreme
          since the break), 60 min.
Targets: 1R, 2R, eod (no target, SL or 17:00 exit = 'ride the trend').

Daily bias filters (all known at 08:00 chart, i.e. at the close of the 07:00 H1 candle):
  none      no filter
  prevH1    direction of the 07:00 H1 candle
  mss07     07:00 H1 candle body-closes beyond the last confirmed H1 fractal swing (k=2): its direction
  msswin    latest such H1 break in the 05:00-07:00 candles
  struct    H1 structure state (direction of the latest close beyond a swing), any age
  wick      07:00 H1 candle with >=50% upper wick -> sell, >=50% lower wick -> buy ('long way up = sellers')
  pd_cont / pd_rev   previous chart day's direction, continuation / reversal
  asia_rev  07:00 candle sweeps the Asian (00:00-07:00) high/low and closes back inside -> fade it
  asia_brk  07:00 candle closes beyond the Asian high/low -> follow it
Days where a bias filter gives no signal are not traded.
"""
from __future__ import annotations

import itertools
import json
import math
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTR = {
    "XAUUSD": dict(file="data/candles/XAUUSD_M1.csv.gz", cost=0.25),
    "GBPUSD": dict(file="data/candles/GBPUSD_M1.csv.gz", cost=0.00012),
}
OFFSET_MIN = 60
TRAIN = ("2025-06-01", "2026-06-30")
TEST = ("2026-07-01", "2026-12-04")
DAY_END = 17 * 60
MAX_ATT = 4
FINALISTS_FILE = os.environ.get("RESEARCH_FINALISTS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "findings", "research_finalists.json"))

BIASES = ["none", "prevH1", "mss07", "msswin", "struct", "wick",
          "pd_cont", "pd_rev", "asia_rev", "asia_brk"]
GRID = dict(bias=BIASES, entry=["break", "retest", "fib50", "fib618"], tf=[3, 5],
            lb=[4, 6, 10], wend=[9, 11], buf=[0.0, 0.1], tp=["1R", "2R", "eod"],
            minrisk_x=[0, 8])  # min stop = minrisk_x * round-trip cost


def dnum(s):
    return int(np.datetime64(s, "D").astype(np.int64))


# --------------------------------------------------------------------------- data
class Data:
    def __init__(self, sym, df=None, cost=None):
        """df: optional M1 frame (UTC 'time', open, high, low, close) instead of the CSV file."""
        self.sym = sym
        self.cost = INSTR[sym]["cost"] if cost is None else cost
        if df is None:
            df = pd.read_csv(os.path.join(ROOT, INSTR[sym]["file"]),
                             usecols=["time", "open", "high", "low", "close"], parse_dates=["time"])
        df = df.sort_values("time").drop_duplicates("time")
        self.t = df["time"].values.astype("datetime64[m]").astype(np.int64) + OFFSET_MIN
        self.o, self.h, self.l, self.c = (df[k].values.astype(float) for k in ("open", "high", "low", "close"))
        self.bars = {tf: self._resample(tf) for tf in (3, 5, 60)}
        self._days()

    def _resample(self, tf):
        key = self.t // tf * tf
        g = pd.DataFrame({"k": key, "o": self.o, "h": self.h, "l": self.l, "c": self.c}).groupby("k", sort=True)
        a = g.agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"))
        return dict(t=a.index.values.astype(np.int64), o=a.o.values, h=a.h.values, l=a.l.values, c=a.c.values)

    def _days(self):
        t, h, l = self.t, self.h, self.l
        day = t // 1440
        dfm = pd.DataFrame({"d": day, "o": self.o, "h": h, "l": l, "c": self.c})
        g = dfm.groupby("d")
        dd = g.agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"))
        dd["wd"] = (dd.index.values + 3) % 7
        # chart days carrying the Sunday-evening open are merged into nothing: keep Mon-Fri
        dd = dd[dd.wd < 5].copy()
        prev_c = dd.c.shift(1)
        tr = np.maximum(dd.h - dd.l, np.maximum((dd.h - prev_c).abs(), (dd.l - prev_c).abs()))
        dd["atr"] = tr.rolling(14).mean().shift(1)
        dd["pd_dir"] = np.sign(dd.c - dd.o).shift(1)
        H = self.bars[60]
        hidx = {v: i for i, v in enumerate(H["t"])}
        # H1 structure pass (fractal k=2, body-close breaks)
        n, k = len(H["t"]), 2
        ev = np.zeros(n, int)
        st = np.zeros(n, int)
        SH = SL = np.nan
        bSH = bSL = True
        state = 0
        hh, hl, hc = H["h"], H["l"], H["c"]
        for i in range(n):
            if not bSH and hc[i] > SH:
                ev[i], state, bSH = 1, 1, True
            elif not bSL and hc[i] < SL:
                ev[i], state, bSL = -1, -1, True
            st[i] = state
            j = i - k
            if j >= k:
                if hh[j] > hh[j - k:j].max() and hh[j] >= hh[j + 1:i + 1].max():
                    SH, bSH = hh[j], False
                if hl[j] < hl[j - k:j].min() and hl[j] <= hl[j + 1:i + 1].min():
                    SL, bSL = hl[j], False
        rows = {}
        for d in dd.index:
            base = d * 1440
            i7 = hidx.get(base + 420)
            if i7 is None or (base + 480) not in hidx:
                continue
            o7, h7, l7, c7 = H["o"][i7], hh[i7], hl[i7], hc[i7]
            rng = h7 - l7
            up_w, lo_w = h7 - max(o7, c7), min(o7, c7) - l7
            wick = 0
            if rng > 0:
                if up_w / rng >= 0.5 and up_w > lo_w:
                    wick = -1
                elif lo_w / rng >= 0.5 and lo_w > up_w:
                    wick = 1
            a0, a1 = np.searchsorted(t, [base, base + 420])
            if a1 - a0 < 60:
                continue
            AH, AL = h[a0:a1].max(), l[a0:a1].min()
            asia_rev = -1 if (h7 > AH and c7 <= AH and l7 >= AL) else (1 if (l7 < AL and c7 >= AL and h7 <= AH) else 0)
            asia_brk = 1 if c7 > AH else (-1 if c7 < AL else 0)
            evs = [ev[x] for x in (hidx.get(base + 300), hidx.get(base + 360), i7) if x is not None and ev[x] != 0]
            i8 = hidx[base + 480]
            # diagnostics: 08:00 H1 candle direction and 08:00->11:00 move
            m8, m11 = np.searchsorted(t, [base + 480, base + 660])
            rows[d] = dict(
                prevH1=int(np.sign(c7 - o7)), mss07=int(ev[i7]), msswin=int(evs[-1]) if evs else 0,
                struct=int(st[i7]), wick=wick,
                pd_cont=int(dd.pd_dir.get(d, 0) if not np.isnan(dd.pd_dir.get(d, np.nan)) else 0),
                asia_rev=asia_rev, asia_brk=asia_brk, atr=dd.atr.get(d, np.nan), asia_w=AH - AL,
                wd=int(dd.wd[d]), h1_08=int(np.sign(hc[i8] - H["o"][i8])),
                mv_8_11=(self.c[m11 - 1] - self.o[m8]) if m11 > m8 else np.nan)
        D = pd.DataFrame.from_dict(rows, orient="index")
        D["pd_rev"] = -D["pd_cont"]
        D["none"] = 0
        D["news"] = self._news_flags(D.index.values)
        self.D = D
        self.bias = {b: D[b].to_dict() for b in BIASES}

    def _news_flags(self, days):
        """Volatility-spike proxy for scheduled US data (12:30/13:30/14:00/15:00 UTC) and the
        London-morning slot (07:00/08:00 UTC). Uses the realised spike of that same day, i.e. it
        stands in for an economic calendar that would be known in advance."""
        t, h, l = self.t, self.h, self.l
        slots = [s + OFFSET_MIN for s in (420, 480, 750, 810, 840, 900)]
        vals = np.full((len(days), len(slots)), np.nan)
        for a, d in enumerate(days):
            for b, s in enumerate(slots):
                i0, i1 = np.searchsorted(t, [d * 1440 + s, d * 1440 + s + 5])
                if i1 > i0:
                    vals[a, b] = (h[i0:i1] - l[i0:i1]).sum()
        V = pd.DataFrame(vals, index=days)
        med = V.rolling(20, min_periods=10).median().shift(1)
        return ((V / med) >= 3.0).any(axis=1).astype(int).values


# --------------------------------------------------------------------------- engine
def _resolve(D, i0, i1, side, entry, sl, tp):
    """Walk M1 bars [i0, i1). Returns (exit_px, exit_time, result)."""
    if i1 <= i0:
        return None
    lo, hi = D.l[i0:i1], D.h[i0:i1]
    if side == 1:
        s, p = lo <= sl, hi >= tp
    else:
        s, p = hi >= sl, lo <= tp
    fs = int(np.argmax(s)) if s.any() else 10 ** 9
    fp = int(np.argmax(p)) if p.any() else 10 ** 9
    if fs == fp == 10 ** 9:
        return D.c[i1 - 1], D.t[i1 - 1] + 1, "time"
    if fs <= fp:
        return sl, D.t[i0 + fs] + 1, "sl"
    return tp, D.t[i0 + fp] + 1, "tp"


def run_config(D, cfg, days):
    tf, N = cfg["tf"], cfg["lb"]
    B = D.bars[tf]
    bt, bh, bl, bc = B["t"], B["h"], B["l"], B["c"]
    cost = D.cost
    minrisk = cfg["minrisk_x"] * cost
    rr = {"1R": 1.0, "2R": 2.0, "eod": None}[cfg["tp"]]
    bias_map = D.bias[cfg["bias"]]
    out = []
    for d in days:
        b = bias_map.get(d)
        if b is None:
            continue
        if cfg["bias"] != "none" and b == 0:
            continue
        base = d * 1440
        ws, we, de = base + 480, base + cfg["wend"] * 60, base + DAY_END
        j0 = np.searchsorted(bt, ws)
        j1 = np.searchsorted(bt, we - tf, "right")
        ide = np.searchsorted(D.t, de)
        t_free, att = ws, 0
        for j in range(max(j0, N), j1):
            if bt[j] < t_free:
                continue
            hi, lo = bh[j - N:j].max(), bl[j - N:j].min()
            side = 1 if bc[j] > hi else (-1 if bc[j] < lo else 0)
            if side == 0 or (b and side != b):
                continue
            width = hi - lo
            buf = cfg["buf"] * width
            sl = lo - buf if side == 1 else hi + buf
            tsig = bt[j] + tf
            i0 = np.searchsorted(D.t, tsig)
            if cfg["entry"] == "break":
                entry, ifill, fill_bar_sl = bc[j], i0, False
                risk = (entry - sl) * side
                if risk <= 0 or risk < minrisk:
                    continue
            else:
                exp = tsig + (30 if cfg["entry"] == "retest" else 60)
                iexp = min(np.searchsorted(D.t, exp), ide)
                ifill = None
                if cfg["entry"] == "retest":
                    entry = hi if side == 1 else lo
                    risk = (entry - sl) * side
                    if risk <= 0 or risk < minrisk:
                        continue
                    lo_s, hi_s = D.l[i0:iexp], D.h[i0:iexp]
                    f = (lo_s <= entry) if side == 1 else (hi_s >= entry)
                    cx = (hi_s >= entry + risk) if side == 1 else (lo_s <= entry - risk)
                    ff = int(np.argmax(f)) if f.any() else 10 ** 9
                    fc = int(np.argmax(cx)) if cx.any() else 10 ** 9
                    if ff < 10 ** 9 and ff <= fc:
                        ifill = i0 + ff
                    else:
                        t_free = D.t[i0 + min(fc, iexp - i0 - 1)] + 1 if iexp > i0 else exp
                        continue
                else:
                    frac = 0.5 if cfg["entry"] == "fib50" else 0.618
                    anchor = lo if side == 1 else hi
                    run = bh[j] if side == 1 else bl[j]
                    for kk in range(i0, iexp):
                        lim = run - frac * (run - anchor)
                        if (side == 1 and D.l[kk] <= lim) or (side == -1 and D.h[kk] >= lim):
                            ifill, entry = kk, lim
                            break
                        run = max(run, D.h[kk]) if side == 1 else min(run, D.l[kk])
                    if ifill is None:
                        t_free = exp
                        continue
                    risk = (entry - sl) * side
                    if risk <= 0 or risk < minrisk:
                        t_free = D.t[ifill] + 1
                        continue
                fill_bar_sl = True
            tp = entry + side * rr * risk if rr else (np.inf if side == 1 else -np.inf)
            if fill_bar_sl and ((side == 1 and D.l[ifill] <= sl) or (side == -1 and D.h[ifill] >= sl)):
                res = (sl, D.t[ifill] + 1, "sl")
            else:
                res = _resolve(D, ifill + (1 if fill_bar_sl else 0), ide, side, entry, sl, tp)
            if res is None:
                break
            px, tx, why = res
            r = ((px - entry) * side - cost) / risk
            att += 1
            out.append((d, att, side, entry, risk, r, why, int(D.t[ifill]), int(tx)))
            t_free = tx
            if att >= MAX_ATT:
                break
    return pd.DataFrame(out, columns=["day", "att", "side", "entry", "risk", "r", "why", "t_entry", "t_exit"])


# --------------------------------------------------------------------------- metrics
def stats(tr):
    if tr is None or len(tr) == 0:
        return dict(n=0)
    tr = tr.sort_values(["day", "att"])
    r = tr.r.values
    eq = np.cumsum(r)
    dd = float(np.max(np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq)) if len(eq) else 0
    mcl, cur = 0, 0
    for x in r:
        cur = cur + 1 if x <= 0 else 0
        mcl = max(mcl, cur)
    sd = r.std(ddof=1) if len(r) > 1 else np.nan
    mon = pd.to_datetime(tr.day, unit="D").dt.to_period("M")
    mm = tr.groupby(mon.values).r.sum()
    q = tr.groupby(pd.to_datetime(tr.day, unit="D").dt.to_period("Q").values).r.mean()
    return dict(n=len(r), win=100 * (r > 0).mean(), avgR=r.mean(), t=r.mean() / sd * math.sqrt(len(r)) if sd else 0,
                totR=r.sum(), ddR=dd, mcl=mcl, pos_months=f"{(mm > 0).sum()}/{len(mm)}",
                pos_q=f"{(q > 0).sum()}/{len(q)}", q_min=q.min())


def fmt(s):
    if s.get("n", 0) == 0:
        return "n=0"
    return (f"n={s['n']:4d} win={s['win']:5.1f}% avgR={s['avgR']:+.3f} t={s['t']:+.2f} tot={s['totR']:+6.1f}R "
            f"DD={s['ddR']:5.1f}R maxL={s['mcl']:2d} +mon={s['pos_months']} +q={s['pos_q']}")


def monthly(tr):
    m = pd.to_datetime(tr.day, unit="D").dt.to_period("M")
    g = tr.groupby(m.values).r
    return pd.DataFrame({"n": g.size(), "win%": (g.apply(lambda x: (x > 0).mean() * 100)).round(1),
                         "sumR": g.sum().round(2), "avgR": g.mean().round(3)})


def days_between(D, a, b):
    lo, hi = dnum(a), dnum(b)
    return [d for d in D.D.index if lo <= d <= hi]


# --------------------------------------------------------------------------- martingale
def martingale(D, cfg, days, mode):
    """Recover-and-flip, max 4 attempts, stake_k = (losses so far + 1)/1, stop at first win.
    mode 'next' : attempts are the config's own sequential signals (any direction).
    mode 'flip' : after a stop, immediately re-enter OPPOSITE at the stop price, same R distance,
                  TP 1R (what the Nov screenshots show)."""
    base = run_config(D, cfg, days)
    out = []
    for d, g in base.groupby("day"):
        g = g.sort_values("att")
        if mode == "next":
            seq = list(g.r.values)
        else:
            first = g.iloc[0]
            seq = [first.r]
            risk, cur_side, cur_entry = first.risk, first.side, first.entry
            ide = np.searchsorted(D.t, d * 1440 + DAY_END)
            last_why = first.why
            t_exit = first.t_exit
            while last_why == "sl" and len(seq) < MAX_ATT:
                stop_px = cur_entry - cur_side * risk
                istop = np.searchsorted(D.t, t_exit - 1)  # bar in which the stop traded
                cur_side, cur_entry = -cur_side, stop_px
                sl = cur_entry - cur_side * risk
                tp = cur_entry + cur_side * risk
                res = _resolve(D, istop + 1, ide, cur_side, cur_entry, sl, tp)
                if res is None:
                    break
                pxx, tx, why = res
                seq.append(((pxx - cur_entry) * cur_side - D.cost) / risk)
                last_why, t_exit = why, tx
        pnl, L, peak, n = 0.0, 0.0, 0.0, 0
        for r in seq[:MAX_ATT]:
            stake = L + 1.0
            peak = max(peak, stake)
            pnl += stake * r
            n += 1
            if r > 0:
                break
            L += stake * -r
        out.append(dict(day=d, pnl=pnl, att=n, peak=peak, allloss=all(x <= 0 for x in seq[:n]) and n == MAX_ATT))
    return pd.DataFrame(out)


def mart_report(md, label):
    eq = md.pnl.cumsum()
    dd = float((eq.cummax().clip(lower=0) - eq).max())
    months = pd.to_datetime(md.day, unit="D").dt.to_period("M").nunique()
    p4 = md.allloss.mean()
    per_month = 1 - (1 - p4) ** (len(md) / max(months, 1))
    lines = [f"{label}: days={len(md)} day_win%={100 * (md.pnl > 0).mean():.1f} avg/day={md.pnl.mean():+.3f}R "
             f"total={md.pnl.sum():+.1f}R losing_days={int((md.pnl <= 0).sum())} worst_day={md.pnl.min():.2f}R maxDD={dd:.1f}R "
             f"4-loss days={int(md.allloss.sum())} ({100 * p4:.1f}%/day) P(>=1 per month)={100 * per_month:.0f}% "
             f"peak stake={md.peak.max():.1f}u",
             f"   risk/unit to keep worst DD <10% acct: {10 / max(dd, 1e-9):.2f}%  (<50%: {50 / max(dd, 1e-9):.2f}%); "
             f"to survive one worst day at <=10%: {10 / max(-md.pnl.min(), 1e-9):.2f}%"]
    return "\n".join(lines), dict(dd=dd, worst=md.pnl.min(), p4=p4, pm=per_month)


# --------------------------------------------------------------------------- stages
_G = {}


def _work(cfg):
    D = _G["D"]
    tr = run_config(D, cfg, _G["days"])
    res = []
    for mode in ("first", "all"):
        t = tr[tr.att == 1] if mode == "first" else tr
        s = stats(t)
        if s["n"]:
            res.append(dict(cfg, mode=mode, **{k: s[k] for k in ("n", "win", "avgR", "t", "totR", "ddR", "mcl", "pos_q", "q_min")}))
    return res


def cfg_name(c):
    return f"{c['bias']}|{c['entry']}|{c['tf']}m|N{c['lb']}|08-{c["wend"]}|buf{c['buf']}|{c['tp']}|minR{c['minrisk_x']}x|{c['mode']}"


def diagnostics(D, days, label):
    X = D.D.loc[[d for d in days if d in D.D.index]]
    print(f"\n== Bias diagnostics ({label}, {D.sym}): does the 08:00 bias predict the 08:00 H1 candle / 08-11 move? ==")
    for b in BIASES[1:]:
        s = X[X[b] != 0]
        agree = (s[b] == s.h1_08).mean() * 100
        mv = (s[b] * s.mv_8_11 / s.atr).dropna()
        print(f"  {b:<9} days={len(s):3d}/{len(X)} agree_08H1={agree:5.1f}%  mean side*move(08-11)/ATR={mv.mean():+.3f} "
              f"(t={mv.mean() / mv.std() * math.sqrt(len(mv)):+.2f})")


def stage_train():
    D = Data("XAUUSD")
    days = days_between(D, *TRAIN)
    diagnostics(D, days, "TRAIN")
    keys = list(GRID)
    cfgs = [dict(zip(keys, v)) for v in itertools.product(*GRID.values())]
    _G.update(D=D, days=days)
    with Pool(os.cpu_count()) as p:
        rows = [r for rs in p.map(_work, cfgs, chunksize=8) for r in rs]
    R = pd.DataFrame(rows)
    R.to_csv(os.environ.get("RESEARCH_GRID_OUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "findings", "research_grid_train.csv.gz")), index=False)
    n_cfg = len(R)
    print(f"\n== Grid on TRAIN: {len(cfgs)} engine runs -> {n_cfg} configurations (first-trade-only + all-attempts) ==")
    print(f"   Expected max |t| of {n_cfg} independent null configs ~ {math.sqrt(2 * math.log(n_cfg)):.2f}")
    print(f"   Share of configs with avgR>0: {100 * (R.avgR > 0).mean():.1f}%;  t>2: {100 * (R.t > 2).mean():.1f}%;  "
          f"median avgR {R.avgR.median():+.3f}")
    print("\n   Marginal effect (median train avgR over all other settings):")
    for k in keys + ["mode"]:
        m = R.groupby(k).avgR.median().round(3).to_dict()
        print(f"     {k:<10} {m}")
    elig = R[(R.n >= 120) & (R.pos_q.str.split("/").map(lambda x: int(x[0]) >= int(x[1]) - 1))]
    print(f"\n   Top 15 by t (n>=120, at most one losing train quarter): {len(elig)} eligible")
    for _, r in elig.sort_values("t", ascending=False).head(15).iterrows():
        print(f"     {cfg_name(r):<62} n={r.n:4d} win={r.win:5.1f} avgR={r.avgR:+.3f} t={r.t:+.2f} DD={r.ddR:5.1f} q={r.pos_q}")
    # ---- finalists (fixed rule, declared before looking at TEST)
    fin = {}
    best = elig.sort_values("t", ascending=False).iloc[0]
    fin["F1_best_t"] = best
    his = elig[elig.bias.isin(["mss07", "msswin", "struct"]) & (elig.tp == "1R")]
    fin["F2_H1_MSS_read_1R"] = his.sort_values("t", ascending=False).iloc[0]
    simple = R[(R.bias == "none") & (R.entry == "break") & (R.tp == "1R") & (R.buf == 0) & (R.minrisk_x == 0) & (R["mode"] == "all")]
    fin["F3_plain_break_1R"] = simple.sort_values("t", ascending=False).iloc[0]
    out = {}
    for k, r in fin.items():
        c = {kk: (r[kk].item() if hasattr(r[kk], "item") else r[kk]) for kk in keys + ["mode"]}
        out[k] = c
        print(f"   FINALIST {k}: {cfg_name(c)}  train t={r.t:+.2f} avgR={r.avgR:+.3f} n={r.n}")
    # ---- regime filters on F1 (chosen on TRAIN only)
    c1 = out["F1_best_t"]
    tr = run_config(D, c1, days)
    tr = tr[tr.att == 1] if c1["mode"] == "first" else tr
    tr = tr.merge(D.D[["atr", "asia_w", "wd", "news"]], left_on="day", right_index=True)
    q_atr = tr.atr.quantile([1 / 3, 2 / 3]).values
    q_as = (tr.asia_w / tr.atr).quantile([1 / 3, 2 / 3]).values
    print(f"\n== Regime filters on F1 (TRAIN) ==  base: {fmt(stats(tr))}")
    filt = {
        "atr_low": tr.atr <= q_atr[0], "atr_mid": (tr.atr > q_atr[0]) & (tr.atr <= q_atr[1]), "atr_high": tr.atr > q_atr[1],
        "asia_narrow": tr.asia_w / tr.atr <= q_as[0], "asia_wide": tr.asia_w / tr.atr > q_as[1],
        "no_news": tr.news == 0, "news_only": tr.news == 1,
        "risk_gt_median": tr.risk > tr.risk.median(), "risk_le_median": tr.risk <= tr.risk.median(),
        **{f"dow{w}": tr.wd == w for w in range(5)},
    }
    n_reg = 0
    best_f, best_t = None, stats(tr)["t"]
    for k, m in filt.items():
        s = stats(tr[m])
        n_reg += 1
        print(f"   {k:<15} {fmt(s)}")
        if s["n"] >= 0.5 * len(tr) and s["t"] > best_t + 0.5 and not k.startswith("dow"):
            best_f, best_t = k, s["t"]
    print(f"   regime filters tried: {n_reg}; adopted (keeps >=50% of trades and t +0.5): {best_f}")
    if best_f:
        out["F4_F1_plus_" + best_f] = dict(c1, regime=best_f, q_atr=list(q_atr), q_as=list(q_as))
    out["_n_configs"] = int(n_cfg + n_reg)
    with open(FINALISTS_FILE, "w") as f:
        json.dump(out, f, indent=1, default=float)
    print(f"\nFrozen finalists -> {FINALISTS_FILE}; total configurations evaluated on TRAIN: {out['_n_configs']}")


def apply_regime(D, tr, c):
    if "regime" not in c:
        return tr
    tr = tr.merge(D.D[["atr", "asia_w", "wd", "news"]], left_on="day", right_index=True)
    k, qa, qs = c["regime"], c["q_atr"], c["q_as"]
    m = {"atr_low": tr.atr <= qa[0], "atr_mid": (tr.atr > qa[0]) & (tr.atr <= qa[1]), "atr_high": tr.atr > qa[1],
         "asia_narrow": tr.asia_w / tr.atr <= qs[0], "asia_wide": tr.asia_w / tr.atr > qs[1],
         "no_news": tr.news == 0, "news_only": tr.news == 1}.get(k)
    return tr[m] if m is not None else tr


def stage_test():
    fin = json.load(open(FINALISTS_FILE))
    n_cfg = fin.pop("_n_configs")
    print(f"Finalists frozen on TRAIN after {n_cfg} configurations. Each evaluated ONCE on TEST.")
    for sym in ("XAUUSD", "GBPUSD"):
        D = Data(sym)
        if sym == "XAUUSD":
            diagnostics(D, days_between(D, *TEST), "TEST")
        for k, c in fin.items():
            print(f"\n== {sym} {k}: {cfg_name(c)}{' + ' + c['regime'] if 'regime' in c else ''} ==")
            for lab, (a, b) in (("TRAIN", TRAIN), ("TEST ", TEST)):
                tr = run_config(D, c, days_between(D, a, b))
                tr = tr[tr.att == 1] if c["mode"] == "first" else tr
                tr = apply_regime(D, tr, c)
                print(f"   {lab} {fmt(stats(tr))}")
                if sym == "XAUUSD" and len(tr):
                    print(f"   {lab.strip()} monthly:\n" + monthly(tr).to_string().replace("\n", "\n   "))
            if sym == "GBPUSD" and c["minrisk_x"]:
                c0 = dict(c, minrisk_x=0)
                for lab, (a, b) in (("TRAIN", TRAIN), ("TEST ", TEST)):
                    tr = run_config(D, c0, days_between(D, a, b))
                    tr = tr[tr.att == 1] if c["mode"] == "first" else tr
                    print(f"   {lab} (sensitivity, no min-stop) {fmt(stats(tr))}")
    # martingale on F1 and F3 entries (XAUUSD)
    D = Data("XAUUSD")
    print("\n== Martingale (recover-and-flip, max 4 attempts, stake=(losses+1), stop at first win), XAUUSD ==")
    for k in ("F1_best_t", "F3_plain_break_1R"):
        c = dict(fin[k])
        c["tp"] = "1R"
        for mode in ("next", "flip"):
            for lab, (a, b) in (("TRAIN", TRAIN), ("TEST", TEST), ("ALL", (TRAIN[0], TEST[1]))):
                md = martingale(D, c, days_between(D, a, b), mode)
                txt, _ = mart_report(md, f"{k} [{mode}] {lab}")
                print(txt)


def stage_meta():
    """POST-HOC overfitting diagnostic (selects nothing): run the whole grid on TEST and compare
    with TRAIN. If train performance carried information, train and test t would correlate."""
    D = Data("XAUUSD")
    keys = list(GRID)
    cfgs = [dict(zip(keys, v)) for v in itertools.product(*GRID.values())]
    _G.update(D=D, days=days_between(D, *TEST))
    with Pool(os.cpu_count()) as p:
        T = pd.DataFrame([r for rs in p.map(_work, cfgs, chunksize=8) for r in rs])
    R = pd.read_csv(os.environ.get("RESEARCH_GRID_OUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "findings", "research_grid_train.csv.gz")))
    M = R.merge(T, on=keys + ["mode"], suffixes=("_tr", "_te"))
    print(f"== META (post-hoc, no selection): {len(M)} configs on TRAIN vs TEST ==")
    print(f"   Spearman(train t, test t) = {M.t_tr.rank().corr(M.t_te.rank()):+.3f}; "
          f"Spearman(train avgR, test avgR) = {M.avgR_tr.rank().corr(M.avgR_te.rank()):+.3f}")
    print(f"   share avgR>0: train {100 * (M.avgR_tr > 0).mean():.1f}%  test {100 * (M.avgR_te > 0).mean():.1f}%; "
          f"median avgR train {M.avgR_tr.median():+.3f} test {M.avgR_te.median():+.3f}")
    top = M.sort_values("t_tr", ascending=False)
    for k in (10, 50, 200):
        print(f"   top-{k} by train t: median test avgR {top.head(k).avgR_te.median():+.3f}, "
              f"share>0 {100 * (top.head(k).avgR_te > 0).mean():.0f}%")
    print("   Factor medians avgR (train -> test):")
    for k in keys + ["mode"]:
        g = M.groupby(k)[["avgR_tr", "avgR_te"]].median().round(3)
        print("     " + k + ": " + "; ".join(f"{i}: {a:+.3f}->{b:+.3f}" for i, (a, b) in g.iterrows()))


if __name__ == "__main__":
    os.chdir(ROOT)
    stage = sys.argv[1] if len(sys.argv) > 1 else "all"
    if stage in ("train", "all"):
        stage_train()
    if stage in ("test", "all"):
        stage_test()
    if stage in ("meta", "all"):
        stage_meta()
