"""Helper: print resampled OHLC bars of a pair for a time range (diagnosis aid).  python3 -m kk2.replay.bars_view PAIR TF START END"""
import os, sys
import pandas as pd
from kk2.engine.bars import load_h1, build_mtf
PRICES = os.environ.get("KK2_PRICES", "/tmp/claude-0/s/439278906345/scratchpad/prices")
def show(pair, tf, a, b):
    h1 = load_h1(os.path.join(PRICES, f"{pair}_H1.csv.gz"))
    df = build_mtf(h1.reset_index(drop=True), ["1H", tf])[tf].df
    df = df[(df["end"] >= pd.Timestamp(a, tz="UTC")) & (df["start"] <= pd.Timestamp(b, tz="UTC"))]
    print(df[["start", "open", "high", "low", "close"]].to_string(index=False))
if __name__ == "__main__":
    show(*sys.argv[1:5])
