"""Setup-level (tier 2) vs strict (tier 1) scoring of trade records; definition frozen in SETUP_MATCH.md.
Needs diagnose_trace pickles (KK2_DIAG).  python3 -m kk2.replay.setup_score [--list]"""
import json, os, pickle, sys
import pandas as pd
from kk2.replay.diagnose_trace import DIAG, T
HERE = os.path.dirname(os.path.abspath(__file__))
GT = {r["id"]: r for r in json.load(open(os.path.join(HERE, "ground_truth.json")))}
SP = json.load(open(os.path.join(HERE, "split.json")))
SL, KT = 5e-4, 1.5e-3


def score(rid, res):
    r = GT[rid]; d = {"buy": 1, "sell": -1}.get(r["direction"], 0)
    a, b = T(r["date_window"]["start_utc"]) - pd.Timedelta(days=1), T(r["date_window"]["end_utc"]) + pd.Timedelta(days=1)
    sig = res["sig"]
    s = sig[(sig.time >= a) & (sig.time <= b) & (sig.dir == d)] if len(sig) else sig
    e, st, tg = r["entry"], r["stop"], r["target"]
    t1 = t2 = t2b = False; why = "no order same dir in window"
    for _, o in s.iterrows():
        if e is None or st is None or tg is None:
            t2 = t2b = True; why = "dir+time only (no prices)"; break
        px = e * SL
        in_rng = (st + px >= o.entry >= tg - px) if d < 0 else (st - px <= o.entry <= tg + px)
        cov = (o.stop <= st + px) if d < 0 else (o.stop >= st - px)
        K = res["machines"][o.story]["K"]
        lo, hi = min(e, st) - e * KT, max(e, st) + e * KT
        kok = lo <= K <= hi
        if in_rng and cov: t2b = True
        if in_rng and cov and kok:
            t2 = True; why = f"order {o.entry:.5g}/{o.stop:.5g} K={K:.5g} {o.status}"; break
        why = f"order {o.entry:.5g}/{o.stop:.5g} K={K:.5g}: range={in_rng} stopcov={cov} Kzone={kok}"
    if e is not None and len(s):
        t1 = any(abs(o.entry - e) / e <= 1e-3 for _, o in s.iterrows())
    return t1, t2, why, t2b


if __name__ == "__main__":
    agg = {"TRAIN": [0, 0, 0, 0], "HOLD-OUT": [0, 0, 0, 0]}
    cache = {}
    for rid, r in GT.items():
        if r["call_type"] != "trade" or not r["data_available"] or r["pair"] == "XAUUSD" or r["direction"] not in ("buy", "sell"):
            continue
        p = r["pair"]
        cache.setdefault(p, pickle.load(open(os.path.join(DIAG, p + ".pkl"), "rb")))
        t1, t2, why, t2b = score(rid, cache[p]); sp = "HOLD-OUT" if rid in SP["holdout"] else "TRAIN"
        agg[sp][0] += 1; agg[sp][1] += t1; agg[sp][2] += t2; agg[sp][3] += t2b
        if "--list" in sys.argv: print(sp[0], rid, int(t1), int(t2), int(t2b), why)
    for k, v in agg.items(): print(k, "n=%d tier1(strict-entry)=%d tier2(setup, with K-zone)=%d tier2b(post-hoc, no K-zone test)=%d" % tuple(v))
