"""SIDE_BY_SIDE: the old live bot (branch claude-kevin-king, package slk/) vs the kk2 engine, same data, same execution and costs.

python3 -m kk2.compare.side_by_side bot      # (A) old bot: stories + entries on every pair, orders filled/exited on M15 -> cache
python3 -m kk2.compare.side_by_side kk2      # (B) kk2 primary (TAUGHT) and graded alignment (TAUGHT + gate_mode=grade, min_align_score=2)
python3 -m kk2.compare.side_by_side report   # metrics, controls, coverage, overlap -> kk2/compare/side_by_side.json + SIDE_BY_SIDE.md

(A) is imported read-only from a clean worktree of origin/claude-kevin-king (env SLK_BOT, default scratchpad/bot_clean).  It is configured
exactly as slk/live.py configures the owner's live run: settings defaults (slk.settings.load({}) via live.build_cfg) + kk_paper.entry_config
(the live workflow sets KK_PAPER_SIGNALS=1): D stories -> ranked H4/H2 level selection, 2-hour paper orders, structural stop (no max stop),
single target at 3R, held 60 entry-TF bars then closed.  Stories D, W, M; M/W-conflict and ERL-taken stories are NO_TRADE (as live).
Nothing in slk/ is changed.  The only substitution is in this process: slk.entry._walk (the bot's own H1 limit-fill simulator) is replaced by
the same pending-order walk on M15 bars with the shared fill rule below, so the bot picks its next order exactly as it would if a fill did not
happen.  No DB, no Telegram, no broker.

Shared execution (both engines; kk2 natively, the bot in this file, with kk2's per-bar rules):
  limit fills on touch (variant: price must trade 1 pip through); a fill bar that OPENS beyond the stop cancels the order; fill price =
  the better of limit and bar open; stop and target in the same M15 bar -> stop (fill bar included); stop gaps fill at the bar open.
Costs (both): spread per trade, USD majors 1.0 pip, GBP crosses (GBPJPY GBPAUD GBPCAD GBPCHF GBPNZD) and EURNZD 3.0, other crosses
  (incl. EURGBP) 2.0, XAUUSD $0.30; 0.5 pip slippage on stop exits.  net R = gross R - spread/risk - slip/risk x (stop exit).
Random-time control: per trade 50 draws, same pair, entry at the open of a random whole-hour M15 bar within +-30 days, random direction,
  same stop distance, same RR, same exit rule (incl. the bot's 60-bar timeout where it applies); engine - control gross R.
Coverage: kk2/telegram compare.py HAD_IT rule (order in his direction created in [A-5d, A], entry within max(his stop, 5 pips)) vs his
  direction flipped, FX trades, TRAIN/TEST cut = 2025-12-02 09:20 UTC (align_eval.his_trades); orders = every order each engine placed.
Overlap: filled trades, same pair and direction, entry times within 1 day.
No parameter of either engine was changed or tuned.
"""
import json, os, pickle, sys
from collections import OrderedDict
from dataclasses import replace
from multiprocessing import Pool

import numpy as np
import pandas as pd

from kk2.engine.bars import load_bars, drop_off_session, m15_to_h1
from kk2.engine.params import TAUGHT
from kk2.replay import profit_eval as PE
from kk2.telegram import align_eval as AE
from kk2.telegram import m15_eval as ME
from kk2.telegram.build import pip

HERE = os.path.dirname(os.path.abspath(__file__))
SCR = "/tmp/claude-0/s/439278906345/scratchpad"
BOT = os.environ.get("SLK_BOT", os.path.join(SCR, "bot_clean"))
BARS = ME.BARS
PAIRS = ME.PAIRS
CACHE = os.path.join(SCR, "sbs_cache")
THR = 1.0                       # trade-through variant, pips
K_CTRL = 50
CUT = ME.CUT
KK2 = OrderedDict([("kk2_primary", TAUGHT), ("kk2_graded", replace(TAUGHT, gate_mode="grade", min_align_score=2))])

USD_MAJ = {"EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "AUDUSD", "NZDUSD"}
WIDE = {"GBPJPY", "GBPAUD", "GBPCAD", "GBPCHF", "GBPNZD", "EURNZD"}


def spread_pips(pair):
    return 3.0 if pair == "XAUUSD" else 1.0 if pair in USD_MAJ else 3.0 if pair in WIDE else 2.0


SLIP = 0.5


def m15(pair):
    m = drop_off_session(load_bars(os.path.join(BARS, f"{pair}_M15.csv.gz")))
    t = m["time"].dt.tz_convert("UTC").dt.tz_localize(None).astype("datetime64[ns]").to_numpy()
    return m, dict(t=t, o=m.open.to_numpy(float), h=m.high.to_numpy(float), l=m.low.to_numpy(float), c=m.close.to_numpy(float))


# ------------------------------------------------------------------ shared M15 exit walk (kk2 engine rules, engine.py _exit_check)
def exit_walk(M, k, d, entry, stop, target, t_cap=None, W=None):
    """Position filled on M15 bar k at `entry` (direction d=+1/-1).  Returns (R, reason, exit index, ambiguous).
    Stop-first on a same-bar stop/target (fill bar included); later-bar stop gaps fill at the open; t_cap (datetime64) = close at market
    at the close of the last bar that opens before t_cap (the bot's max_trade_bars holding time); None = no timeout."""
    risk = abs(entry - stop)
    n = len(M["t"])
    end = n if t_cap is None else int(np.searchsorted(M["t"], t_cap, "left"))
    if W is not None and end > k + W:           # control window (m15_eval: 12000 M15 bars); unresolved inside it -> nan
        end, t_cap = k + W, None
    H, L, O = M["h"][k:end], M["l"][k:end], M["o"][k:end]
    hs = (L <= stop) if d > 0 else (H >= stop)
    ht = (H >= target) if d > 0 else (L <= target)
    js = int(hs.argmax()) if hs.any() else 10 ** 9
    jt = int(ht.argmax()) if ht.any() else 10 ** 9
    if js == jt == 10 ** 9:
        if t_cap is None or end >= n:
            return np.nan, "open", n - 1, False
        last = end - 1
        return (M["c"][last] - entry) * d / risk, "timeout", last, False
    if js <= jt:
        gap = js > 0 and ((O[js] <= stop) if d > 0 else (O[js] >= stop))
        px = O[js] if gap else stop
        return (px - entry) * d / risk, "stop", k + js, js == jt
    return (target - entry) * d / risk, "target", k + jt, False


# ------------------------------------------------------------------ (A) the old bot
def _bot_modules():
    if BOT not in sys.path:
        sys.path.insert(0, BOT)
    from slk import live, kk_paper, story as S, entry as E
    return live, kk_paper, S, E


def bot_cfg():
    live, kk_paper, S, E = _bot_modules()
    cfg, ecfg, vals = live.build_cfg({})
    ecfg = kk_paper.entry_config(ecfg)
    return cfg, ecfg, vals


def bot_pair(args):
    pair, thr, upto = (tuple(args) + (None,))[:3]          # upto: cut the data before this UTC time (look-ahead check), not cached
    os.makedirs(CACHE, exist_ok=True)
    f = os.path.join(CACHE, f"bot_{pair}_{thr}.pkl")
    if upto is None and os.path.exists(f):
        return pickle.load(open(f, "rb"))
    live, kk_paper, S, E = _bot_modules()
    cfg, ecfg, vals = bot_cfg()
    m, M = m15(pair)
    if upto is not None:
        m = m[m.time < pd.Timestamp(upto, tz="UTC")].reset_index(drop=True)
        M = {k: v[:len(m)] for k, v in M.items()}
    h1 = m15_to_h1(m).set_index("time")[["open", "high", "low", "close"]]
    h1.index = pd.DatetimeIndex(h1.index).tz_convert("UTC")
    h1.index.name = "t"
    P = S.pip(pair)
    orders = []
    ctx = {}

    def walk(px, cands, sell, t_end):
        """slk.entry._walk on M15: same replacement rule (a pending QMR is not replaced by a newer continuation level), fills on M15."""
        Hs = px.h1["start"]

        def fill(c, upto):
            a = int(np.searchsorted(M["t"], c["active"], "left"))
            b = int(np.searchsorted(M["t"], min(upto, c["expires"], t_end), "left"))
            tp = thr * P
            hit = np.flatnonzero(M["h"][a:b] >= c["entry"] + tp if sell else M["l"][a:b] <= c["entry"] - tp)
            if not len(hit):
                return None
            k = a + int(hit[0])
            c["_win_end"] = M["t"][k]
            if (M["o"][k] >= c["stop"]) if sell else (M["o"][k] <= c["stop"]):
                c["_gap_cancel"] = True
                return None
            c["_m15"] = k
            return int(np.searchsorted(Hs, M["t"][k], "right")) - 1

        def place(c):
            orders.append(c)
            c["_story_key"] = ctx.get("key")

        cur = None
        for c in sorted(cands, key=lambda x: x["active"]):
            if cur is not None:
                f_ = fill(cur, c["active"])
                if f_ is not None:
                    return cur, f_
                pending = c["active"] < min(cur["expires"], t_end) and not cur.get("_gap_cancel")
                if pending and cur["model"] == "qmr" and c["model"] == "continuation":
                    continue
            cur = c
            place(cur)
        f_ = fill(cur, t_end)
        return cur, f_

    E._walk = walk
    orig_find_entry = E.find_entry

    def find_entry(px, story):
        ctx["key"] = (story["story"], story["tap_time"])
        return orig_find_entry(px, story)

    E.find_entry = find_entry
    found = {st: S.find_stories(pair, h1, st, cfg) for st in ("D", "W", "M")}
    found["D"] = S.apply_mw_filter(found["D"], found["M"], found["W"], cfg)
    trades, nstories = [], {}
    for st in ("D", "W", "M"):
        src = [s for s in found[st] if s.get("confirm_time") and not s.get("no_trade")
               and not (s.get("erl_taken") and cfg.get("erl_taken_no_trade", True))]
        nstories[st] = (len(found[st]), len(src))
        for r in E.find_entries(pair, h1, src, ecfg, cfg, sim=False) if src else []:
            if r.get("status") == "TRIGGERED" and r.get("_m15") is not None:
                trades.append({k: v for k, v in r.items() if k not in ("level_selection",)})
    rows = []
    for o in orders:
        rows.append(dict(pair=pair, story=o["_story_key"][0] if o.get("_story_key") else None, time=pd.Timestamp(o["active"], tz="UTC"),
                         tf_e=o.get("tf"), model=o.get("model"), dir=-1 if o["entry"] < o["stop"] else 1,
                         entry=float(o["entry"]), stop=float(o["stop"]), tp1=float(o["tp1"]), tp2=float(o["tp2"]),
                         filled=o.get("_m15") is not None, gap_cancel=bool(o.get("_gap_cancel"))))
    sig = pd.DataFrame(rows)
    if len(sig):
        sig["rr"] = 3.0
    out = {"sig": sig, "trades": trades, "stories": nstories}
    if upto is None:
        pickle.dump(out, open(f, "wb"))
    return out


def lookahead_check(pairs=("EURUSD", "GBPJPY", "AUDCAD", "XAUUSD"), cuts=("2023-09-15", "2024-06-12", "2025-03-19", "2026-02-11")):
    """Bot orders created before a data cut must be identical with and without the later data (no look-ahead)."""
    full = {p: bot_pair((p, 0.0)) for p in pairs}
    res = []
    key = lambda d: set(zip(d.time.astype(str), d.dir, d.entry.round(6), d.stop.round(6)))
    for p in pairs:
        for c in cuts:
            cut = bot_pair((p, 0.0, c))
            a, b = full[p]["sig"], cut["sig"]
            t = pd.Timestamp(c, tz="UTC")
            ka, kb = key(a[a.time < t]), key(b[b.time < t]) if len(b) else set()
            res.append(dict(pair=p, cut=c, full=len(ka), truncated=len(kb), only_full=len(ka - kb), only_truncated=len(kb - ka)))
            print(res[-1], flush=True)
    return res


def bot_trades(run, variant):
    """variant: native (3R + 60 entry-TF bars, live paper rule) | plain (3R, no timeout) | story (story target, no timeout)."""
    rows = []
    for pair, r in run.items():
        if not r["trades"]:
            continue
        _, M = m15(pair)
        P = pip(pair)
        for t in r["trades"]:
            k = int(t["_m15"])
            d = -1 if t["side"] == "SELL" else 1
            lim, stop = float(t["entry"]), float(t["stop"])
            e = min(lim, M["o"][k]) if d > 0 else max(lim, M["o"][k])
            risk0 = abs(lim - stop)
            if variant == "story":
                target = float(t["tp2"])
            else:
                target = lim + d * 3.0 * risk0          # kk_paper.targets: 3R of the order's own risk
            t_cap = None
            if variant == "native":
                hrs = {"H1": 1, "H2": 2, "H4": 4, "D": 24, "W": 120, "M": 520}[t["tf"]] * 60
                t_cap = np.datetime64(pd.Timestamp(t["fill_time"]).to_datetime64()) + np.timedelta64(hrs, "h")
            R, reason, j, amb = exit_walk(M, k, d, e, stop, target, t_cap)
            if reason == "open":
                continue
            rows.append(dict(pair=pair, story=t["story"], tf_e=t["tf"], model=t.get("model"), dir=d,
                             signal_time=pd.Timestamp(t["created_time"], tz="UTC"),
                             entry_time=pd.Timestamp(M["t"][k], tz="UTC"), exit_time=pd.Timestamp(M["t"][j], tz="UTC"),
                             entry=e, stop=stop, target=target, r=float(R), reason=reason, ambiguous=amb,
                             stop_frac=1.0 if reason == "stop" else 0.0, max_bars=(t_cap is not None)))
    d = pd.DataFrame(rows)
    return finish(d)


def kk2_trades(run):
    d = ME.tdf(run)
    d["max_bars"] = False
    return finish(d)


def finish(d):
    d = d.copy()
    d["risk"] = (d["entry"] - d["stop"]).abs()
    d["risk_pips"] = d["risk"] / d["pair"].map(pip)
    d["rr"] = (d["target"] - d["entry"]).abs() / d["risk"]
    d["ym"] = d["entry_time"].dt.strftime("%Y-%m")
    d["year"] = d["entry_time"].dt.year
    d["net"] = d["r"] - d["pair"].map(spread_pips) / d["risk_pips"] - SLIP / d["risk_pips"] * d["stop_frac"]
    return d.sort_values("exit_time").reset_index(drop=True)


# ------------------------------------------------------------------ random-time control (shared)
def controls(d, hold_hours=None, K=K_CTRL, window_days=30):
    rng = np.random.default_rng(7)
    out = np.full(len(d), np.nan)
    cache = {}
    for i, r in enumerate(d.itertuples()):
        if r.pair not in cache:
            _, M = m15(r.pair)
            M["hour"] = np.flatnonzero((M["t"].astype("datetime64[m]").astype(np.int64) % 60) == 0)
            cache[r.pair] = M
        M = cache[r.pair]
        t0 = np.datetime64(r.entry_time.tz_convert("UTC").tz_localize(None))
        ht = M["t"][M["hour"]]
        lo = int(np.searchsorted(ht, t0 - np.timedelta64(window_days, "D")))
        hi = int(np.searchsorted(ht, t0 + np.timedelta64(window_days, "D")))
        cap = None
        if r.max_bars:
            cap = {"H1": 1, "H2": 2, "H4": 4, "D": 24, "W": 120, "M": 520}[r.tf_e] * 60
        v = []
        for _ in range(K):
            k = int(M["hour"][rng.integers(lo, hi)])
            s = 1 if rng.random() < 0.5 else -1
            e = M["o"][k]
            stop = e - s * r.risk
            tgt = e + s * r.rr * r.risk
            t_cap = (M["t"][k] + np.timedelta64(cap, "h")) if cap else None
            R, reason, _, _ = exit_walk(M, k, s, e, stop, tgt, t_cap, W=12000)
            v.append(R)
        v = np.array(v, float)
        out[i] = np.nanmean(v) if np.isfinite(v).any() else np.nan
    return out


# ------------------------------------------------------------------ summaries
def summary(d):
    if len(d) < 3:
        return dict(n=len(d))
    weeks = (pd.Timestamp("2026-12-04") - pd.Timestamp("2022-12-01")).days / 7
    g, n = d.r.to_numpy(), d.net.to_numpy()
    w, l = n[n > 0].sum(), -n[n < 0].sum()
    wg, lg = g[g > 0].sum(), -g[g < 0].sum()
    out = dict(n=len(d), per_pair_week=len(d) / (len(PAIRS) * weeks), win=float((g > 0).mean()),
               gross=float(g.mean()), gross_ci=PE.boot_ci(g, clusters=d.ym.to_numpy()),
               net=float(n.mean()), net_ci=PE.boot_ci(n, clusters=d.ym.to_numpy()),
               pf_gross=float(wg / lg) if lg > 0 else None, pf_net=float(w / l) if l > 0 else None,
               maxdd_net=PE.max_dd(d.sort_values("exit_time").net), total_net=float(n.sum()),
               stop_pips_med=float(d.risk_pips.median()), rr_med=float(d.rr.median()),
               ambiguous=int(d.ambiguous.astype(bool).sum()),
               by_year={int(k): dict(n=int(len(v)), gross=float(v.r.mean()), net=float(v.net.mean()), total_net=float(v.net.sum())) for k, v in d.groupby("year")},
               by_pair={k: dict(n=int(len(v)), net=float(v.net.mean()), total_net=float(v.net.sum())) for k, v in d.groupby("pair")})
    if "ctrl" in d:
        m = d.ctrl.notna().to_numpy()
        diff = (d.r - d.ctrl).to_numpy()[m]
        out.update(ctrl=float(d.ctrl[m].mean()), diff=float(diff.mean()), diff_ci=PE.boot_ci(diff, clusters=d.ym.to_numpy()[m]))
    if "reason" in d:
        out["exits"] = {str(k): int(v) for k, v in d.reason.value_counts().items()}
    return out


def splits(d):
    return {"ALL": summary(d), "FX": summary(d[d.pair != "XAUUSD"]), "TRAIN": summary(d[d.entry_time < CUT]),
            "TEST": summary(d[d.entry_time >= CUT])}


def coverage(sig_by_pair, trades):
    run = {p: {"sig": sig_by_pair.get(p, pd.DataFrame(columns=["time", "entry", "stop", "dir", "rr"]))} for p in PAIRS}
    c = AE.coverage(run, trades, CUT)
    return AE.cov_summary(c), c


def overlap(a, b, days=1):
    """share of a's trades with a b trade on the same pair and direction whose entry is within `days`."""
    if len(a) == 0:
        return dict(n=0, matched=0, share=None)
    hit = 0
    tol = pd.Timedelta(days=days)
    for r in a.itertuples():
        x = b[(b.pair == r.pair) & (b.dir == r.dir)]
        if len(x) and ((x.entry_time - r.entry_time).abs() <= tol).any():
            hit += 1
    return dict(n=len(a), matched=hit, share=hit / len(a))


# ------------------------------------------------------------------ stages
def stage_bot():
    jobs = [(p, 0.0) for p in PAIRS] + [(p, THR) for p in PAIRS]
    with Pool(4) as pool:
        out = pool.map(bot_pair, jobs, chunksize=1)
    n = len(PAIRS)
    return dict(zip(PAIRS, out[:n])), dict(zip(PAIRS, out[n:]))


def stage_kk2():
    return OrderedDict((nm, ME.run_config(p)) for nm, p in KK2.items())


def fmt(x, k="net"):
    if x.get("n", 0) < 3:
        return f"n={x.get('n', 0)}"
    ci = x[k + "_ci"]
    return f"{x[k]:+.3f} [{ci[0]:+.3f}, {ci[1]:+.3f}]"


def report():
    fx, cut = AE.his_trades()
    assert cut == CUT, cut
    bot, bot_thr = stage_bot()
    kk = stage_kk2()
    E = OrderedDict()
    T = OrderedDict()
    sig = OrderedDict()
    for v in ("native", "plain", "story"):
        T[f"bot_{v}"] = bot_trades(bot, v)
    T["bot_native_through"] = bot_trades(bot_thr, "native")
    sig["bot"] = {p: r["sig"] for p, r in bot.items()}
    for nm, (run, run_thr) in kk.items():
        T[nm] = kk2_trades(run)
        T[nm + "_through"] = kk2_trades(run_thr)
        sig[nm] = {p: run[p]["sig"] for p in PAIRS}
    for nm, d in T.items():
        if not nm.endswith("_through"):
            print("controls", nm, len(d), flush=True)
            d["ctrl"] = controls(d)
        E[nm] = splits(d)
    cov = {}
    for nm, s in sig.items():
        cs, c = coverage(s, fx)
        cov[nm] = cs
    ov = {}
    for a in ("bot_native",):
        for b in KK2:
            ov[f"{a} in {b}"] = overlap(T[a], T[b])
            ov[f"{b} in {a}"] = overlap(T[b], T[a])
    orders = {nm: int(sum(len(x) for x in s.values())) for nm, s in sig.items()}
    stories = {p: r["stories"] for p, r in bot.items()}
    js = dict(doc=__doc__, pairs=PAIRS, cut=str(CUT), spreads={p: spread_pips(p) for p in PAIRS}, slip=SLIP,
              bot_cfg={k: (v if not isinstance(v, float) or np.isfinite(v) else "inf") for k, v in bot_cfg()[1].items()},
              results=E, coverage=cov, overlap=ov, orders=orders, bot_stories=stories)
    json.dump(js, open(os.path.join(HERE, "side_by_side.json"), "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    md = tables(js)
    open(os.path.join(HERE, "side_by_side_tables.md"), "w").write(md)
    print(md)


def tables(js):
    E, cov, ov = js["results"], js["coverage"], js["overlap"]
    L = ["| run | trades | per pair-week | win | gross R [95% CI month] | net R [95% CI month] | PF net | max DD net R | total net R | random-time control (gross) | engine - control [CI] | stop pips med | RR med |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for nm, s in E.items():
        a = s["ALL"]
        if a.get("n", 0) < 3:
            L.append(f"| {nm} | {a.get('n', 0)} |" + " - |" * 11)
            continue
        ctrl = f"{a['ctrl']:+.3f}" if "ctrl" in a else "-"
        dif = fmt(a, "diff") if "diff" in a else "-"
        L.append(f"| {nm} | {a['n']} | {a['per_pair_week']:.3f} | {a['win']:.1%} | {fmt(a, 'gross')} | {fmt(a)} | {a['pf_net']:.2f} | {a['maxdd_net']:.1f} | "
                 f"{a['total_net']:+.1f} | {ctrl} | {dif} | {a['stop_pips_med']:.1f} | {a['rr_med']:.1f} |")
    L += ["", "| run | FX only net R | TRAIN net R | TEST net R |", "|---|---|---|---|"]
    for nm, s in E.items():
        L.append(f"| {nm} | {fmt(s['FX'])} | {fmt(s['TRAIN'])} | {fmt(s['TEST'])} |")
    years = sorted({y for s in E.values() for y in s["ALL"].get("by_year", {})})
    L += ["", "Net R by year: mean (n, total)", "", "| run | " + " | ".join(map(str, years)) + " |", "|---|" + "---|" * len(years)]
    for nm, s in E.items():
        by = s["ALL"].get("by_year", {})
        L.append(f"| {nm} | " + " | ".join(f"{by[y]['net']:+.2f} ({by[y]['n']}, {by[y]['total_net']:+.0f})" if y in by else "-" for y in years) + " |")
    main = [nm for nm in E if nm in ("bot_native", "kk2_primary", "kk2_graded")]
    L += ["", "Net R by pair: mean (n, total)", "", "| pair | " + " | ".join(main) + " |", "|---|" + "---|" * len(main)]
    for p in js["pairs"]:
        cells = []
        for nm in main:
            b = E[nm]["ALL"].get("by_pair", {}).get(p)
            cells.append(f"{b['net']:+.2f} ({b['n']}, {b['total_net']:+.0f})" if b else "-")
        L.append(f"| {p} | " + " | ".join(cells) + " |")
    L += ["", "Coverage of Kevin's FX Telegram trades (HAD_IT vs direction flipped; adj [95% CI])", "",
          "| engine | orders placed | TRAIN | TEST |", "|---|---|---|---|"]
    for nm, c in cov.items():
        f = lambda x: f"{x['had']}/{x['n']} vs {x['ctrl']} -> {x['adj']:+d} [{x['ci'][0]:+d}, {x['ci'][1]:+d}]"
        L.append(f"| {nm} | {js['orders'][nm]} | {f(c['TRAIN'])} | {f(c['TEST'])} |")
    L += ["", "Overlap (filled trades, same pair + direction, entries within 1 day)", "", "| | n | matched | share |", "|---|---|---|---|"]
    for k, v in ov.items():
        L.append(f"| {k} | {v['n']} | {v['matched']} | {v['share']:.1%} |" if v["n"] else f"| {k} | 0 | - | - |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "report"
    if what == "bot":
        stage_bot()
    elif what == "kk2":
        stage_kk2()
    elif what == "lookahead":
        r = lookahead_check()
        json.dump(r, open(os.path.join(HERE, "bot_lookahead.json"), "w"), indent=1)
    else:
        report()
