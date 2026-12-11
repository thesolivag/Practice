"""PROFITABILITY backtest of the kk2 engine over the full price history, independent of Kevin's shown trades.

python3 -m kk2.replay.profit_eval [--out kk2/replay/out/profit_eval.json] [--md kk2/replay/out/profit_eval_tables.md]

Question: is OUR IMPLEMENTATION profitable on 26 pairs x 4 years of H1, and where may it mis-measure?  Nothing here scores against ground_truth.json.
Reuses ct_eval's full-history runner pattern (Pool(4), pickled per-pair cache keyed on params + engine source hash).

Engine configs run (all full history, 26 pairs):
  default   gate_mode=WD4                       (with-trend ladder only)
  base      gate_mode=counter_trend             (WT trades bit-identical to default - asserted; CT ladder added)   touch fill, stop-first
  tfirst    base + same_bar_priority=target     (optimistic same-bar resolution)
  thr01     base + fill_through_pips=0.1        (a limit fills only if price trades >= 0.1 pip BEYOND it; 0.1 pip = 1 price point)
  thr1      base + fill_through_pips=1.0
Everything else (costs, MFE, controls, exit variants) is computed post-hoc from the engine's trades and the H1 bars.

R convention: 1R = |fill price - stop|.  Costs (spread / slippage) are subtracted in R: spread_pips/risk_pips once per trade, slippage_pips/risk_pips per stop-type exit.
Bar-level facts: an H1 bar cannot order a stop and a target inside the same bar; every number is therefore reported stop-first (pessimistic) and target-first (optimistic).
"""
import argparse, json, os, pickle, hashlib, sys
from dataclasses import replace
from multiprocessing import Pool
import numpy as np
import pandas as pd

from kk2.engine.bars import load_h1
from kk2.engine.engine import Engine
from kk2.engine.entry import pip_size
from kk2.engine.levels import FRESH_STATES, SELL
from kk2.engine.params import PRE_ALIGN as DEFAULT   # pre-ENGINE_ALIGNMENT default (target_mode="nearest"), so the reports written with it reproduce
from kk2.replay import run_replay as RR

HERE = os.path.dirname(os.path.abspath(__file__))
PRICES, CACHE = RR.PRICES, RR.CACHE
PAIRS = sorted(f[:6] for f in os.listdir(PRICES) if f.endswith("_H1.csv.gz"))
CT = replace(DEFAULT, gate_mode="counter_trend")
CFG = {
    "default": DEFAULT,
    "base": CT,                                                   # as the engine is today (legacy gap-beyond-stop booking, +1R "stops")
    "fix": replace(CT, cancel_gap_beyond_stop=True),               # PRIMARY for everything downstream
    "tfirst": replace(CT, cancel_gap_beyond_stop=True, same_bar_priority="target"),
    "thr01": replace(CT, cancel_gap_beyond_stop=True, fill_through_pips=0.1),
    "thr1": replace(CT, cancel_gap_beyond_stop=True, fill_through_pips=1.0),
}
RNG = np.random.default_rng(20261205)

# ------------------------------------------------------------------ costs (assumption, retail-ECN-like round numbers; not measured from this data)
MAJORS = {"EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "AUDUSD", "NZDUSD", "EURGBP"}
WIDE = {"GBPJPY", "GBPAUD", "GBPCAD", "GBPCHF", "GBPNZD", "EURNZD"}


def spread_pips(pair, scen):
    if scen == "lo":
        return 0.5
    if scen == "hi":
        return 1.5
    return 0.7 if pair in MAJORS else 1.5 if pair in WIDE else 1.0       # "mid": by pair class
SLIP = 0.5          # pips adverse on every stop-type exit (limit entries / limit targets are not slipped)


# ------------------------------------------------------------------ engine runs
class ProfitEngine(Engine):
    """Engine + annotation only (flags are added AFTER the order is built, so engine behaviour is unchanged): nearest FRESH / any opposing
    key level between entry and target at order time, in R of the order's risk."""

    def _place(self, o, n):
        risk = abs(o.entry - o.stop)
        out = {}
        for grp, tfs in (("htf", ("D", "W", "M")), ("h4", ("4H",))):
            fresh, anyl = np.nan, np.nan
            for tf in tfs:
                bk = self.books.get(tf)
                if bk is None:
                    continue
                for lv in bk.all:
                    if lv.retired or lv.t_form > o.created_end:
                        continue
                    opp = (lv.role == SELL) if o.dir > 0 else (lv.role != SELL)
                    inside = (o.entry < lv.price < o.target) if o.dir > 0 else (o.target < lv.price < o.entry)
                    if not (opp and inside):
                        continue
                    d = abs(lv.price - o.entry) / risk
                    anyl = d if np.isnan(anyl) else min(anyl, d)
                    if lv.state_at(o.created_end) in FRESH_STATES:
                        fresh = d if np.isnan(fresh) else min(fresh, d)
            out[f"opp_fresh_{grp}_R"] = fresh
            out[f"opp_any_{grp}_R"] = anyl
        o.flags.update(out)
        super()._place(o, n)


def _key(p):
    return hashlib.sha1((repr(p) + RR._engine_hash() + "pe").encode()).hexdigest()[:10]


def run_pair(args):
    pair, p = args
    os.makedirs(CACHE, exist_ok=True)
    f = os.path.join(CACHE, f"pe_{pair}_{_key(p)}.pkl")
    if os.path.exists(f):
        return pair, pickle.load(open(f, "rb"))
    h1 = load_h1(os.path.join(PRICES, f"{pair}_H1.csv.gz"))
    e = ProfitEngine(pair, h1, p)
    res = e.run()
    tr = res.trades
    sig = res.signals
    out = {"trades": tr, "sig": sig,
           "ends": {tf: np.asarray(e.mtf[tf].end).astype("datetime64[ns]").astype("int64") for tf in ("4H", "D", "W", "M")},
           "storyB": {m.id: m.B for m in res.machines}}
    pickle.dump(out, open(f, "wb"))
    return pair, out


def run_all(names):
    jobs = [(pr, CFG[n]) for n in names for pr in PAIRS]
    with Pool(4) as pool:
        out = pool.map(run_pair, jobs)
    res, i = {}, 0
    for n in names:
        res[n] = {pr: out[i + k][1] for k, pr in enumerate(PAIRS)}
        i += len(PAIRS)
    return res


def trades_df(run):
    parts = []
    for pr in PAIRS:
        t = run[pr]["trades"]
        if t is None or len(t) == 0:
            continue
        t = t.copy()
        t["B"] = t["story"].map(run[pr]["storyB"])
        parts.append(t)
    d = pd.concat(parts, ignore_index=True)
    d["entry_time"] = pd.to_datetime(d["entry_time"], utc=True)
    d["exit_time"] = pd.to_datetime(d["exit_time"], utc=True)
    d["signal_time"] = pd.to_datetime(d["signal_time"], utc=True)
    d["risk"] = (d["entry"] - d["stop"]).abs()
    d["risk_pips"] = d.apply(lambda r: r["risk"] / pip_size(r["pair"]), axis=1)
    d["rr"] = (d["target"] - d["entry"]).abs() / d["risk"]
    d["year"] = d["entry_time"].dt.year
    d["ym"] = d["entry_time"].dt.strftime("%Y-%m")
    return d.sort_values("exit_time").reset_index(drop=True)


# ------------------------------------------------------------------ statistics helpers
def boot_ci(x, nb=3000, clusters=None, seed=1):
    """95% bootstrap CI of the mean.  clusters=None: iid over trades; else resample whole clusters (calendar months)."""
    x = np.asarray(x, float)
    rng = np.random.default_rng(seed)
    n = len(x)
    if n < 3:
        return (np.nan, np.nan)
    if clusters is None:
        idx = rng.integers(0, n, (nb, n))
        m = x[idx].mean(1)
    else:
        codes, uniq = pd.factorize(pd.Series(clusters))
        s = np.bincount(codes, weights=x)
        c = np.bincount(codes).astype(float)
        k = rng.integers(0, len(uniq), (nb, len(uniq)))
        m = s[k].sum(1) / c[k].sum(1)
    return (float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5)))


def max_dd(r):
    c = np.cumsum(np.asarray(r, float))
    if len(c) == 0:
        return 0.0
    peak = np.maximum.accumulate(np.concatenate([[0.0], c]))[1:]
    return float((peak - c).max())


def summ(d, col="r", clusters=True):
    r = d[col].to_numpy(float)
    n = len(r)
    if n == 0:
        return dict(n=0)
    w, l = r[r > 0].sum(), -r[r < 0].sum()
    out = dict(n=n, win=float((r > 0).mean()), mean=float(r.mean()), total=float(r.sum()), pf=float(w / l) if l > 0 else np.inf,
               maxdd=max_dd(d.sort_values("exit_time")[col]), be_hit=float((1.0 / (1.0 + d["rr"])).mean()), mean_rr=float(d["rr"].mean()))
    out["ci_iid"] = boot_ci(r)
    out["ci_month"] = boot_ci(r, clusters=d["ym"].to_numpy()) if clusters else (np.nan, np.nan)
    return out


def fmt(s):
    if s["n"] == 0:
        return "| 0 |" + " - |" * 8
    if np.isnan(s["ci_month"][0]):
        s = dict(s, ci_month=("-", "-"))
        cm = "-"
    else:
        cm = f"[{s['ci_month'][0]:+.3f}, {s['ci_month'][1]:+.3f}]"
    return (f"| {s['n']} | {s['win']*100:.1f}% | {s['mean']:+.3f} | [{s['ci_iid'][0]:+.3f}, {s['ci_iid'][1]:+.3f}] | "
            f"{cm} | {s['total']:+.1f} | {s['pf']:.2f} | {s['maxdd']:.1f} | {s['be_hit']*100:.1f}% |")


_HDR = "| n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win (1/(1+RR)) |\n|---|---|---|---|---|---|---|---|---|\n"


def table(rows):
    """rows: list of (label, summ)"""
    return ("| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |\n|---|---|---|---|---|---|---|---|---|---|\n"
            + "\n".join(f"| {lab} " + fmt(s) for lab, s in rows) + "\n")


def with_costs(d, base_col, scen, slip, stop_frac_col=None):
    sp = d["pair"].map(lambda p: spread_pips(p, scen)) if scen else 0.0
    cost = sp / d["risk_pips"] if scen else 0.0
    sf = (d[stop_frac_col] if stop_frac_col else (d["reason"] == "stop").astype(float))
    if slip:
        cost = cost + SLIP / d["risk_pips"] * sf
    return d[base_col] - cost


# ------------------------------------------------------------------ price paths
class Px:
    def __init__(self):
        self.d = {}
        for pr in PAIRS:
            h = load_h1(os.path.join(PRICES, f"{pr}_H1.csv.gz"))
            t = h["time"].dt.tz_convert("UTC").dt.tz_localize(None).astype("datetime64[ns]").astype("int64")
            self.d[pr] = dict(t=np.asarray(t), o=h.open.to_numpy(float), h=h.high.to_numpy(float), l=h.low.to_numpy(float), c=h.close.to_numpy(float))
            tr = np.maximum(self.d[pr]["h"][1:] - self.d[pr]["l"][1:], np.maximum(abs(self.d[pr]["h"][1:] - self.d[pr]["c"][:-1]), abs(self.d[pr]["l"][1:] - self.d[pr]["c"][:-1])))
            tr = np.concatenate([[np.nan], tr])
            self.d[pr]["atr"] = pd.Series(tr).rolling(14).mean().to_numpy()      # ATR14 on H1 (price units), known at bar close
        self.ts = lambda ts: int(pd.Timestamp(ts).tz_convert("UTC").tz_localize(None).value)

    def idx(self, pair, ts):
        t = self.d[pair]["t"]
        k = int(np.searchsorted(t, self.ts(ts)))
        assert k < len(t) and t[k] == self.ts(ts), (pair, ts)
        return k


# ------------------------------------------------------------------ exit-management simulator (post-hoc, per trade)
VARIANTS = {          # name: dict(partials=[(level_R, frac)], target=None|'native'|k, be=None|k_R, trail=None|dist_R after be/partial)
    "native T1 (engine)": dict(target="native"),
    "fixed 1R": dict(target=1.0),
    "fixed 2R": dict(target=2.0),
    "fixed 3R": dict(target=3.0),
    "BE at 1R, then native T1": dict(target="native", be=1.0),
    "BE at 2R, then native T1": dict(target="native", be=2.0),
    "50% at 2R + BE, rest native T1": dict(target="native", partials=[(2.0, 0.5)], be=2.0),
    "50% at 1R + BE, rest native T1": dict(target="native", partials=[(1.0, 0.5)], be=1.0),
    "50% at 2R + BE, rest trails 2R": dict(target=None, partials=[(2.0, 0.5)], be=2.0, trail=2.0),
}


def sim_path(fh, al, op, cl, T, var, mode, skip0=False):
    """fh/al/op/cl: per-bar favourable high, adverse low, open, close in R (entry bar first).  Returns (R gross, stopfrac, exit bar offset, resolved).
    skip0: ignore favourable levels (fixed targets / partials / BE triggers; NOT the engine's own native T1) inside the fill bar - a limit fill is selected on that bar's
    extreme, so its other extreme may have printed BEFORE the fill (used for the pessimistic bound)."""
    stop = -1.0
    rem, got, stopfrac = 1.0, 0.0, 0.0
    tgt = T if var.get("target") == "native" else var.get("target")
    parts = sorted(var.get("partials", []))
    done = [False] * len(parts)
    be = var.get("be")
    beon = False
    trail = var.get("trail")
    peak = 0.0
    n = len(fh)
    for j in range(n):
        if mode == "pess" and al[j] <= stop:
            px = op[j] if (j > 0 and op[j] <= stop) else stop
            return got + rem * px, stopfrac + rem, j, True
        ev = []
        s0 = skip0 and j == 0
        for k, (lv, fr) in enumerate(parts):
            if not done[k] and fh[j] >= lv and not s0:
                ev.append((lv, 0, k))
        if be is not None and not beon and fh[j] >= be and not s0:
            ev.append((be, 1, -1))
        if tgt is not None and fh[j] >= tgt and not (s0 and var.get("target") != "native"):
            ev.append((tgt, 2, -1))
        ev.sort()
        for lv, typ, k in ev:
            if typ == 0:
                fr = parts[k][1]
                got += fr * lv
                rem -= fr
                done[k] = True
            elif typ == 1:
                beon = True
                stop = max(stop, 0.0)
            else:
                return got + rem * lv, stopfrac, j, True
        if al[j] <= stop and (mode == "opt" or ev or True):
            px = op[j] if (j > 0 and op[j] <= stop) else stop
            return got + rem * px, stopfrac + rem, j, True
        if trail is not None and beon:
            stop = max(stop, peak - trail)
        peak = max(peak, fh[j])
    return got + rem * cl[-1], stopfrac, n - 1, False


def paths(px, d, maxbars=3000):
    """per-trade arrays in R, from the fill bar on."""
    out = []
    for r in d.itertuples():
        P = px.d[r.pair]
        k0 = px.idx(r.pair, r.entry_time)
        k1 = min(k0 + maxbars, len(P["t"]))
        s = 1.0 if r.dir > 0 else -1.0
        e, risk = r.entry, r.risk
        H, L, O, C = P["h"][k0:k1], P["l"][k0:k1], P["o"][k0:k1], P["c"][k0:k1]
        if s > 0:
            fh, al, op, cl = (H - e) / risk, (L - e) / risk, (O - e) / risk, (C - e) / risk
        else:
            fh, al, op, cl = (e - L) / risk, (e - H) / risk, (e - O) / risk, (e - C) / risk
        out.append((fh, al, op, cl, (r.target - e) * s / risk))
    return out


# ------------------------------------------------------------------ random controls
def control_sim(P, k0, s, e, risk, rr, mode, ks=(1.0, 2.0, 3.0), W=3000):
    """vectorised stop/target race starting on bar k0 (inclusive), entry at price e, direction s.  Returns (R, exit offset, resolved, {k: reached k R before stop})."""
    k1 = min(k0 + W, len(P["t"]))
    H, L, O = P["h"][k0:k1], P["l"][k0:k1], P["o"][k0:k1]
    if s > 0:
        fh, al, op = (H - e) / risk, (L - e) / risk, (O - e) / risk
    else:
        fh, al, op = (e - L) / risk, (e - H) / risk, (e - O) / risk
    sm, tm = al <= -1.0, fh >= rr
    js = int(sm.argmax()) if sm.any() else 10**9
    jt = int(tm.argmax()) if tm.any() else 10**9
    hits = {}
    for k in ks:
        m = fh >= k
        jk = int(m.argmax()) if m.any() else 10**9
        hits[k] = (jk < js) if mode == "pess" else (jk <= js)
    if js == 10**9 and jt == 10**9:
        return np.nan, -1, False, hits
    stop_first = (js <= jt) if mode == "pess" else (js < jt)
    if stop_first:
        px = op[js] if (js > 0 and op[js] <= -1.0) else -1.0
        return px, js, True, hits
    return rr, jt, True, hits


def controls(px, d, K=100, window_days=30, mode="pess"):
    """Random-time controls: same pair, entry at the OPEN of a random H1 bar within +-window_days of the engine entry, same stop distance (pips) and RR.
    B  = random direction.   Bs = the engine's own direction (so B-vs-Bs shows what the direction call adds).  K draws per trade.
    (A same-bar mirror control was tried and dropped: a limit fill is selected on the fill bar's extreme, so the opposite-side stop is hit inside that bar mechanically.)"""
    rng = np.random.default_rng(7)
    B, Bs, Boff, Bhit = [], [], [], []
    unres = 0
    for r in d.itertuples():
        P = px.d[r.pair]
        k0 = px.idx(r.pair, r.entry_time)
        t0 = P["t"][k0]
        lo = int(np.searchsorted(P["t"], t0 - window_days * 86400 * 10**9))
        hi = int(np.searchsorted(P["t"], t0 + window_days * 86400 * 10**9))
        rs, rs2, offs, hs = [], [], [], []
        for _ in range(K):
            kk = int(rng.integers(lo, hi))
            s = 1 if rng.random() < 0.5 else -1
            res = control_sim(P, kk, s, P["o"][kk], r.risk, r.rr, mode)
            res2 = control_sim(P, kk, int(r.dir), P["o"][kk], r.risk, r.rr, mode)
            if res[2]:
                rs.append(res[0]); offs.append(res[1])
            else:
                unres += 1
            if res2[2]:
                rs2.append(res2[0])
            hs.append([res[3][k] for k in (1.0, 2.0, 3.0)])
        B.append(np.mean(rs) if rs else np.nan)
        Bs.append(np.mean(rs2) if rs2 else np.nan)
        Boff.append(np.array(offs)); Bhit.append(np.mean(hs, axis=0))
    return dict(B=np.array(B, float), Bs=np.array(Bs, float), Boff=Boff, Bhit=np.array(Bhit), unres=unres)


# ------------------------------------------------------------------ main analysis
def md_pivot(pv):
    cols = list(pv.columns)
    return ("| year | " + " | ".join(str(c) for c in cols) + " |\n|---|" + "---|" * len(cols) + "\n"
            + "\n".join(f"| {i} | " + " | ".join("" if pd.isna(v) else f"{v:+.1f}" for v in row) + " |" for i, row in pv.iterrows()) + "\n")


def md_h(s, lvl=2):
    return "\n" + "#" * lvl + " " + s + "\n\n"


def analyse(runs, px, quick=False):
    md, js = [], {}
    asis = trades_df(runs["base"]); asis["ladder"] = asis["ladder"].astype(str)
    base = trades_df(runs["fix"])
    base["ladder"] = base["ladder"].astype(str)
    # sanity: WT trades of the counter_trend run == default run
    dflt = trades_df(runs["default"])
    wt = asis[asis["ladder"] == "WT"]
    same = len(wt) == len(dflt) and np.allclose(wt.sort_values(["pair", "entry_time"])["r"].to_numpy(), dflt.sort_values(["pair", "entry_time"])["r"].to_numpy())
    md.append(f"Check: with-trend trades in the counter-trend run == default run: {same} ({len(wt)} vs {len(dflt)} trades).\n")
    js["wt_identical_default"] = bool(same)
    WT, CTd = base[base["ladder"] == "WT"].copy(), base[base["ladder"] == "CT"].copy()
    rows = []
    for nm, dd in (("WT", wt), ("CT", asis[asis["ladder"] == "CT"])):
        ph = dd[(dd.reason == "stop") & (dd.r > 0)]
        rows.append((f"{nm} AS THE ENGINE IS TODAY (legacy gap handling)", summ(dd)))
        rows.append((f"{nm} corrected (cancel_gap_beyond_stop=True; PRIMARY below)", summ(base[base.ladder == nm])))
        md.append(f"- {nm}: {len(ph)} of {len(dd)} closed trades are phantom +{ph.r.mean() if len(ph) else 0:.2f}R 'stops' (bar opened beyond the stop, order still filled at the open, then booked at the stop price) = {ph.r.sum():+.1f} R of {dd.r.sum():+.1f} R total.\n")
        js[f"phantom_{nm}"] = dict(n=len(ph), total_r=float(ph.r.sum()), total_all=float(dd.r.sum()))
    md.append("\n**Implementation defect found by this evaluation.** In `Engine._manage`, a pending limit whose bar opens already beyond the stop (gap through entry AND stop) is filled at the open and `_exit_check(same_bar=True)` then books a 'stop' at the stop price, which lies on the profitable side of the fill: exactly +1.00R. Fix is a param (`cancel_gap_beyond_stop`, default False = legacy so earlier reports stay reproducible); everything below uses the corrected run.\n\n" + table(rows))
    EB = {"WT": WT, "CT": CTd}

    # ---------------- 1 headline (gross, stop-first, touch)
    md.append(md_h("1. Headline (gross R, touch-fill, same-bar stop-first)"))
    for nm, d in EB.items():
    
        md.append(md_h(f"{nm} ladder: {'default WD4 engine, with-trend' if nm == 'WT' else 'counter-trend ladder (gate_mode=counter_trend, ladder=CT)'}", 3))
        md.append(table([("ALL", summ(d))]))
        js[f"headline_{nm}"] = summ(d)
        md.append("\nBy year of entry:\n\n" + table([(str(y), summ(g)) for y, g in d.groupby("year")]))
        pr = sorted(d["pair"].unique())
        rows = [(p, summ(d[d.pair == p], clusters=False)) for p in pr]
        md.append("\nBy pair (CI over trades only):\n\n" + table(rows))
        mo = d.groupby("ym")["r"].agg(["count", "sum"])
        md.append(f"\nBy calendar month (clusters): {len(mo)} months with trades, {int((mo['sum']>0).sum())} positive ({(mo['sum']>0).mean()*100:.0f}%), "
                  f"monthly total R mean {mo['sum'].mean():+.2f}, sd {mo['sum'].std():.2f}, best {mo['sum'].max():+.1f} ({mo['sum'].idxmax()}), worst {mo['sum'].min():+.1f} ({mo['sum'].idxmin()}).\n\n")
        pv = d.assign(m=d["entry_time"].dt.month).pivot_table(index="year", columns="m", values="r", aggfunc="sum").round(1)
        md.append("Total R by year x month (entry month):\n\n" + md_pivot(pv) + "\n")
        top = d["r"].nlargest(10).sum()
        md.append(f"\nConcentration: top-10 winning trades = {top:+.1f} R of total {d['r'].sum():+.1f} R; mean R excluding the top 10 = {(d['r'].sum()-top)/(len(d)-10):+.3f}.\n")
    allr = pd.concat([WT, CTd]).sort_values("exit_time")
    md.append("\nWT+CT union (not pooled elsewhere):\n\n" + table([("WT+CT", summ(allr))]))

    # ---------------- 2 measurement bounds
    md.append(md_h("2. Measurement bounds: same-bar ambiguity, fill rule, costs"))
    amb = []
    for nm, d in EB.items():
        n = len(d)
        entry_bar = (d["entry_time"] == d["exit_time"])
        amb.append(f"| {nm} | {n} | {int(d['ambiguous'].sum())} ({d['ambiguous'].mean()*100:.2f}%) | {int(entry_bar.sum())} ({entry_bar.mean()*100:.1f}%) | {(d['reason']=='target').mean()*100:.1f}% |")
    md.append("Same-bar ambiguity (stop AND target both inside the exit bar) and trades whose whole life is the fill bar:\n\n| ladder | closed trades | ambiguous exit bar | exit in the fill bar | target-exits |\n|---|---|---|---|---|\n" + "\n".join(amb) + "\n")
    rows = []
    for nm, d in EB.items():
        tfb = d[(d.reason == "target") & (d.entry_time == d.exit_time)]
        dd = d.copy(); dd.loc[tfb.index, "r"] = 0.0
        rows.append((f"{nm} as simulated", summ(d))); rows.append((f"{nm} {len(tfb)} target exits inside the FILL bar set to 0R (target may have been tagged before the limit filled)", summ(dd)))
    md.append("\nSecond ambiguity: a limit that fills in the same bar whose range also reaches the target is booked as a target win (the target may have been tagged BEFORE the touch; the engine only cancels when T1 was tagged in an earlier bar):\n\n" + table(rows))
    js["fillbar_target"] = {k: v for k, v in rows}
    # stop-first vs target-first (full re-runs)
    tf_ = trades_df(runs["tfirst"]); tf_["ladder"] = tf_["ladder"].astype(str)
    rows = []
    for nm in ("WT", "CT"):
        rows.append((f"{nm} stop-first (pessimistic)", summ(EB[nm])))
        rows.append((f"{nm} target-first (optimistic)", summ(tf_[tf_.ladder == nm])))
    md.append("\nFull engine re-run with `same_bar_priority` stop vs target (daily-limit feedback included, so n can differ):\n\n" + table(rows))
    js["bounds"] = {k: v for k, v in rows}
    # fill rule
    rows = []
    for cfg, lab in (("fix", "touch (<=) = engine default"), ("thr01", "must trade >=0.1 pip beyond"), ("thr1", "must trade >=1.0 pip beyond")):
        t = trades_df(runs[cfg]); t["ladder"] = t["ladder"].astype(str)
        for nm in ("WT", "CT"):
            rows.append((f"{nm} fill: {lab}", summ(t[t.ladder == nm])))
    md.append("\nFill rule. Engine rule: a pending limit fills when the bar's low (long) / high (short) is `<=` / `>=` the entry price, i.e. a TOUCH fills it; fill price = min(limit, bar open) for longs. "
              "Test: require price to trade through the limit by 0.1 pip (1 price point) or 1 pip. (`Params.fill_through_pips`; default 0 = unchanged behaviour.) Stop-first throughout:\n\n" + table(rows))
    js["fill_rule"] = {k: v for k, v in rows}

    # costs
    md.append("\n**Costs.** Spread by pair class (assumption): majors (EURUSD GBPUSD USDJPY USDCHF USDCAD AUDUSD NZDUSD EURGBP) 0.7 pip, wide crosses (GBPJPY GBPAUD GBPCAD GBPCHF GBPNZD EURNZD) 1.5, other crosses 1.0 (`mid`); flat 0.5 (`lo`) and 1.5 (`hi`) as brackets. "
              f"Charged once per trade as spread/risk_pips in R. Slippage variant: +{SLIP} pip on every stop-type exit. Median stop length is the key: a 1-pip cost on a 6-pip stop is 0.17R.\n\n")
    rows = []
    for nm, d in EB.items():
        d["risk_pips"] = d["risk_pips"]
        for lab, scen, slip in (("gross", None, False), ("spread lo 0.5", "lo", False), ("spread mid (by class)", "mid", False), ("spread hi 1.5", "hi", False), ("mid + slippage 0.5 on stops", "mid", True)):
            d[f"net_{lab}"] = with_costs(d, "r", scen, slip) if scen else d["r"]
            dd = d.assign(r_=d[f"net_{lab}"]).drop(columns=["r"]).rename(columns={"r_": "r"})
            rows.append((f"{nm} {lab}", summ(dd)))
        # optimistic + costs
    js["costs"] = {k: v for k, v in rows}
    md.append(table(rows))
    for nm, d in EB.items():
        q = d["risk_pips"].quantile([.1, .25, .5, .75, .9]).round(1).tolist()
        md.append(f"\n{nm} stop length pips (p10/25/50/75/90): {q}; mean spread cost in R (mid): {(d.net_gross - d['net_spread mid (by class)']).mean():.3f}.\n")
    tfc = tf_.copy()
    rows = []
    for nm in ("WT", "CT"):
        d = tfc[tfc.ladder == nm].copy()
        d["r"] = with_costs(d, "r", "mid", True)
        rows.append((f"{nm} target-first + mid spread + slippage (best case with costs)", summ(d)))
        d = EB[nm].copy(); d["r"] = with_costs(d, "r", "mid", True)
        rows.append((f"{nm} stop-first + mid spread + slippage (worst case with costs)", summ(d)))
    md.append("\nBracket with costs:\n\n" + table(rows))

    # ---------------- 3 chance baseline
    md.append(md_h("3. Chance baseline (matched random controls)"))
    md.append("For every engine trade: **random time control** = same pair, entry at the open of a random H1 bar within +-30 days of the engine entry, random direction, same stop distance (pips) and RR, K=100 draws per trade (tests whether the engine's *timing + direction* beat a coin with the same payoff geometry); a second set keeps the engine's direction but randomises the time. "
              "Controls use the same bar rules (stop-first for pessimistic, target-first for optimistic; gap stops fill at the open). Unresolved controls (neither level in 3000 bars) are dropped. "
              "Gross R; difference = engine R minus the control's R for the same trade; CI = month-cluster bootstrap of the paired difference.\n\n")
    ctrl = {}
    for nm, d in EB.items():
        for mode in ("pess", "opt"):
            dd = (d if mode == "pess" else tf_[tf_.ladder == nm]).reset_index(drop=True)
            if quick:
                dd = dd.sample(min(len(dd), 200), random_state=1).reset_index(drop=True)
            c = controls(px, dd, K=40 if quick else 100, mode=mode)
            ctrl[(nm, mode)] = (dd, c)
    md.append("| ladder | bar rule | n | engine win | random-time win | engine mean R | random-time mean R (random dir) | random-time mean R (engine dir) | engine - random [95% CI month-cluster] | engine - same-dir random [95% CI] |\n|---|---|---|---|---|---|---|---|---|---|\n")
    for (nm, mode), (dd, c) in ctrl.items():
        r = dd["r"].to_numpy(float)
        mb = ~np.isnan(c["B"]) & ~np.isnan(c["Bs"])
        dB, dS = r[mb] - c["B"][mb], r[mb] - c["Bs"][mb]
        cl = dd["ym"].to_numpy()[mb]
        ciB, ciS = boot_ci(dB, clusters=cl), boot_ci(dS, clusters=cl)
        pB = ((c["B"][mb] + 1.0) / (dd["rr"].to_numpy()[mb] + 1.0)).mean()      # control win prob from mean R: p = (R+1)/(RR+1)
        md.append(f"| {nm} | {'stop-first' if mode=='pess' else 'target-first'} | {len(dd)} | {(r>0).mean()*100:.1f}% | {pB*100:.1f}% | {r[mb].mean():+.3f} | {c['B'][mb].mean():+.3f} | {c['Bs'][mb].mean():+.3f} | {dB.mean():+.3f} [{ciB[0]:+.3f}, {ciB[1]:+.3f}] | {dS.mean():+.3f} [{ciS[0]:+.3f}, {ciS[1]:+.3f}] |\n")
        js[f"control_{nm}_{mode}"] = dict(n=len(dd), eng_win=float((r > 0).mean()), rand_win=float(pB), eng_mean=float(r[mb].mean()), rand_mean=float(c["B"][mb].mean()), randsame_mean=float(c["Bs"][mb].mean()),
                                           diff_rand=float(dB.mean()), ci_rand=ciB, diff_same=float(dS.mean()), ci_same=ciS)
    md.append("\n(Random-time win rate is derived from the control mean R and RR: p = (R+1)/(RR+1), exact when stops fill at -1R. The engine columns are restricted to trades with a defined control.)\n")
    # MFE fraction vs chance
    # ---------------- 4 diagnostics
    md.append(md_h("4. Where could the implementation be mis-measuring? (diagnostics, WT and CT separately)"))
    for nm, d in EB.items():
        d = d.copy()
        md.append(md_h(f"{nm}", 3))
        q = [.1, .25, .5, .75, .9]
        md.append(f"- planned RR quantiles p10/25/50/75/90: {d['rr'].quantile(q).round(1).tolist()}; share with RR>=5: {(d.rr>=5).mean()*100:.0f}%, RR>=8: {(d.rr>=8).mean()*100:.0f}%, RR>=12: {(d.rr>=12).mean()*100:.0f}%.\n")
        md.append(f"- stop length (pips) quantiles p10/25/50/75/90: {d['risk_pips'].quantile(q).round(1).tolist()}; share at the 5-pip floor: {(d.risk_pips<=5.05).mean()*100:.0f}%.\n")
        md.append(f"- actual win {((d.r>0).mean())*100:.1f}% vs zero-edge win rate mean(1/(1+RR)) {(1/(1+d.rr)).mean()*100:.1f}%; expected mean R at zero edge = 0, observed {d.r.mean():+.3f}. "
                  f"Win rate needed for breakeven if every trade had the median RR ({d.rr.median():.1f}): {100/(1+d.rr.median()):.1f}%.\n")
        pr = px
        offs, atr = [], []
        for r in d.itertuples():
            P = px.d[r.pair]
            k0 = px.idx(r.pair, r.entry_time)
            atr.append(P["atr"][k0 - 1] / pip_size(r.pair) if k0 > 0 else np.nan)
        d["atr_pips"] = atr
        d["stop_atr"] = d["risk_pips"] / d["atr_pips"]
        d["bars_to_exit"] = ((d["exit_time"] - d["entry_time"]).dt.total_seconds() / 3600).round().astype(int)
        st = d[d.reason == "stop"]
        md.append(f"- bars from fill bar to stop exit (0 = fill bar): stopped in the fill bar {(d.bars_to_exit.eq(0)&d.reason.eq('stop')).mean()*100:.1f}% of ALL trades, within 1 bar {(d.bars_to_exit.le(1)&d.reason.eq('stop')).mean()*100:.1f}%, "
                  f"within 3 bars {(d.bars_to_exit.le(3)&d.reason.eq('stop')).mean()*100:.1f}%; median stop life {st.bars_to_exit.median():.0f} bars. ")
        # control baseline for the same
        dd, c = ctrl[(nm, "pess")]
        bo = np.concatenate([x for x in c["Boff"] if len(x)]) if len(c["Boff"]) else np.array([])
        # control offsets include target exits; restrict to stop-like by not knowing -> report share of ALL control exits at offset <=k that were stops: need R<0; offsets only; approximate with exits offset<=k (target exits that fast are negligible for RR>=3.5 in <=3 bars? mostly stops)
        md.append(f"Random-time control (same stop pips, same RR): exits within the first bar {np.mean(bo<=0)*100:.1f}%, within 1 bar {np.mean(bo<=1)*100:.1f}%, within 3 bars {np.mean(bo<=3)*100:.1f}% (almost all stops at RR>=3.5).\n")
        md.append(f"- stop length in H1 ATR14 units: quantiles {d['stop_atr'].quantile(q).round(2).tolist()}; win/mean R by stop-in-ATR tercile:\n\n")
        d["atr_bin"] = pd.qcut(d["stop_atr"], 3, labels=["tight", "mid", "wide"])
        md.append(table([(f"stop/ATR {b} ({g.stop_atr.min():.2f}-{g.stop_atr.max():.2f})", summ(g)) for b, g in d.groupby("atr_bin", observed=True)]))
        d["stop_bin"] = pd.cut(d["risk_pips"], [0, 5.05, 8, 12, 100], labels=["5 (floor)", "5-8", "8-12", ">12"])
        md.append("\nBy stop length in pips:\n\n" + table([(str(b), summ(g)) for b, g in d.groupby("stop_bin", observed=True)]))
        d["rr_bin"] = pd.cut(d["rr"], [0, 5, 8, 12, 1000], labels=["3.5-5", "5-8", "8-12", ">12"])
        md.append("\nBy planned RR:\n\n" + table([(str(b), summ(g)) for b, g in d.groupby("rr_bin", observed=True)]))
        # entry early vs after HTF close
        ends = {pr_: None for pr_ in PAIRS}
        run = runs["fix"]
        HTF = {"1H": "4H", "4H": "D"}
        early_htf, early_B, gap_h = [], [], []
        for r in d.itertuples():
            E = run[r.pair]["ends"]
            sig = int(pd.Timestamp(r.signal_time).tz_convert("UTC").tz_localize(None).value)
            fillend = int(pd.Timestamp(r.entry_time).tz_convert("UTC").tz_localize(None).value) + 3600 * 10**9
            e_h = E[HTF[r.tf_e]]
            kk = int(np.searchsorted(e_h, sig, side="left"))
            early_htf.append(fillend < e_h[kk] if kk < len(e_h) else False)
            Bk = r.B if r.B in E else "D"
            e_b = E[Bk]
            kb = int(np.searchsorted(e_b, sig, side="left"))
            early_B.append(fillend < e_b[kb] if kb < len(e_b) else False)
            gap_h.append((fillend - 3600 * 10**9 - sig) / 3.6e12)
        d["fill_in_signal_HTF_candle"] = early_htf
        d["fill_in_signal_B_candle"] = early_B
        d["hrs_signal_to_fill"] = gap_h
        md.append("\nEntry timing. `signal` = entry-TF close at which the order was placed (storyline already CONFIRMED = B-TF rejection closed and lower-TF breakout closed; the engine cannot enter before that). "
                  "HTF candle = next-higher TF of the entry TF (4H for 1H entries, D for 4H entries); B candle = the storyline's build TF candle (M/W/D) that contains the signal:\n\n")
        rows = []
        for col, lab in (("fill_in_signal_HTF_candle", "filled inside the same HTF candle as the signal (HTF not yet closed)"), ("fill_in_signal_B_candle", "filled inside the same B-TF candle as the signal")):
            for v in (True, False):
                g = d[d[col] == v]
                rows.append((f"{lab} = {v}", summ(g)))
        md.append(table(rows))
        md.append(f"\nHours from signal to fill: median {d.hrs_signal_to_fill.median():.0f}, p10/p90 {d.hrs_signal_to_fill.quantile(.1):.0f}/{d.hrs_signal_to_fill.quantile(.9):.0f}; filled within 1 bar of the signal: {(d.hrs_signal_to_fill<=1).mean()*100:.0f}%.\n")
        # opposing fresh levels
        cols = [c_ for c_ in d.columns if c_.startswith("f_opp_")]
        rows = []
        for lab, col, th in (("fresh D/W/M opposing level within 1R of entry", "f_opp_fresh_htf_R", 1.0), ("fresh D/W/M opposing level within 3R", "f_opp_fresh_htf_R", 3.0),
                             ("any (any-state) D/W/M opposing level within 1R", "f_opp_any_htf_R", 1.0), ("fresh 4H opposing level within 1R", "f_opp_fresh_h4_R", 1.0), ("fresh 4H opposing level within 3R", "f_opp_fresh_h4_R", 3.0)):
            m = d[col] <= th
            rows.append((lab + " : YES", summ(d[m]))); rows.append((lab + " : no", summ(d[~m])))
        md.append("\nTrades taken into key levels of the opposite role that lie between entry and target (levels known at order time; state FRESH/FLIPPED_FRESH per spec/02; the engine only uses these for the target and as a grade bonus, never to block):\n\n" + table(rows))
        # flags / grade
        md.append("\nGrade and flags (win = target hit, mean R gross, stop-first):\n\n")
        rows = [(f"grade {g}", summ(x)) for g, x in d.groupby("grade")]
        md.append(table(rows))
        rows = [(f"score {g}", summ(x)) for g, x in d.groupby("score") if len(x) >= 15]
        md.append("\nBy numeric score (>=15 trades):\n\n" + table(rows))
        rk = d[["score", "r"]].corr(method="spearman").iloc[0, 1]
        rkg = d.assign(go=d.grade.map({"B": 0, "A": 1, "A+": 2}))[["go", "r"]].corr(method="spearman").iloc[0, 1]
        md.append(f"\nSpearman rank correlation with trade R: score {rk:+.3f}, grade {rkg:+.3f} (n={len(d)}; |rho| < {2/np.sqrt(len(d)):.3f} is noise).\n")
        flagcols = [c_ for c_ in d.columns if c_.startswith("f_") and d[c_].dtype == bool and not c_.startswith("f_opp")] + ["f_next_period", "f_same_period"]
        flagcols = list(dict.fromkeys(flagcols))
        rows = []
        for fcol in flagcols:
            if fcol not in d.columns:
                continue
            v = d[fcol].astype(bool)
            if v.sum() < 15 or (~v).sum() < 15:
                continue
            a, b = d[v], d[~v]
            diff = a.r.mean() - b.r.mean()
            se = np.sqrt(a.r.var() / len(a) + b.r.var() / len(b))
            wdiff = (a.r > 0).mean() - (b.r > 0).mean()
            rows.append(f"| {fcol} | {len(a)} | {(a.r>0).mean()*100:.1f}% | {a.r.mean():+.3f} | {len(b)} | {(b.r>0).mean()*100:.1f}% | {b.r.mean():+.3f} | {wdiff*100:+.1f} pp | {diff:+.3f} (z={diff/se:+.1f}) |")
        md.append("\nBoolean flags (True vs False):\n\n| flag | n True | win | mean R | n False | win | mean R | win diff | mean R diff |\n|---|---|---|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
        npd = d.assign(per=np.where(d["f_same_period"], "same period", np.where(d["f_next_period"], "next period (1-2)", "3+ periods")))
        md.append("\nStoryline breakout timing (the 'next-day breakout' grade input; periods counted in the build-TF candles after the rejection):\n\n" + table([(k, summ(g)) for k, g in npd.groupby("per")]))
        md.append("\nBy entry TF and build TF:\n\n" + table([(f"entry {k}", summ(g)) for k, g in d.groupby("tf_e")] + [(f"build {k}", summ(g)) for k, g in d.groupby("B")]))
        md.append("\nBy story grade (HIGH = breakout within 1-2 periods, MEDIUM 3+, LOW same period):\n\n" + table([(str(k), summ(g)) for k, g in d.groupby("f_story_grade")]))
        EB[nm] = d

    # ---------------- 5 MFE + exit management
    md.append(md_h("5. MFE and exit-management study (exploratory, in-sample)"))
    md.append("Post-hoc re-simulation of every engine trade from its fill bar on H1 bars (no re-run of the engine: daily win/loss limits that depend on exit outcomes are NOT re-applied). "
              "In `opt` every favourable level (incl. the fill bar's high) is credited before the stop; in `pess` the stop goes first when it shares a bar with a level, and levels INSIDE THE FILL BAR (other than the engine's own T1) are ignored because the fill bar's far extreme may have printed before the limit filled. `opt` is a loose upper bound, not an estimate. "
              "Native variant is validated against the engine's own R below. MFE = max favourable excursion in R reached before the stop-out (the stop-out bar's own high excluded in `pess`, included in `opt`).\n\n")
    allt = pd.concat([EB["WT"].assign(lad="WT"), EB["CT"].assign(lad="CT")], ignore_index=True)
    pth = {}
    for lad in ("WT", "CT"):
        pth[lad] = paths(px, EB[lad])
    res = {}
    for lad in ("WT", "CT"):
        d = EB[lad]
        P = pth[lad]
        # native validation
        v = np.array([sim_path(fh, al, op, cl, T, VARIANTS["native T1 (engine)"], "pess")[0] for fh, al, op, cl, T in P])
        md.append(f"- {lad}: sim native (pess) vs engine R: {np.mean(np.abs(v - d.r.to_numpy()) < 1e-6)*100:.1f}% identical, max |diff| {np.max(np.abs(v - d.r.to_numpy())):.3f}.\n")
        mfe_p, mfe_o = [], []
        for (fh, al, op, cl, T), r in zip(P, d.itertuples()):
            j = int(max(0, round((r.exit_time - r.entry_time).total_seconds() / 3600)))
            j = min(j, len(fh) - 1)
            m_o = fh[:j + 1].max()
            m_p = max([fh[1:j].max() if j > 1 else -9, max(cl[0], 0.0) if j > 0 else 0.0, 0.0])
            mfe_p.append(m_p if r.reason == "stop" else m_o); mfe_o.append(m_o)
        d["mfe_pess"], d["mfe_opt"] = mfe_p, mfe_o
        stp = d[d.reason == "stop"]
        rowsm = []
        for k in (0.5, 1, 2, 3, 5):
            rowsm.append(f"| {k}R | {(d.mfe_pess>=k).mean()*100:.1f}% | {(d.mfe_opt>=k).mean()*100:.1f}% | {(stp.mfe_pess>=k).mean()*100:.1f}% | {(stp.mfe_opt>=k).mean()*100:.1f}% | {100/(1+k):.1f}% |")
        md.append(f"\n**{lad} MFE** (n={len(d)}, stopped {len(stp)}): share of trades reaching +kR before the stop-out; last column = driftless random-walk reference 1/(1+k) (no spread):\n\n| level | all trades pess | all opt | stopped trades pess | stopped opt | random-walk reference |\n|---|---|---|---|---|---|\n" + "\n".join(rowsm) + "\n")
        dd, c = ctrl[(lad, "pess")]
        md.append(f"Random-time control, same stop pips/RR (pess): reached 1R/2R/3R before stop = {c['Bhit'].mean(0).round(3).tolist()}; engine = {[round(float((d.mfe_pess>=k).mean()),3) for k in (1,2,3)]}.\n")
        chk = []
        for ki, k in enumerate((1, 2, 3)):
            pe, pc = float((d.mfe_pess >= k).mean()), float(c["Bhit"].mean(0)[ki])
            chk.append(f"{k}R: engine {pe*k-(1-pe):+.3f} vs random-time {pc*k-(1-pc):+.3f}")
        md.append("Gross mean R implied by a fixed kR target with the fill-bar high excluded (pess; = k*P(reach) - (1-P)): " + "; ".join(chk) + ".\n")
        md.append(f"MFE of stopped trades quantiles p25/50/75/90 (pess): {stp.mfe_pess.quantile([.25,.5,.75,.9]).round(2).tolist()}.\n")
        md.append(f"R distribution (engine): {d.r.describe(percentiles=[.5,.9,.99]).round(2).to_dict()}; planned-RR reach: targets hit {(d.reason=='target').mean()*100:.1f}%.\n")
        for mode in ("pess", "opt"):
            rv = {}
            for name, var in VARIANTS.items():
                out = [sim_path(fh, al, op, cl, T, var, mode, skip0=(mode == "pess")) for fh, al, op, cl, T in P]
                rv[name] = (np.array([o[0] for o in out]), np.array([o[1] for o in out]), np.mean([o[3] for o in out]))
            res[(lad, mode)] = rv
    # report variants
    yrs = sorted(allt["year"].unique())
    for lad in ("WT", "CT"):
        d = EB[lad]
        md.append(md_h(f"{lad} exit variants (IN-SAMPLE, all trades; net = mid spread + slippage on stop-type exits)", 3))
        rows = []
        for mode in ("pess", "opt"):
            for name in VARIANTS:
                g, sf, resolved = res[(lad, mode)][name]
                dd = d.copy()
                dd["r"] = g
                dd["sf"] = sf
                net = with_costs(dd, "r", "mid", True, "sf")
                dn = dd.copy(); dn["r"] = net
                sg, sn = summ(dd, clusters=True), summ(dn, clusters=True)
                rows.append(f"| {mode} | {name} | {sg['win']*100:.1f}% | {sg['mean']:+.3f} | [{sg['ci_month'][0]:+.3f}, {sg['ci_month'][1]:+.3f}] | {sn['mean']:+.3f} | [{sn['ci_month'][0]:+.3f}, {sn['ci_month'][1]:+.3f}] | {sg['total']:+.0f} | {sn['maxdd']:.1f} | {sg['pf']:.2f} |")
                js[f"variant_{lad}_{mode}_{name}"] = dict(gross=sg, net=sn)
        md.append("| bar rule | variant | win (R>0) | mean R gross | 95% CI (month) | mean R net | 95% CI net (month) | total R gross | maxDD net | PF gross |\n|---|---|---|---|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
        # walk-forward
        md.append(md_h(f"{lad} walk-forward by year (selection on all earlier years' NET mean R, bar rule = pess; the 'chosen' variant is a function of earlier data only)", 4))
        wf = []
        tab = {}
        for name in VARIANTS:
            g, sf, _ = res[(lad, "pess")][name]
            dd = d.copy(); dd["r"] = g; dd["sf"] = sf
            tab[name] = with_costs(dd, "r", "mid", True, "sf").to_numpy()
        yv = d["year"].to_numpy()
        rowsy = []
        for name in VARIANTS:
            rowsy.append(f"| {name} | " + " | ".join(f"{tab[name][yv == y].mean():+.3f}" if (yv == y).sum() else "-" for y in yrs) + " |")
        md.append("Net mean R per entry year, every variant, pess (in-sample per year, shown for transparency; n per year: " + ", ".join(f"{y}: {(yv==y).sum()}" for y in yrs) + "):\n\n| variant | " + " | ".join(str(y) for y in yrs) + " |\n|---|" + "---|" * len(yrs) + "\n" + "\n".join(rowsy) + "\n")
        chosen_r = []
        for ty in yrs[2:]:
            tr_m = yv < ty
            best = max(VARIANTS, key=lambda nme: tab[nme][tr_m].mean())
            te = yv == ty
            chosen_r.append((ty, best, tab[best][tr_m].mean(), tab[best][te].mean(), te.sum(), tab["native T1 (engine)"][te].mean()))
        md.append("\n| test year | variant chosen on earlier years | its train net mean R | its TEST net mean R | n test | engine-native TEST net mean R |\n|---|---|---|---|---|---|\n" + "\n".join(f"| {a} | {b} | {c:+.3f} | {dv:+.3f} | {n} | {e:+.3f} |" for a, b, c, dv, n, e in chosen_r) + "\n")
        js[f"walkforward_{lad}"] = chosen_r
    return "".join(md), js, EB


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "out", "profit_eval.json"))
    ap.add_argument("--md", default=os.path.join(HERE, "out", "profit_eval_tables.md"))
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    runs = run_all(list(CFG))
    px = Px()
    md, js, EB = analyse(runs, px, quick=a.quick)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    open(a.md, "w").write(md)
    json.dump(js, open(a.out, "w"), default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o), indent=1)
    print(md)
