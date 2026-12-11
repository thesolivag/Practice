"""ENGINE_ALIGNMENT: the kk2 engine with the findings from Kevin's real Telegram trades, as params, tested on (1) coverage of his trades and
(2) standalone profitability over the full H1 history of 26 pairs.

python3 -m kk2.telegram.align_eval            -> kk2/telegram/align_eval.json + kk2/telegram/align_eval_tables.md (prints the tables)

PRE-REGISTERED (written before any variant was run; not changed afterwards)
Split: TRAIN / TEST = Kevin's FX trades with an entry split at the median first_post_time (compare.py, cut 2025-12-02 09:20 UTC).  For the
  profitability study the same cut splits engine trades by entry time (TRAIN = full history before the cut, TEST = after).
(1) Coverage = compare.py's HAD_IT: an engine order in his direction created in [A-5d, A] (A = his first post) with entry within
  max(his stop distance, 5 pips) of his entry (10 pips if no stop drawn).  Chance control = the same test with his direction flipped.
  Chance-adjusted coverage = HAD_IT - flipped, per split; 95% CI = bootstrap over trades of the paired difference.
(2) Profitability, every engine trade of the variant (all ladders together), profit_eval.py rules: cancel_gap_beyond_stop on (default),
  same-bar stop-first, touch fill (primary) and trade-through fill (fill_through_pips=1.0) as a second engine run, costs = mid spread by pair
  class + 0.5 pip slippage on stop-type exits (on the remaining fraction for partial exits).  Mean R with 95% month-cluster bootstrap CI.
  Random-time chance control: per trade K=50 draws, same pair, entry at the open of a random H1 bar within +-30 days, random direction, same
  stop pips, same RR and the same exit rule (partial/BE); engine - control gross R, month-cluster CI.
Selection (TRAIN only):
  coverage-supported  = TRAIN chance-adjusted coverage > DEFAULT's TRAIN chance-adjusted coverage
  profit-supported    = TRAIN net mean R (touch) > DEFAULT's TRAIN net mean R
  A default changes only if a variant is coverage-supported AND profit-supported on TRAIN and both hold again on TEST (run once).
  Combined "aligned" engine: per family (a, b, c, d, f) the member with the highest TRAIN chance-adjusted coverage among the coverage-supported
  ones (ties: higher TRAIN net R); family (e, exits) by TRAIN net mean R among those better than single-target.  Built on TRAIN only.
"""
import json, os, sys
from collections import OrderedDict
from dataclasses import replace
from multiprocessing import Pool

import numpy as np
import pandas as pd

from kk2.engine.params import PRE_ALIGN
from kk2.engine.entry import pip_size
from kk2.replay import profit_eval as PE
from kk2.telegram.build import HERE, pip

D = PRE_ALIGN                 # the engine default when this study was run (target_mode="nearest"); "default" below = this
G2 = replace(D, gate_mode="grade", min_align_score=2)
VARIANTS = OrderedDict([
    ("default", ("base", D)),
    ("ct", ("base", replace(D, gate_mode="counter_trend"))),
    ("grade0", ("a", replace(D, gate_mode="grade", min_align_score=0))),
    ("grade2", ("a", G2)),
    ("grade3", ("a", replace(D, gate_mode="grade", min_align_score=3))),
    ("h1", ("b", replace(D, d_confirm_h1=True))),
    ("grade2_h1", ("b", replace(G2, d_confirm_h1=True))),
    ("first_ok", ("c", replace(D, target_mode="first_ok"))),
    ("story", ("c", replace(D, target_mode="story"))),
    ("buf2", ("d", replace(D, stop_buffer_min_pips=2.0))),
    ("floor7", ("d", replace(D, stop_min_total_pips=7.0))),
    ("p1be1", ("e", replace(D, partial_r=1.0, be_r=1.0))),
    ("p2be2", ("e", replace(D, partial_r=2.0, be_r=2.0))),
    ("be3", ("e", replace(D, be_r=3.0))),
    ("block3", ("f", replace(D, opp_block_r=3.0))),
])
THR = 1.0                     # trade-through fill variant (pips)
K_CTRL = 50
W_ORDER = pd.Timedelta(days=5)


# ------------------------------------------------------------------ runs
def run_variant(p):
    jobs = [(pr, p) for pr in PE.PAIRS] + [(pr, replace(p, fill_through_pips=THR)) for pr in PE.PAIRS]
    with Pool(4) as pool:
        out = pool.map(PE.run_pair, jobs)
    n = len(PE.PAIRS)
    return {pr: o for pr, o in out[:n]}, {pr: o for pr, o in out[n:]}


def tdf(run):
    d = PE.trades_df(run)
    d["ladder"] = d["ladder"].astype(str)
    if "stop_frac" not in d.columns:
        d["stop_frac"] = (d["reason"] == "stop").astype(float)
    d["stop_frac"] = d["stop_frac"].fillna((d["reason"] == "stop").astype(float))
    d["net"] = PE.with_costs(d, "r", "mid", True, "stop_frac")
    return d


# ------------------------------------------------------------------ coverage
def his_trades():
    T = json.load(open(os.path.join(HERE, "kevin_trades.json")))["trades"]
    fx = [t for t in T if t["pair"] != "XAUUSD" and t["entry"] is not None]
    times = sorted(pd.Timestamp(t["first_post_time"]) for t in fx)
    return fx, times[len(times) // 2]


def coverage(run, fx, cut):
    rows = []
    for t in fx:
        s = run[t["pair"]]["sig"]
        A = pd.Timestamp(t["first_post_time"])
        p = pip(t["pair"])
        sd = abs(t["entry"] - t["stop"]) if t["stop"] is not None else 10 * p
        tol = max(sd, 5 * p)
        d = 1 if t["direction"] == "buy" else -1
        w = s[(s.time >= A - W_ORDER) & (s.time <= A)] if len(s) else s
        near = w[(w.entry - t["entry"]).abs() <= tol] if len(w) else w
        mine = near[near.dir == d] if len(near) else near
        rows.append({"trade_id": t["trade_id"], "split": "TRAIN" if A < cut else "TEST", "had": bool(len(mine)),
                     "ctrl": bool(len(near) and (near.dir == -d).any()),
                     "eng_stop_pips": float((mine.entry - mine.stop).abs().iloc[(mine.entry - t["entry"]).abs().argmin()] / p) if len(mine) else None,
                     "eng_rr": float(mine.rr.iloc[(mine.entry - t["entry"]).abs().argmin()]) if len(mine) else None,
                     "his_stop_pips": t["stop_pips"], "his_rr": t["rr_planned"]})
    return pd.DataFrame(rows)


def cov_summary(c):
    out = {}
    for sp in ("TRAIN", "TEST"):
        g = c[c.split == sp]
        diff = g.had.astype(int).to_numpy() - g.ctrl.astype(int).to_numpy()
        rng = np.random.default_rng(3)
        bs = diff[rng.integers(0, len(diff), (4000, len(diff)))].sum(1)
        out[sp] = dict(n=len(g), had=int(g.had.sum()), ctrl=int(g.ctrl.sum()), adj=int(diff.sum()),
                       ci=(int(np.percentile(bs, 2.5)), int(np.percentile(bs, 97.5))))
    return out


# ------------------------------------------------------------------ random-time control with the variant's exit rule
def ctrl_one(P, k0, s, e, risk, rr, pr, fr, br, W=3000):
    if pr <= 0 and br <= 0:
        return PE.control_sim(P, k0, s, e, risk, rr, "pess")[0]
    k1 = min(k0 + W, len(P["t"]))
    H, L, O = P["h"][k0:k1], P["l"][k0:k1], P["o"][k0:k1]
    fh, al, op = ((H - e) / risk, (L - e) / risk, (O - e) / risk) if s > 0 else ((e - L) / risk, (e - H) / risk, (e - O) / risk)
    INF = 10 ** 9
    first = lambda m: int(m.argmax()) if m.any() else INF
    js0, jt = first(al <= -1.0), first(fh >= rr)
    jp = first(fh >= pr) if pr > 0 else INF
    jb = first(fh >= br) if br > 0 else INF
    if js0 <= jb or jb == INF:
        jsE, be = js0, False
    else:
        m2 = al[jb + 1:] <= 0.0
        jsE, be = ((jb + 1 + int(m2.argmax())) if m2.any() else INF), True
    got, rem = (fr * pr, 1 - fr) if jp < jsE and jp <= jt else (0.0, 1.0)
    if jt < jsE and jt < INF:
        return got + rem * rr
    if jsE == INF:
        return np.nan
    lvl = 0.0 if be else -1.0
    px = op[jsE] if (jsE > 0 and op[jsE] <= lvl) else lvl
    return got + rem * px


def controls(px, d, p, K=K_CTRL, window_days=30):
    rng = np.random.default_rng(7)
    out = []
    for r in d.itertuples():
        P = px.d[r.pair]
        k0 = px.idx(r.pair, r.entry_time)
        t0 = P["t"][k0]
        lo = int(np.searchsorted(P["t"], t0 - window_days * 86400 * 10 ** 9))
        hi = int(np.searchsorted(P["t"], t0 + window_days * 86400 * 10 ** 9))
        v = []
        for _ in range(K):
            kk = int(rng.integers(lo, hi))
            s = 1 if rng.random() < 0.5 else -1
            v.append(ctrl_one(P, kk, s, P["o"][kk], r.risk, r.rr, p.partial_r, p.partial_frac, p.be_r))
        v = np.array(v, float)
        out.append(np.nanmean(v) if np.isfinite(v).any() else np.nan)
    return np.array(out, float)


def prof_summary(d, px, p, cut):
    res = {}
    d = d.copy()
    d["ctrl"] = controls(px, d, p)
    for sp, g in (("ALL", d), ("TRAIN", d[d.entry_time < cut]), ("TEST", d[d.entry_time >= cut])):
        if len(g) < 3:
            res[sp] = dict(n=len(g)); continue
        m = g.ctrl.notna()
        diff = (g.r - g.ctrl)[m].to_numpy()
        res[sp] = dict(n=len(g), win=float((g.r > 0).mean()), gross=float(g.r.mean()), gross_ci=PE.boot_ci(g.r.to_numpy(), clusters=g.ym.to_numpy()),
                       net=float(g.net.mean()), net_ci=PE.boot_ci(g.net.to_numpy(), clusters=g.ym.to_numpy()),
                       ctrl=float(g.ctrl[m].mean()), diff=float(diff.mean()), diff_ci=PE.boot_ci(diff, clusters=g.ym.to_numpy()[m.to_numpy()]),
                       stop_pips_q=[round(float(x), 1) for x in g.risk_pips.quantile([.25, .5, .75])], rr_med=float(g.rr.median()))
    return res


def thr_summary(d, cut):
    res = {}
    for sp, g in (("ALL", d), ("TRAIN", d[d.entry_time < cut]), ("TEST", d[d.entry_time >= cut])):
        res[sp] = dict(n=len(g), gross=float(g.r.mean()) if len(g) else None, net=float(g.net.mean()) if len(g) else None,
                       net_ci=PE.boot_ci(g.net.to_numpy(), clusters=g.ym.to_numpy()) if len(g) > 2 else None)
    return res


def order_stats(run, t0, t1):
    s = pd.concat([run[pr]["sig"].assign(pair=pr) for pr in PE.PAIRS if len(run[pr]["sig"])], ignore_index=True)
    s = s[(s.time >= t0) & (s.time <= t1)]
    sp = (s.entry - s.stop).abs() / s.pair.map(pip_size)
    out = dict(orders=len(s), stop_pips_q=[round(float(x), 1) for x in sp.quantile([.1, .25, .5, .75, .9])],
               stop_le10=float((sp <= 10).mean()), stop_le15=float((sp <= 15).mean()),
               rr_q=[round(float(x), 1) for x in s.rr.quantile([.25, .5, .75])])
    if "f_align_score" in s.columns:
        out["align_score_share"] = {int(k): round(float(v), 3) for k, v in s.f_align_score.value_counts(normalize=True).sort_index().items()}
    if "f_h1_confirm" in s.columns:
        out["h1_confirm_share"] = float(s.f_h1_confirm.fillna(False).astype(bool).mean())
    if "f_target_kind" in s.columns:
        out["target_kind"] = {str(k): int(v) for k, v in s.f_target_kind.value_counts().items()}
    return out


def evaluate(name, p, fx, cut, px, t0, t1):
    run, run_thr = run_variant(p)
    c = coverage(run, fx, cut)
    d = tdf(run)
    dt = tdf(run_thr)
    return {"cov": cov_summary(c), "cov_rows": c.to_dict("records"), "prof": prof_summary(d, px, p, cut), "thr": thr_summary(dt, cut),
            "orders": order_stats(run, t0, t1), "grades": grade_split(d, cut)}


def grade_split(d, cut):
    """does the new grade/flag rank outcomes?  net mean R per value, TRAIN and TEST (descriptive; not used for selection)."""
    out = {}
    for col in ("f_align_score", "f_h1_confirm", "f_target_kind", "partial"):
        if col not in d.columns:
            continue
        v = d[col].astype(object).where(d[col].notna(), "none" if col != "f_h1_confirm" else False).astype(str)
        if v.nunique() < 2:
            continue
        out[col] = {sp: {k: dict(n=int(len(g)), net=round(float(g.net.mean()), 3), gross=round(float(g.r.mean()), 3))
                         for k, g in dd.groupby(v[dd.index])}
                    for sp, dd in (("TRAIN", d[d.entry_time < cut]), ("TEST", d[d.entry_time >= cut]))}
    return out


def select(R):
    """TRAIN-only selection (see module doc)."""
    base_cov = R["default"]["cov"]["TRAIN"]["adj"]
    base_net = R["default"]["prof"]["TRAIN"]["net"]
    sel = {}
    for nm, v in R.items():
        if nm == "default":
            continue
        cs = v["cov"]["TRAIN"]["adj"] > base_cov
        ps = v["prof"]["TRAIN"]["net"] > base_net
        sel[nm] = dict(cov_train=bool(cs), prof_train=bool(ps))
    combo = {}
    for fam in ("a", "b", "c", "d", "f"):
        mem = [nm for nm, (f, _) in VARIANTS.items() if f == fam and sel.get(nm, {}).get("cov_train")]
        if mem:
            combo[fam] = max(mem, key=lambda nm: (R[nm]["cov"]["TRAIN"]["adj"], R[nm]["prof"]["TRAIN"]["net"]))
    mem = [nm for nm, (f, _) in VARIANTS.items() if f == "e" and sel.get(nm, {}).get("prof_train")]
    if mem:
        combo["e"] = max(mem, key=lambda nm: R[nm]["prof"]["TRAIN"]["net"])
    return sel, combo


def combo_params(combo):
    p = D
    for fam in ("a", "b", "c", "d", "e", "f"):
        if fam not in combo:
            continue
        v = VARIANTS[combo[fam]][1]
        ch = {f: getattr(v, f) for f in v.__dataclass_fields__ if getattr(v, f) != getattr(D, f)}
        p = replace(p, **ch)
    return p


def fmt_cov(c):
    return f"{c['had']}/{c['n']} vs {c['ctrl']} -> {c['adj']:+d} [{c['ci'][0]:+d}, {c['ci'][1]:+d}]"


def fmt_r(x, k="net"):
    if x.get("n", 0) < 3:
        return f"n={x.get('n', 0)}"
    ci = x[k + "_ci"]
    return f"{x[k]:+.3f} [{ci[0]:+.3f}, {ci[1]:+.3f}]"


def tables(R, sel, combo, his):
    L = ["| variant | family | TRAIN coverage: HAD_IT vs flipped -> adj [CI] | TEST coverage (once) | trades ALL | TRAIN net R [CI] | TEST net R [CI] | ALL gross R [CI] | ALL net R [CI] | ALL net R, trade-through 1 pip | engine - random-time (ALL, gross) [CI] | TRAIN: cov / profit supported |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for nm, v in R.items():
        fam = VARIANTS[nm][0] if nm in VARIANTS else "combo"
        s = sel.get(nm, {})
        P = v["prof"]
        L.append(f"| {nm} | {fam} | {fmt_cov(v['cov']['TRAIN'])} | {fmt_cov(v['cov']['TEST'])} | {P['ALL']['n']} | {fmt_r(P['TRAIN'])} | {fmt_r(P['TEST'])} | {fmt_r(P['ALL'], 'gross')} | "
                 f"{fmt_r(P['ALL'])} | {fmt_r(v['thr']['ALL'])} | {fmt_r(P['ALL'], 'diff')} | {'-' if nm == 'default' else ('yes' if s.get('cov_train') else 'no') + ' / ' + ('yes' if s.get('prof_train') else 'no')} |")
    L.append("")
    L.append("Orders over his active period (all pairs): stop pips p10/25/50/75/90, share <=10 / <=15 pips, planned RR p25/50/75; his FX stops: " + json.dumps(his))
    L.append("")
    L.append("| variant | orders | stop pips p10/25/50/75/90 | <=10 pips | <=15 pips | RR p25/50/75 | align score share (0-4) | extra |\n|---|---|---|---|---|---|---|---|")
    for nm, v in R.items():
        o = v["orders"]
        ex = {k: o[k] for k in ("h1_confirm_share", "target_kind") if k in o}
        L.append(f"| {nm} | {o['orders']} | {o['stop_pips_q']} | {o['stop_le10']:.0%} | {o['stop_le15']:.0%} | {o['rr_q']} | {o.get('align_score_share', {})} | {ex} |")
    L.append("")
    L.append("Do the new grades/flags rank outcomes? net mean R (n) per value, TRAIN | TEST:\n")
    for nm, v in R.items():
        for col, sp in v.get("grades", {}).items():
            if col == "f_align_score" and nm not in ("grade0", "aligned_combo"):
                continue
            L.append(f"- {nm} `{col}`: TRAIN " + ", ".join(f"{k}: {x['net']:+.3f} ({x['n']})" for k, x in sp["TRAIN"].items())
                     + " | TEST " + ", ".join(f"{k}: {x['net']:+.3f} ({x['n']})" for k, x in sp["TEST"].items()))
    L.append("")
    L.append("TRAIN-chosen combination: " + json.dumps(combo))
    return "\n".join(L) + "\n"


def main():
    fx, cut = his_trades()
    px = PE.Px()
    t0 = min(pd.Timestamp(t["first_post_time"]) for t in fx) - W_ORDER
    t1 = max(pd.Timestamp(t["first_post_time"]) for t in fx)
    names = sys.argv[1].split(",") if len(sys.argv) > 1 else list(VARIANTS)
    R = OrderedDict()
    for nm in names:
        print("running", nm, flush=True)
        R[nm] = evaluate(nm, VARIANTS[nm][1], fx, cut, px, t0, t1)
    sel, combo = select(R)
    if combo:
        cp = combo_params(combo)
        print("running combo", combo, flush=True)
        R["aligned_combo"] = evaluate("aligned_combo", cp, fx, cut, px, t0, t1)
        sel["aligned_combo"] = dict(cov_train=R["aligned_combo"]["cov"]["TRAIN"]["adj"] > R["default"]["cov"]["TRAIN"]["adj"],
                                    prof_train=R["aligned_combo"]["prof"]["TRAIN"]["net"] > R["default"]["prof"]["TRAIN"]["net"])
    hs = pd.Series([t["stop_pips"] for t in fx if t["stop_pips"]], dtype=float)
    his = {"n": int(len(hs)), "q10_25_50_75_90": [round(float(x), 1) for x in hs.quantile([.1, .25, .5, .75, .9])],
           "le10": round(float((hs <= 10).mean()), 2), "le15": round(float((hs <= 15).mean()), 2),
           "rr_q25_50_75": [round(float(x), 1) for x in pd.Series([t["rr_planned"] for t in fx if t["rr_planned"]]).quantile([.25, .5, .75])]}
    # his alignment score at his post time (engine MRB dirs as of A, compare.json 'ct' run)
    cj = json.load(open(os.path.join(HERE, "compare.json")))["trades"]
    sc = []
    for r in cj:
        d = 1 if r["direction"] == "buy" else -1
        dirs = r["ct"]["dirs_at_A"]
        sc.append(sum(1 for tf in ("M", "W", "D", "4H") if dirs.get(tf) == d))
    his["align_score_share"] = {k: round(v, 3) for k, v in pd.Series(sc).value_counts(normalize=True).sort_index().items()}
    md = tables(R, sel, combo, his)
    print(md)
    js = {"doc": __doc__, "cut": str(cut), "his": his, "selection": sel, "combo": combo,
          "variants": {nm: {k: v for k, v in r.items() if k != "cov_rows"} for nm, r in R.items()},
          "cov_rows": {nm: r["cov_rows"] for nm, r in R.items()}}
    json.dump(js, open(os.path.join(HERE, "align_eval.json"), "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    open(os.path.join(HERE, "align_eval_tables.md"), "w").write(md)


if __name__ == "__main__":
    main()
