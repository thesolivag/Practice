"""Evaluation of the spec/05 modules (counter-trend ladder, 2H, engulf bias, retest of BOS) against Kevin's records and over the full price history.

python3 -m kk2.replay.ct_eval [--out kk2/replay/out/ct_eval.json]

Views (a view = the subset of engine orders that belongs to the thing being judged; with-trend and counter-trend orders are NEVER pooled unless the view says so):
  WT_base   default engine, ladder WT                           (baseline, unchanged)
  CT        gate_mode=counter_trend, ladder CT orders only
  2H        use_2h, ladder WT orders (4H + 2H + 1H entries); 2H-only subset reported too
  EB        engulf_bias, ladder EB orders only (1H entries)
  RB        retest_bos, ladder RB orders only
  COMBINED  CT + 2H + EB + RB, all ladders pooled (reported as combined, plus the per-ladder split)
Scoring reuses run_replay (trade dir / no-trade / bias / FP) and setup_score (tier 1 strict, tier 2 setup, tier 2b). HOLD-OUT is CONTAMINATED for these rules (WHY_NOT_ALIGNED read it).
"""
import json, os, sys
from dataclasses import replace
from multiprocessing import Pool
import numpy as np
import pandas as pd

from kk2.engine.bars import load_h1
from kk2.engine.params import PRE_ALIGN as DEFAULT   # pre-ENGINE_ALIGNMENT default (target_mode="nearest"), so the reports written with it reproduce
from kk2.replay import run_replay as RR
from kk2.replay import setup_score as SS

HERE = os.path.dirname(os.path.abspath(__file__))
PAIRS = sorted(f[:6] for f in os.listdir(RR.PRICES) if f.endswith("_H1.csv.gz"))
GT = {r["id"]: r for r in json.load(open(os.path.join(HERE, "ground_truth.json")))}
SPLIT = json.load(open(os.path.join(HERE, "split.json")))

CFG = {
    "base": DEFAULT,
    "ct": replace(DEFAULT, gate_mode="counter_trend"),
    "h2": replace(DEFAULT, use_2h=True),
    "eb": replace(DEFAULT, engulf_bias=True),
    "rb": replace(DEFAULT, retest_bos=True),
    "all": replace(DEFAULT, gate_mode="counter_trend", use_2h=True, engulf_bias=True, retest_bos=True),
}
# (config, ladders kept, tf filter or None)
VIEWS = {
    "WT_base": ("base", ("WT",), None),
    "CT": ("ct", ("CT",), None),
    "2H": ("h2", ("WT",), None),
    "2H_only_orders": ("h2", ("WT",), ("2H",)),
    "EB": ("eb", ("EB",), None),
    "RB": ("rb", ("RB",), None),
    "COMBINED": ("all", ("WT", "CT", "EB", "RB"), None),
    "COMBINED_new_only": ("all", ("CT", "EB", "RB"), None),
    "WT+CT": ("ct", ("WT", "CT"), None),
}


def run_all(cfgs=CFG):
    jobs = [(pr, p) for p in cfgs.values() for pr in PAIRS]
    with Pool(4) as pool:
        out = pool.map(RR.run_pair, jobs)
    res = {}
    i = 0
    for name, p in cfgs.items():
        res[name] = {pr: out[i + k][1] for k, pr in enumerate(PAIRS)}
        i += len(PAIRS)
    return res


def view_res(run, ladders, tfs):
    """a run_replay-style result restricted to the view's orders."""
    sig = run["sig"]
    if sig is None or len(sig) == 0:
        return dict(run, sig=sig)
    m = sig["ladder"].isin(ladders)
    if tfs:
        m &= sig["tf_e"].isin(tfs)
    sig = sig[m].reset_index(drop=True)
    tr = run["trades"]
    if tr is not None and len(tr):
        tr = tr[tr["order"].isin(set(sig["order"]))].reset_index(drop=True)
    return dict(run, sig=sig, trades=tr)


def split_of(rid):
    return "HOLD-OUT" if rid in SPLIT["holdout"] else "TRAIN"


def trade_records():
    out = []
    for rid, r in GT.items():
        if r["call_type"] == "trade" and r["data_available"] and r["pair"] != "XAUUSD" and r["direction"] in ("buy", "sell") \
                and os.path.exists(os.path.join(RR.PRICES, f"{r['pair']}_H1.csv.gz")):
            out.append(rid)
    return out


def bias_dir(run, t, ladders):
    s = RR.snap_at(run, t)
    if s is None:
        return None
    if "WT" in ladders and s[2] is not None:
        return s[2][0]
    for lad in ("CT", "EB", "RB"):
        if lad in ladders and lad in s[4]:
            return s[4][lad]
    return None


def score_view(vname, runs):
    cfg, ladders, tfs = VIEWS[vname]
    R = {pr: view_res(runs[cfg][pr], ladders, tfs) for pr in PAIRS}
    obp = {pr: RR.order_table(R[pr]) for pr in PAIRS}
    out = {"TRAIN": {}, "HOLD-OUT": {}}
    agg = {sp: dict(n=0, opp=0, clean=0, dir=0, t1=0, t2=0, t2b=0, nt_n=0, nt_pass=0, b_n=0, b_hit=0, b_none=0, ids_t2=[], ids_dir=[], ids_t1=[], ids_t2b=[]) for sp in out}
    for rid in trade_records():
        r, sp = GT[rid], split_of(rid)
        pr = r["pair"]
        res = dict(R[pr])
        sig = res["sig"]
        res["machines"] = {k: {"K": v} for k, v in res["mK"].items()}
        if sig is not None and len(sig):
            t1, t2, why, t2b = SS.score(rid, {"sig": sig, "machines": res["machines"]})
        else:
            t1 = t2 = t2b = False
        d = RR.DIRMAP[r["direction"]]
        a = RR.ts(r["date_window"]["start_utc"]) - RR.TOL_T
        b = RR.ts(r["date_window"]["end_utc"]) + RR.TOL_T
        dm = len(RR.candidates(obp[pr], r, a, b, d)) > 0
        om = len(RR.candidates(obp[pr], r, a, b, -d)) > 0           # control: an order of the OPPOSITE direction in the same window
        g = agg[sp]
        g["n"] += 1; g["dir"] += dm; g["opp"] += om; g["clean"] += (dm and not om); g["t1"] += t1; g["t2"] += t2; g["t2b"] += t2b
        for key, v in (("ids_dir", dm), ("ids_t1", t1), ("ids_t2", t2), ("ids_t2b", t2b)):
            if v:
                g[key].append(rid)
    for rid, r in GT.items():
        if not r["data_available"] or r["pair"] not in PAIRS:
            continue
        sp = split_of(rid)
        g = agg[sp]
        if r["call_type"] == "no_trade":
            nt = RR.score_no_trade(r, R[r["pair"]], obp[r["pair"]])
            if nt.get("scored"):
                g["nt_n"] += 1; g["nt_pass"] += bool(nt["pass_any"])
        elif r["call_type"] == "bias" and r["direction"] in ("buy", "sell"):
            bd = bias_dir(R[r["pair"]], RR.ts(r["date_window"]["end_utc"]), ladders)
            g["b_n"] += 1; g["b_hit"] += bd == RR.DIRMAP[r["direction"]]; g["b_none"] += bd is None
    recs = [r for r in GT.values()]
    fp = RR.build_fp(recs, None, obp, {"TRAIN": set(SPLIT["train"]), "HOLD-OUT": set(SPLIT["holdout"])})
    for sp in out:
        out[sp] = {**agg[sp], "fp_orders_pw": fp[sp]["fp_orders_per_pair_week"], "fp_filled_pw": fp[sp]["fp_filled_per_pair_week"],
                   "fp_n": fp[sp]["fp_orders"], "fp_pair_weeks": fp[sp]["pair_weeks"], "orders_in_windows": fp[sp]["orders"]}
    return out


def pair_weeks():
    tot = {}
    for pr in PAIRS:
        h1 = load_h1(os.path.join(RR.PRICES, f"{pr}_H1.csv.gz"))
        tot[pr] = (h1["time"].iloc[-1] - h1["time"].iloc[0]).days / 7
    return tot


def density(vname, runs, pw):
    """full-history signal density and H1 outcome by grade."""
    cfg, ladders, tfs = VIEWS[vname]
    sigs, trs = [], []
    for pr in PAIRS:
        v = view_res(runs[cfg][pr], ladders, tfs)
        if v["sig"] is not None and len(v["sig"]):
            sigs.append(v["sig"])
        if v["trades"] is not None and len(v["trades"]):
            trs.append(v["trades"])
    sig = pd.concat(sigs, ignore_index=True) if sigs else pd.DataFrame(columns=["grade", "status", "ladder"])
    tr = pd.concat(trs, ignore_index=True) if trs else pd.DataFrame(columns=["grade", "reason", "r", "ambiguous", "planned_rr"])
    W = sum(pw.values())
    rows = {}
    for key in ["ALL", "A+", "A", "B"]:
        s = sig if key == "ALL" else sig[sig["grade"] == key]
        t = tr if key == "ALL" else tr[tr["grade"] == key]
        n_tgt, n_stp = int((t["reason"] == "target").sum()), int((t["reason"] == "stop").sum())
        t = t.assign(ambiguous=t["ambiguous"].astype(bool)) if len(t) else t
        amb = int(t["ambiguous"].sum()) if len(t) else 0
        # optimistic bound: every same-bar ambiguity resolved as a target hit (+planned rr) instead of the stop-first loss
        r_pess = float(t["r"].sum()) if len(t) else 0.0
        r_opt = float(t["r"].sum() + (t.loc[t["ambiguous"], "planned_rr"] - t.loc[t["ambiguous"], "r"]).sum()) if len(t) else 0.0
        rows[key] = {"orders": len(s), "orders_pw": round(len(s) / W, 3), "filled": int((s["status"] == "FILLED").sum()),
                     "closed": len(t), "fills_pw": round(len(t) / W, 3), "target": n_tgt, "stop": n_stp, "ambiguous": amb,
                     "target_frac_of_closed": round(n_tgt / len(t), 3) if len(t) else None,
                     "target_frac_opt": round((n_tgt + int((t["ambiguous"].astype(bool) & (t["reason"] == "stop")).sum())) / len(t), 3) if len(t) else None,
                     "target_frac_of_orders": round(n_tgt / len(s), 3) if len(s) else None,
                     "mean_r_pess": round(r_pess / len(t), 3) if len(t) else None, "mean_r_opt": round(r_opt / len(t), 3) if len(t) else None,
                     "avg_planned_rr": round(float(t["planned_rr"].mean()), 2) if len(t) else None,
                     "breakeven_hit_rate": round(1 / (1 + float(t["planned_rr"].mean())), 3) if len(t) else None}
    status = sig["status"].value_counts().to_dict() if len(sig) else {}
    by_pair = {}
    return {"pair_weeks": round(W, 1), "grades": rows, "status": status}


ABL_CFG = {
    "ct_default": CFG["ct"],
    "ct_next": replace(CFG["ct"], ct_require_next_period=True),
    "ct_zonekl": replace(CFG["ct"], ct_require_zone_kl=True),
    "ct_next_zonekl": replace(CFG["ct"], ct_require_next_period=True, ct_require_zone_kl=True),
    "ct_age48": replace(CFG["ct"], ct_max_age_hours=48.0),
    "ct_nofresh": replace(CFG["ct"], ct_require_fresh=False),
    "eb_age6": replace(CFG["eb"], eb_max_age_4h=6),
    "eb_loose": replace(CFG["eb"], eb_require_fresh=False, eb_require_d_level=False),
}
ABL_VIEWS = {k: (k, ("CT",), None) for k in ABL_CFG if k.startswith("ct")}
ABL_VIEWS.update({k + "+WT": (k, ("WT", "CT"), None) for k in ABL_CFG if k.startswith("ct")})
ABL_VIEWS.update({k: (k, ("EB",), None) for k in ABL_CFG if k.startswith("eb")})


def ablate():
    runs = run_all(ABL_CFG)
    pw = pair_weeks()
    out = {}
    VIEWS.update(ABL_VIEWS)
    for v in ABL_VIEWS:
        sc = score_view(v, runs)["TRAIN"]                      # TRAIN only (HOLD-OUT is contaminated and is not used to choose anything)
        dn = density(v, runs, pw)["grades"]["ALL"]
        out[v] = {"train": {k: x for k, x in sc.items() if not k.startswith("ids")}, "ids_t2": sc["ids_t2"], "density": dn}
        print(v, json.dumps(out[v]["train"]), json.dumps({k: dn[k] for k in ("orders_pw", "fills_pw", "target_frac_of_closed", "mean_r_pess", "mean_r_opt", "breakeven_hit_rate")}), sc["ids_t2"], flush=True)
    json.dump(out, open(os.path.join(HERE, "out", "ct_ablation.json"), "w"), indent=1, default=str)


def main():
    if "--ablate" in sys.argv:
        return ablate()
    out_path = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(HERE, "out", "ct_eval.json")
    runs = run_all()
    pw = pair_weeks()
    res = {"pairs": len(PAIRS), "views": {}, "density": {}}
    for v in VIEWS:
        res["views"][v] = score_view(v, runs)
        res["density"][v] = density(v, runs, pw)
        print(v, json.dumps({sp: {k: x for k, x in d.items() if not k.startswith("ids")} for sp, d in res["views"][v].items()}), flush=True)
    json.dump(res, open(out_path, "w"), indent=1, default=str)
    return res


if __name__ == "__main__":
    main()
