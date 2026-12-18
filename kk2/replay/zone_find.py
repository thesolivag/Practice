"""Diagnosis aid: for a TRAIN trade record with stated entry/stop, list 4H/1H candles before the fill whose body edge is within
TOL pips of Kevin's entry, with the signed distance of Kevin's stop from that candle's wick extreme ("buffer")."""
import os, sys
import pandas as pd
from kk2.engine.bars import load_h1, build_mtf
from kk2.engine.entry import pip_size
from kk2.replay.diagnose import GT, TRAIN
PRICES = os.environ.get("KK2_PRICES", "/tmp/claude-0/s/439278906345/scratchpad/prices")

def find(rid, tol=3.0, back_days=4):
    r = GT[rid]; assert rid in TRAIN
    pip = pip_size(r["pair"]); long = r["direction"] == "buy"
    h1 = load_h1(os.path.join(PRICES, f"{r['pair']}_H1.csv.gz"))
    m = build_mtf(h1.reset_index(drop=True), ["1H", "4H"])
    t0 = pd.Timestamp((r["verification"] or {}).get("entry_first_touch") or r["date_window"]["start_utc"], tz="UTC") if False else pd.Timestamp((r["verification"] or {}).get("entry_first_touch") or r["date_window"]["start_utc"])
    t0 = t0.tz_convert("UTC") if t0.tzinfo else t0.tz_localize("UTC")
    E, S = r["entry"], r["stop"]
    print(rid, r["pair"], r["direction"], "E", E, "S", S, "fill", t0)
    for tf in ("4H", "1H"):
        df = m[tf].df
        df = df[(df["end"] <= t0) & (df["end"] >= t0 - pd.Timedelta(days=back_days))]
        for _, b in df.iterrows():
            edge = max(b.open, b.close) if long else min(b.open, b.close)
            if abs(edge - E) / pip <= tol:
                ext = b.low if long else b.high
                buf = ((ext - S) if long else (S - ext)) / pip if S else None
                print("  ", tf, b.start, "O%.5f H%.5f L%.5f C%.5f" % (b.open, b.high, b.low, b.close), "edge-E %.1fp" % ((edge - E) / pip),
                      "stop buffer beyond wick %s" % ("%.1fp" % buf if buf is not None else "n/a"))
if __name__ == "__main__":
    for i in sys.argv[1:]:
        find(i)
