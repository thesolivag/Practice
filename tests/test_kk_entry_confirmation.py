from types import SimpleNamespace

import numpy as np
import pandas as pd

from slk import entry


def test_cadjpy_breakout_route_preserves_parent_and_uses_only_later_retest():
    index = pd.date_range("2026-11-19 10:00", periods=7, freq="h", tz="UTC")
    candles = pd.DataFrame([
        (111.753, 111.847, 111.751, 111.832),
        (111.831, 111.833, 111.711, 111.780),
        (111.779, 111.893, 111.758, 111.883),
        (111.879, 111.978, 111.772, 111.841),
        (111.841, 111.926, 111.761, 111.803),
        (111.803, 111.848, 111.488, 111.675),
        (111.668, 111.824, 111.637, 111.649),
    ], index=index, columns=["open", "high", "low", "close"])
    origin = np.datetime64("2026-11-19T12:00")
    expiry = np.datetime64("2026-11-19T20:00")
    parent = dict(tf="D", model="qmr", entry=111.786, stop=112.019, tp1=111.05, tp2=110.605,
                  active=origin, expires=expiry)
    cfg = dict(max_stop_pips=50, min_rr_tp2=1)
    route = dict(timeframe="H1", models=("breakout",))
    px = SimpleNamespace(pair="CADJPY", P=.01, cfg=cfg, _confirmation_bars={})

    px.h1df = candles.iloc[:5]
    px.h1 = entry._arrays(entry.resample(px.h1df, "H1"))
    assert entry._confirm_entry(px, parent, True, route, expiry) is None

    px.h1df = candles
    px.h1 = entry._arrays(entry.resample(candles, "H1"))
    px._confirmation_bars = {}
    order = entry._confirm_entry(px, parent, True, route, expiry)
    assert order["parent_entry"] == 111.786
    assert order["entry"] == 111.780
    assert order["active"] == np.datetime64("2026-11-19T16:00")
    assert order["stop"] == 112.019
    _, fill = entry._walk(px, [order], True, expiry)
    assert fill == 6

    assert entry._confirm_entry(px, {**parent, "stop": 111.95}, True, route, expiry) is None
    assert entry._confirm_entry(px, {**parent, "expires": order["active"]}, True, route, expiry) is None
