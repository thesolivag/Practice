"""Global order-frequency check (aggregate only, no per-record data): engine orders / fills per pair-week over the full price
history of the TRAIN pairs for a param set.  python3 -m kk2.replay.fp_global '{"param": value}'"""
import json, sys
from dataclasses import replace
from multiprocessing import Pool
import pandas as pd
from kk2.engine.params import PRE_ALIGN as DEFAULT   # pre-ENGINE_ALIGNMENT default (target_mode="nearest"), so the reports written with it reproduce
from kk2.replay.run_replay import run_pair, PRICES
from kk2.replay.diagnose import GT, TRAIN

def main(params):
    p = replace(DEFAULT, **params)
    pairs = sorted({GT[i]["pair"] for i in TRAIN if GT[i]["pair"] != "XAUUSD"})
    with Pool(4) as pool:
        runs = dict(pool.map(run_pair, [(x, p) for x in pairs]))
    import os
    from kk2.engine.bars import load_h1
    tot_w, n_o, n_f, by_tf = 0.0, 0, 0, {}
    for pr in pairs:
        h1 = load_h1(os.path.join(PRICES, f"{pr}_H1.csv.gz"))
        weeks = (h1["time"].iloc[-1] - h1["time"].iloc[0]).days / 7
        sig, tr = runs[pr]["sig"], runs[pr]["trades"]
        tot_w += weeks; n_o += len(sig); n_f += len(tr)
        for tf, c in (sig["tf_e"].value_counts().items() if len(sig) else []):
            by_tf[tf] = by_tf.get(tf, 0) + int(c)
    print(json.dumps({"pairs": len(pairs), "pair_weeks": round(tot_w, 1), "orders": n_o, "fills": n_f, "orders_per_pair_week": round(n_o / tot_w, 3),
                      "fills_per_pair_week": round(n_f / tot_w, 3), "by_tf": by_tf}))

if __name__ == "__main__":
    main(json.loads(sys.argv[1]) if len(sys.argv) > 1 else {})
