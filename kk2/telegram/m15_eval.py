"""ENGINE_M15: the kk2 engine on M15 base data (26 FX pairs + XAUUSD, 2022-12-01 .. 2026-12-04, cTrader bid), re-tested with the protocols
already in the repo (align_eval.py = compare.py coverage + profit_eval.py profitability).

python3 -m kk2.telegram.m15_eval [names]   -> kk2/telegram/m15_eval.json + kk2/telegram/m15_eval_tables.md

PRE-REGISTERED (written before any M15 variant was run; not changed afterwards)
Configs (all fed M15 bars; `exec_tf` = bar used for fills / exits):
  ref_h1_nearest  PRE_ALIGN, exec 1H        the old H1 engine (4H+1H entries, nearest target) on the same data: the bridge to earlier reports
  ref_h1_story    DEFAULT,   exec 1H        the current H1 default (target_mode=story)
  primary         TAUGHT (4H+2H entries), story target, exec M15          <- PRIMARY MODEL (taught entry TFs; course fact settled by the user)
  primary_nearest TAUGHT, target_mode=nearest, exec M15                   (the story default is kept; nearest reported as asked)
  h1var           TAUGHT_1H (4H+2H+1H: 1H as the tighter-risk variant), story, exec M15;    h1var_nearest likewise
  ltf             TAUGHT_LTF (4H/2H zone refined on 30m -> 15m + inducement), story, exec M15;   ltf_nearest likewise
Split: TRAIN / TEST cut = 2025-12-02 09:20 UTC (compare.py: median first post of his FX trades with an entry).  Engine trades split by entry time.
(1) Coverage = compare.py HAD_IT (order in his direction created in [A-5d, A], entry within max(his stop, 5 pips) of his entry; 10 pips if no
    stop) vs the same test with his direction flipped; adj = HAD_IT - flipped, bootstrap CI over trades.  Reported for his FX trades (same
    243 as before) and for FX + XAUUSD (XAU pip = $0.10, as telegram/build.pip).
(2) Profitability = every engine trade, 27 pairs, full history: touch fill (primary) and trade-through 1 pip (second engine run); stop-first
    on a same-bar stop/target (M15 bar for exec M15, H1 bar for exec 1H; count reported); costs = profit_eval mid spread by pair class
    (XAUUSD $0.30 = 3 pips) + 0.5 pip slippage on stop-type exits (XAUUSD $0.10 = 1 pip).  Mean R, 95% month-cluster bootstrap CI.
    Random-time control: 50 draws per trade, same pair, entry at the open of a random whole-hour M15 bar within +-30 days, random direction,
    same stop pips, same RR, same exit rule, walked on M15 bars stop-first; engine - control gross R with month-cluster CI.
Selection (TRAIN only):
  The primary model is fixed (taught 4H/2H, story target) and is always reported.  target_mode stays `story` (the previous session's
  default); `nearest` is reported next to it, not re-selected.
  A variant (h1var, ltf) is TRAIN-supported if its TRAIN chance-adjusted coverage (FX) > primary's AND its TRAIN net mean R > primary's.
  It is recommended over the primary only if both hold again on TEST (run once).
  An edge is claimed only if the TRAIN-chosen config's TEST net mean R has a 95% month-cluster CI above 0.
(3) Kevin's 17 pre-trade setups (VERIFY_M1.md, +2.71R on M1): per setup and config, HAD_IT, and the nearest engine order in his direction
    created in [A-5d, A+1d] (entry distance, stop pips, target, RR) vs his, and its outcome if it filled.  Descriptive only.
"""
import hashlib, json, os, pickle, sys
from collections import OrderedDict
from dataclasses import replace
from multiprocessing import Pool

import numpy as np
import pandas as pd

from kk2.engine.bars import load_bars, drop_off_session
from kk2.engine.engine import Engine
from kk2.engine.entry import pip_size
from kk2.engine.params import DEFAULT, PRE_ALIGN, TAUGHT, TAUGHT_1H, TAUGHT_LTF
from kk2.replay import profit_eval as PE
from kk2.replay import run_replay as RR
from kk2.telegram import align_eval as AE
from kk2.telegram.build import HERE, pip

BARS = os.environ.get("KK2_BARS", "/tmp/claude-0/s/439278906345/scratchpad/bars")
PAIRS = sorted(f[:6] for f in os.listdir(BARS) if f.endswith("_M15.csv.gz"))
CUT = pd.Timestamp("2025-12-02 09:20:35", tz="UTC")       # asserted against align_eval.his_trades() in main()
THR = 1.0
K_CTRL = 50
W_ORDER = pd.Timedelta(days=5)
CONFIGS = OrderedDict([
    ("ref_h1_nearest", replace(PRE_ALIGN, exec_tf="1H")),
    ("ref_h1_story", replace(DEFAULT, exec_tf="1H")),
    ("primary", TAUGHT),
    ("primary_nearest", replace(TAUGHT, target_mode="nearest")),
    ("h1var", TAUGHT_1H),
    ("h1var_nearest", replace(TAUGHT_1H, target_mode="nearest")),
    ("ltf", TAUGHT_LTF),
    ("ltf_nearest", replace(TAUGHT_LTF, target_mode="nearest")),
])


def spread_pips(pair):
    return 3.0 if pair == "XAUUSD" else PE.spread_pips(pair, "mid")


def slip_pips(pair):
    return 1.0 if pair == "XAUUSD" else PE.SLIP


# ------------------------------------------------------------------ runs (cached per pair + params + engine source)
def _key(p):
    return hashlib.sha1((repr(p) + RR._engine_hash() + "m15").encode()).hexdigest()[:10]


def run_pair(args):
    pair, p = args
    os.makedirs(RR.CACHE, exist_ok=True)
    f = os.path.join(RR.CACHE, f"m15_{pair}_{_key(p)}.pkl")
    if os.path.exists(f):
        return pickle.load(open(f, "rb"))
    m = load_bars(os.path.join(BARS, f"{pair}_M15.csv.gz"))
    e = Engine(pair, m, p)
    r = e.run()
    out = {"trades": r.trades, "sig": r.signals, "rejects": dict(r.rejects), "storyB": {mm.id: mm.B for mm in r.machines}}
    pickle.dump(out, open(f, "wb"))
    return out


def run_config(p):
    jobs = [(pr, p) for pr in PAIRS] + [(pr, replace(p, fill_through_pips=THR)) for pr in PAIRS]
    with Pool(4) as pool:
        out = pool.map(run_pair, jobs)
    n = len(PAIRS)
    return dict(zip(PAIRS, out[:n])), dict(zip(PAIRS, out[n:]))


def tdf(run):
    parts = []
    for pr in PAIRS:
        t = run[pr]["trades"]
        if t is None or len(t) == 0:
            continue
        t = t.copy()
        t["B"] = t["story"].map(run[pr]["storyB"])
        parts.append(t)
    d = pd.concat(parts, ignore_index=True)
    for c in ("entry_time", "exit_time", "signal_time"):
        d[c] = pd.to_datetime(d[c], utc=True)
    d["risk"] = (d["entry"] - d["stop"]).abs()
    d["risk_pips"] = d["risk"] / d["pair"].map(pip_size)
    d["rr"] = (d["target"] - d["entry"]).abs() / d["risk"]
    d["ym"] = d["entry_time"].dt.strftime("%Y-%m")
    d["ladder"] = d["ladder"].astype(str)
    if "stop_frac" not in d.columns:
        d["stop_frac"] = (d["reason"] == "stop").astype(float)
    d["stop_frac"] = d["stop_frac"].fillna((d["reason"] == "stop").astype(float))
    d["net"] = d["r"] - d["pair"].map(spread_pips) / d["risk_pips"] - d["pair"].map(slip_pips) / d["risk_pips"] * d["stop_frac"]
    return d.sort_values("exit_time").reset_index(drop=True)


# ------------------------------------------------------------------ M15 price paths + random-time control
class PxM15:
    def __init__(self):
        self.d = {}
        for pr in PAIRS:
            m = drop_off_session(load_bars(os.path.join(BARS, f"{pr}_M15.csv.gz")))
            t = m["time"].dt.tz_convert("UTC").dt.tz_localize(None).astype("datetime64[ns]").astype("int64").to_numpy()
            self.d[pr] = dict(t=t, o=m.open.to_numpy(float), h=m.high.to_numpy(float), l=m.low.to_numpy(float),
                              hour=np.flatnonzero(m["time"].dt.minute.to_numpy() == 0))

    def idx(self, pair, ts):
        return int(np.searchsorted(self.d[pair]["t"], int(pd.Timestamp(ts).tz_convert("UTC").tz_localize(None).value)))


def controls(px, d, p, K=K_CTRL, window_days=30):
    rng = np.random.default_rng(7)
    out = []
    for r in d.itertuples():
        P = px.d[r.pair]
        k0 = min(px.idx(r.pair, r.entry_time), len(P["t"]) - 1)
        t0 = P["t"][k0]
        hrs = P["hour"]
        lo = int(np.searchsorted(P["t"][hrs], t0 - window_days * 86400 * 10 ** 9))
        hi = int(np.searchsorted(P["t"][hrs], t0 + window_days * 86400 * 10 ** 9))
        v = []
        for _ in range(K):
            kk = int(hrs[rng.integers(lo, hi)])
            s = 1 if rng.random() < 0.5 else -1
            if p.partial_r <= 0 and p.be_r <= 0:
                v.append(PE.control_sim(P, kk, s, P["o"][kk], r.risk, r.rr, "pess", W=12000)[0])
            else:
                v.append(AE.ctrl_one(P, kk, s, P["o"][kk], r.risk, r.rr, p.partial_r, p.partial_frac, p.be_r, W=12000))
        v = np.array(v, float)
        out.append(np.nanmean(v) if np.isfinite(v).any() else np.nan)
    return np.array(out, float)


def prof_summary(d, px, p):
    d = d.copy()
    d["ctrl"] = controls(px, d, p)
    res = {}
    for sp, g in (("ALL", d), ("TRAIN", d[d.entry_time < CUT]), ("TEST", d[d.entry_time >= CUT]), ("FX", d[d.pair != "XAUUSD"]), ("XAU", d[d.pair == "XAUUSD"])):
        if len(g) < 3:
            res[sp] = dict(n=len(g)); continue
        m = g.ctrl.notna()
        diff = (g.r - g.ctrl)[m].to_numpy()
        res[sp] = dict(n=len(g), win=float((g.r > 0).mean()), gross=float(g.r.mean()), gross_ci=PE.boot_ci(g.r.to_numpy(), clusters=g.ym.to_numpy()),
                       net=float(g.net.mean()), net_ci=PE.boot_ci(g.net.to_numpy(), clusters=g.ym.to_numpy()),
                       ctrl=float(g.ctrl[m].mean()), diff=float(diff.mean()), diff_ci=PE.boot_ci(diff, clusters=g.ym.to_numpy()[m.to_numpy()]),
                       ambiguous=int(g.ambiguous.astype(bool).sum()), stop_pips_q=[round(float(x), 1) for x in g.risk_pips.quantile([.25, .5, .75])],
                       rr_med=float(g.rr.median()), tf_e={str(k): int(v) for k, v in g.tf_e.value_counts().items()})
    return res


def thr_summary(d):
    res = {}
    for sp, g in (("ALL", d), ("TRAIN", d[d.entry_time < CUT]), ("TEST", d[d.entry_time >= CUT])):
        res[sp] = dict(n=len(g), gross=float(g.r.mean()) if len(g) else None, net=float(g.net.mean()) if len(g) else None,
                       net_ci=PE.boot_ci(g.net.to_numpy(), clusters=g.ym.to_numpy()) if len(g) > 2 else None)
    return res


# ------------------------------------------------------------------ coverage
def his_all():
    T = json.load(open(os.path.join(HERE, "kevin_trades.json")))["trades"]
    return [t for t in T if t["entry"] is not None]


def coverage(run, trades):
    c = AE.coverage(run, trades, CUT)
    tf = {t["trade_id"]: (t.get("chart_tf_first") or "") for t in trades}
    c["pair"] = c.trade_id.map({t["trade_id"]: t["pair"] for t in trades})
    c["his_tf"] = c.trade_id.map(tf)
    return c


def cov_block(c):
    return {"FX": AE.cov_summary(c[c.pair != "XAUUSD"]), "ALL": AE.cov_summary(c)}


def order_stats(run, t0, t1):
    s = pd.concat([run[pr]["sig"].assign(pair=pr) for pr in PAIRS if len(run[pr]["sig"])], ignore_index=True)
    s = s[(s.time >= t0) & (s.time <= t1)]
    sp = (s.entry - s.stop).abs() / s.pair.map(pip_size)
    fx = s.pair != "XAUUSD"
    return dict(orders=len(s), tf_e={str(k): int(v) for k, v in s.tf_e.value_counts().items()},
                fx_stop_pips_q=[round(float(x), 1) for x in sp[fx].quantile([.1, .25, .5, .75, .9])],
                fx_stop_le10=float((sp[fx] <= 10).mean()), xau_stop_usd_q=[round(float(x) * 0.1, 1) for x in sp[~fx].quantile([.25, .5, .75])] if (~fx).any() else None,
                rr_q=[round(float(x), 1) for x in s.rr.quantile([.25, .5, .75])])


# ------------------------------------------------------------------ Kevin's 17 pre-trade setups
def pretrade(run, trades):
    vm = {r["trade_id"]: r for r in json.load(open(os.path.join(HERE, "verify_m1.json")))["trades"]}
    pt = [t for t in trades if vm.get(t["trade_id"], {}).get("first_kind") == "pre-trade" and vm[t["trade_id"]].get("status") == "filled"]
    rows = []
    for t in pt:
        v = vm[t["trade_id"]]
        A = pd.Timestamp(t["first_post_time"])
        p = pip(t["pair"])
        d = 1 if t["direction"] == "buy" else -1
        s = run[t["pair"]]["sig"]
        tr = run[t["pair"]]["trades"]
        sd = abs(t["entry"] - t["stop"]) if t["stop"] is not None else 10 * p
        tol = max(sd, 5 * p)
        w = s[(s.time >= A - W_ORDER) & (s.time <= A + pd.Timedelta(days=1)) & (s.dir == d)] if len(s) else s
        had = bool(len(w) and ((w.time <= A) & ((w.entry - t["entry"]).abs() <= tol)).any())
        opp = bool(len(s) and ((s.time >= A - W_ORDER) & (s.time <= A) & (s.dir == -d) & ((s.entry - t["entry"]).abs() <= tol)).any())
        row = dict(trade_id=t["trade_id"], pair=t["pair"], dir=t["direction"], his_entry=t["entry"], his_stop_pips=round(sd / p, 1),
                   his_rr=round(abs(t["target"] - t["entry"]) / sd, 1), his_r=v.get("r_sf"), had_it=had, opposite_order=opp, n_same_dir=int(len(w)))
        if len(w):
            o = w.iloc[(w.entry - t["entry"]).abs().argmin()]
            row.update(eng_created=str(o.time), eng_tf=o.tf_e, eng_dist_pips=round(abs(o.entry - t["entry"]) / p, 1),
                       eng_stop_pips=round(abs(o.entry - o.stop) / p, 1), eng_rr=round(float(o.rr), 1),
                       eng_target_vs_his_pips=round((o.target - t["target"]) * d / p, 1), eng_status=o.status)
            if len(tr):
                x = tr[tr.order == o.order]
                row["eng_r"] = round(float(x.r.iloc[0]), 2) if len(x) else None
        rows.append(row)
    return rows


# ------------------------------------------------------------------ main
def evaluate(nm, p, trades, px, t0, t1):
    run, run_thr = run_config(p)
    c = coverage(run, trades)
    d, dt = tdf(run), tdf(run_thr)
    rej = {}
    for pr in PAIRS:
        for k, v in run[pr]["rejects"].items():
            rej[k] = rej.get(k, 0) + v
    return {"cov": cov_block(c), "cov_rows": c.to_dict("records"), "prof": prof_summary(d, px, p), "thr": thr_summary(dt),
            "orders": order_stats(run, t0, t1), "pretrade": pretrade(run, trades), "rejects": rej}


def select(R):
    base = R["primary"]
    out = {}
    for nm in ("h1var", "ltf"):
        if nm not in R:
            continue
        v = R[nm]
        tr = v["cov"]["FX"]["TRAIN"]["adj"] > base["cov"]["FX"]["TRAIN"]["adj"] and v["prof"]["TRAIN"]["net"] > base["prof"]["TRAIN"]["net"]
        te = v["cov"]["FX"]["TEST"]["adj"] > base["cov"]["FX"]["TEST"]["adj"] and v["prof"]["TEST"]["net"] > base["prof"]["TEST"]["net"]
        out[nm] = dict(train_supported=bool(tr), test_holds=bool(te), recommended=bool(tr and te))
    return out


def fmt_cov(c):
    return f"{c['had']}/{c['n']} vs {c['ctrl']} -> {c['adj']:+d} [{c['ci'][0]:+d}, {c['ci'][1]:+d}]"


def tables(R, sel):
    L = ["| config | TRAIN cov FX | TEST cov FX (once) | TEST cov FX+XAU | trades ALL | same-bar ambiguous | TRAIN net R | TEST net R (once) | ALL gross R | ALL net R | XAU net R (n) | ALL net, trade-through | engine - random (ALL gross) |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for nm, v in R.items():
        P = v["prof"]
        xau = P.get("XAU", {})
        L.append(f"| {nm} | {fmt_cov(v['cov']['FX']['TRAIN'])} | {fmt_cov(v['cov']['FX']['TEST'])} | {fmt_cov(v['cov']['ALL']['TEST'])} | {P['ALL']['n']} | {P['ALL']['ambiguous']} | "
                 f"{AE.fmt_r(P['TRAIN'])} | {AE.fmt_r(P['TEST'])} | {AE.fmt_r(P['ALL'], 'gross')} | {AE.fmt_r(P['ALL'])} | "
                 f"{(format(xau['net'], '+.3f') + ' (' + str(xau['n']) + ')') if xau.get('n', 0) >= 3 else 'n=' + str(xau.get('n', 0))} | {AE.fmt_r(v['thr']['ALL'])} | {AE.fmt_r(P['ALL'], 'diff')} |")
    L.append("")
    L.append("| config | orders (his period) | by entry TF | FX stop pips p10/25/50/75/90 | FX <=10 pips | XAU stop $ p25/50/75 | RR p25/50/75 | trades by entry TF |\n|---|---|---|---|---|---|---|---|")
    for nm, v in R.items():
        o = v["orders"]
        L.append(f"| {nm} | {o['orders']} | {o['tf_e']} | {o['fx_stop_pips_q']} | {o['fx_stop_le10']:.0%} | {o['xau_stop_usd_q']} | {o['rr_q']} | {v['prof']['ALL']['tf_e']} |")
    L.append("")
    L.append("Variant selection (TRAIN only, primary = reference): " + json.dumps(sel))
    L.append("")
    for nm in ("primary", "h1var", "ltf"):
        if nm not in R:
            continue
        L.append(f"\nKevin's 17 pre-trade setups, config `{nm}`:\n")
        L.append("| trade | pair | dir | his R (M1) | HAD_IT | flipped | same-dir orders [A-5d, A+1d] | eng TF | entry dist pips | stop pips his / eng | RR his / eng | eng target - his (pips, + = farther) | eng status | eng R |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for r in R[nm]["pretrade"]:
            L.append(f"| {r['trade_id']} | {r['pair']} | {r['dir']} | {r['his_r']} | {'yes' if r['had_it'] else 'no'} | {'yes' if r['opposite_order'] else 'no'} | {r['n_same_dir']} | {r.get('eng_tf', '-')} | "
                     f"{r.get('eng_dist_pips', '-')} | {r['his_stop_pips']} / {r.get('eng_stop_pips', '-')} | {r['his_rr']} / {r.get('eng_rr', '-')} | {r.get('eng_target_vs_his_pips', '-')} | {r.get('eng_status', '-')} | {r.get('eng_r', '-')} |")
    return "\n".join(L) + "\n"


def main():
    fx, cut = AE.his_trades()
    assert cut == CUT, cut
    trades = his_all()
    px = PxM15()
    t0 = min(pd.Timestamp(t["first_post_time"]) for t in trades) - W_ORDER
    t1 = max(pd.Timestamp(t["first_post_time"]) for t in trades)
    names = sys.argv[1].split(",") if len(sys.argv) > 1 else list(CONFIGS)
    R = OrderedDict()
    for nm in names:
        print("running", nm, flush=True)
        R[nm] = evaluate(nm, CONFIGS[nm], trades, px, t0, t1)
        print(" ", {k: R[nm]["cov"]["FX"][k]["adj"] for k in ("TRAIN", "TEST")}, {k: round(R[nm]["prof"][k].get("net", float("nan")), 3) for k in ("TRAIN", "TEST", "ALL")}, flush=True)
    sel = select(R) if "primary" in R else {}
    md = tables(R, sel)
    print(md)
    js = {"doc": __doc__, "cut": str(CUT), "pairs": PAIRS, "selection": sel,
          "configs": {nm: {k: v for k, v in r.items() if k != "cov_rows"} for nm, r in R.items()},
          "cov_rows": {nm: r["cov_rows"] for nm, r in R.items()}}
    json.dump(js, open(os.path.join(HERE, "m15_eval.json"), "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    open(os.path.join(HERE, "m15_eval_tables.md"), "w").write(md)


if __name__ == "__main__":
    main()
