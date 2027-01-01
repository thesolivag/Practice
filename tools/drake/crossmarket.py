#!/usr/bin/env python3
"""Run the FROZEN gold rule (his 50%-leg entry, 1 trade/day, optional 07:00 H1 MSS filter, 1:1 and 1:2)
on other markets. Only units change: leg-size limits are scaled by each market's median daily ATR
relative to gold's; costs are each market's typical IC Markets round trip. Same chart clock (UTC+1).
Usage: python tools/crossmarket.py [SYMBOL ...]   (files in data/candles/<SYM>_M1.csv.gz)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import research as R
import replicate as RP

COSTS = {"XAUUSD": 0.25, "XAGUSD": 0.03, "EURUSD": 0.00008, "GBPUSD": 0.00012, "USDJPY": 0.012,
         "US500": 0.6, "USTEC": 2.0}
PERIODS = {"Jan-May 2025": ("2025-01-01", "2025-06-01"), "Jun 2025-Jun 2026": ("2025-06-01", "2026-07-01"),
           "Jul-Dec 2026": ("2026-07-01", "2026-12-05")}

def load(sym):
    R.INSTR[sym] = dict(file=f"data/candles/{sym}_M1.csv.gz", cost=COSTS[sym])
    return R.Data(sym)

def med_atr(D):
    a = D.D.atr.dropna()
    return float(a[(a.index >= R.dnum("2025-01-01"))].median())

def run(sym, D, scale):
    p0 = dict(RP.REPLICA, max_att=1, minleg=RP.REPLICA["minleg"] * scale, maxleg=RP.REPLICA["maxleg"] * scale)
    rows = []
    for d in R.days_between(D, "2025-01-01", "2026-12-05"):
        ds = RP.tstr(d * 1440)[:10]
        for bias in ("none", "mss07"):
            for rr in (1.0, 2.0):
                tr = RP.day_trades(D, d, dict(p0, bias=bias, tp_r=rr))
                if tr:
                    rows.append(dict(sym=sym, day=ds, bias=bias, rr=rr, side=tr[0]["side"], r=tr[0]["r"]))
    return pd.DataFrame(rows)

def main(syms):
    gold = load("XAUUSD"); g_atr = med_atr(gold)
    allT, summ = [], []
    for sym in syms:
        D = gold if sym == "XAUUSD" else load(sym)
        scale = med_atr(D) / g_atr
        T = run(sym, D, scale); allT.append(T)
        for (bias, rr), g in T.groupby(["bias", "rr"]):
            row = dict(market=sym, filter="07:00" if bias == "mss07" else "none", target=f"1:{rr:g}")
            for lab, (a, b) in PERIODS.items():
                s = g[(g.day >= a) & (g.day < b)].r
                row[f"{lab} n"] = len(s)
                row[f"{lab} avgR"] = round(s.mean(), 3) if len(s) else np.nan
            s = g.r
            row.update(n=len(s), win=round(100 * (s > 0).mean(), 1), avgR=round(s.mean(), 3), netR=round(s.sum(), 1),
                       t=round(s.mean() / (s.std(ddof=1) / np.sqrt(len(s))), 2) if len(s) > 2 else np.nan)
            summ.append(row)
        print(f"{sym}: leg scale vs gold = {scale:.5f}, trades={len(T)}", flush=True)
    S = pd.DataFrame(summ)
    os.makedirs("findings", exist_ok=True)
    pd.concat(allT).to_csv("findings/crossmarket_trades.csv.gz", index=False)
    S.to_csv("findings/crossmarket_summary.csv", index=False)
    print(S.to_string(index=False))
    # pooled across non-gold markets: does the 07:00 filter beat no filter?
    P = pd.concat(allT); P = P[P.sym != "XAUUSD"]
    for rr in (1.0, 2.0):
        for bias in ("none", "mss07"):
            s = P[(P.bias == bias) & (P.rr == rr)].r
            print(f"POOLED non-gold 1:{rr:g} filter={'07:00' if bias=='mss07' else 'none'}: n={len(s)} "
                  f"win={100*(s>0).mean():.1f}% avgR={s.mean():+.3f} t={s.mean()/(s.std(ddof=1)/np.sqrt(len(s))):.2f}")

if __name__ == "__main__":
    main(sys.argv[1:] or ["XAUUSD", "XAGUSD", "EURUSD", "GBPUSD", "USDJPY", "US500", "USTEC"])
