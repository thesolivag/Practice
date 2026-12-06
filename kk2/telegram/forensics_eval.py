"""FORENSICS stage 3: the concept fixes named by the first-divergence study, tested with the ENGINE_M15 protocol (m15_eval.py).

python3 -m kk2.telegram.forensics_eval [names]   -> kk2/telegram/forensics_eval.json + forensics_eval_tables.md

PRE-REGISTERED (written before any fix config was run; not changed afterwards)
Reference = `primary` (TAUGHT: 4H+2H entries, story target, M15 execution) = the ENGINE_M15 primary model.
Fixes (all default-off params; names = the pipeline stage they act on):
  F1 lifecycle   t8_done=False: a CONFIRMED storyline is not closed when its final target is tagged; it lives until invalidated (B close beyond K)
                 or superseded (forensics: median story life 20 h, 65% end at the final target; he trades the retest days later)
  F2 alignment   gate_mode="HTF": W agrees and M does not oppose; D / 4H are left to the storyline itself (forensics: W+D+4H gate blocks his
                 own confirmed story at 12 of 47 setups)
  F2g alignment  gate_mode="grade", min_align_score=2 (>= 2 of M/W/D/4H agree), the alternative reading
  F3 entry       entry_model="bo_retest": limit at the broken entry-TF swing close, stop 10 pips FX / $6.5 XAU beyond it (post 5777)
  F4 origin      allow_h4_origin=True: 4H key levels can originate a storyline (H1 breakout), as in his 4H-level setups
Configs: each fix alone on the reference, plus the cumulative stack in the order of winners recovered in the forensic sample (decided from
  the 47-trade study only, before these runs): F1, F1+F3, F1+F3+F2, F1+F3+F2+F4 (F2g swaps in for F2 in a parallel stack).
Measures (identical to m15_eval.py): (1) coverage of his FX trades vs the same test with his direction flipped, TRAIN / TEST split at
  2025-12-02 09:20 UTC; (2) full-history profitability on 27 pairs after costs (mid spread + slippage), month-cluster CI, trade-through fills,
  random-time control; (3) the forensic 47 (17 pre-trade + 30 live): HAD_IT per trade, winners recovered.
Selection (TRAIN only): a config is TRAIN-supported if its TRAIN chance-adjusted FX coverage > primary's AND its TRAIN net mean R > primary's.
  It is recommended only if both hold again on TEST (run once).  An edge is claimed only if the recommended config's TEST net CI is above 0.
  Among several TRAIN-supported configs the one with the highest TRAIN net mean R is the candidate (ties: higher TRAIN coverage).
"""
import json, os, sys
from collections import OrderedDict
from dataclasses import replace

import pandas as pd

from kk2.engine.params import TAUGHT
from kk2.telegram import m15_eval as ME
from kk2.telegram import forensics as F
from kk2.telegram.build import HERE, pip

F1 = dict(t8_done=False)
F2 = dict(gate_mode="HTF")
F2G = dict(gate_mode="grade", min_align_score=2)
F3 = dict(entry_model="bo_retest")
F4 = dict(allow_h4_origin=True)
CONFIGS = OrderedDict([
    ("primary", TAUGHT),
    ("F1", replace(TAUGHT, **F1)),
    ("F2", replace(TAUGHT, **F2)),
    ("F2g", replace(TAUGHT, **F2G)),
    ("F3", replace(TAUGHT, **F3)),
    ("F4", replace(TAUGHT, **F4)),
    ("F1+F3", replace(TAUGHT, **F1, **F3)),
    ("F1+F3+F2", replace(TAUGHT, **F1, **F3, **F2)),
    ("F1+F3+F2g", replace(TAUGHT, **F1, **F3, **F2G)),
    ("F1+F3+F2+F4", replace(TAUGHT, **F1, **F3, **F2, **F4)),
])


def forensic47(run, trades):
    """HAD_IT (compare.py rule) for the 47 studied trades."""
    T = {t["trade_id"]: t for t in trades}
    out = {}
    for i in F.PRE17 + F.LIVE30:
        t = T.get(i)
        if t is None or t["pair"] not in run:
            continue
        s = run[t["pair"]]["sig"]
        A = pd.Timestamp(t["first_post_time"])
        p = pip(t["pair"])
        sd = abs(t["entry"] - t["stop"]) if t["stop"] is not None else 10 * p
        tol = max(sd, 5 * p)
        d = 1 if t["direction"] == "buy" else -1
        w = s[(s.time >= A - ME.W_ORDER) & (s.time <= A)] if len(s) else s
        near = w[(w.entry - t["entry"]).abs() <= tol] if len(w) else w
        out[i] = dict(had=bool(len(near) and (near.dir == d).any()), flipped=bool(len(near) and (near.dir == -d).any()))
    return out


def select(R):
    base = R["primary"]
    out = {}
    for nm, v in R.items():
        if nm == "primary":
            continue
        tr = v["cov"]["FX"]["TRAIN"]["adj"] > base["cov"]["FX"]["TRAIN"]["adj"] and v["prof"]["TRAIN"]["net"] > base["prof"]["TRAIN"]["net"]
        te = v["cov"]["FX"]["TEST"]["adj"] > base["cov"]["FX"]["TEST"]["adj"] and v["prof"]["TEST"]["net"] > base["prof"]["TEST"]["net"]
        out[nm] = dict(train_supported=bool(tr), test_holds=bool(te))
    sup = [nm for nm, x in out.items() if x["train_supported"]]
    cand = max(sup, key=lambda nm: (R[nm]["prof"]["TRAIN"]["net"], R[nm]["cov"]["FX"]["TRAIN"]["adj"])) if sup else None
    return {"per_config": out, "train_candidate": cand,
            "recommended": bool(cand and out[cand]["test_holds"]),
            "edge": bool(cand and out[cand]["test_holds"] and R[cand]["prof"]["TEST"]["net_ci"][0] > 0)}


def main():
    fx, cut = ME.AE.his_trades()
    assert cut == ME.CUT, cut
    trades = ME.his_all()
    px = ME.PxM15()
    t0 = min(pd.Timestamp(t["first_post_time"]) for t in trades) - ME.W_ORDER
    t1 = max(pd.Timestamp(t["first_post_time"]) for t in trades)
    names = sys.argv[1].split(",") if len(sys.argv) > 1 else list(CONFIGS)
    path = os.path.join(HERE, "forensics_eval.json")
    old = json.load(open(path)) if os.path.exists(path) else {}
    R = OrderedDict()
    for nm in names:
        print("running", nm, flush=True)
        run, run_thr = ME.run_config(CONFIGS[nm])
        c = ME.coverage(run, trades)
        d, dt = ME.tdf(run), ME.tdf(run_thr)
        rej = {}
        for pr in ME.PAIRS:
            for k, v in run[pr]["rejects"].items():
                rej[k] = rej.get(k, 0) + v
        R[nm] = {"cov": ME.cov_block(c), "prof": ME.prof_summary(d, px, CONFIGS[nm]), "thr": ME.thr_summary(dt),
                 "orders": ME.order_stats(run, t0, t1), "pretrade": ME.pretrade(run, trades), "rejects": rej, "f47": forensic47(run, trades)}
        print(" ", {k: R[nm]["cov"]["FX"][k]["adj"] for k in ("TRAIN", "TEST")}, {k: round(R[nm]["prof"][k].get("net", float("nan")), 3) for k in ("TRAIN", "TEST", "ALL")}, flush=True)
    allr = OrderedDict((k, v) for k, v in (old.get("configs") or {}).items())
    allr.update(R)
    sel = select(allr) if "primary" in allr else {}
    js = {"doc": __doc__, "cut": str(ME.CUT), "selection": sel, "configs": allr}
    json.dump(js, open(path, "w"), indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    print(json.dumps(sel, indent=1))


if __name__ == "__main__":
    main()
