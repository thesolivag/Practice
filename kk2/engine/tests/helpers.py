import numpy as np
import pandas as pd
from kk2.engine.bars import TFBars

BASE = np.datetime64("2024-01-01T00:00")


def mk_tf(tf, rows):
    """rows: (o,h,l,c,start_offset_days,end_offset_days)"""
    df = pd.DataFrame({
        "start": [BASE + np.timedelta64(int(r[4] * 24), "h") for r in rows],
        "end": [BASE + np.timedelta64(int(r[5] * 24), "h") for r in rows],
        "open": [r[0] for r in rows], "high": [r[1] for r in rows], "low": [r[2] for r in rows], "close": [r[3] for r in rows],
        "n": 1})
    return TFBars(tf, df)


def bar(o, h, l, c, end=None):
    return (o, h, l, c, end)
