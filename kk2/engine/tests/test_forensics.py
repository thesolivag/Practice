"""FORENSICS (kk2/telegram/FORENSICS.md): debug tracing must not change behaviour; the opt-in concept fixes are default-off."""
import os
from dataclasses import replace

import pandas as pd
import pytest

from kk2.engine.bars import load_bars
from kk2.engine.engine import Engine
from kk2.engine.params import DEFAULT, TAUGHT

BARS = "/tmp/claude-0/s/439278906345/scratchpad/bars"
M15F = f"{BARS}/EURUSD_M15.csv.gz"
have = pytest.mark.skipif(not os.path.exists(M15F), reason="price data not present")


def _slice():
    m = load_bars(M15F)
    return m[(m.time >= pd.Timestamp("2024-01-01", tz="UTC")) & (m.time < pd.Timestamp("2024-07-01", tz="UTC"))].reset_index(drop=True)


@have
@pytest.mark.parametrize("params", [DEFAULT, TAUGHT])
def test_trace_does_not_change_signals_or_trades(params):
    m = _slice()
    a = Engine("EURUSD", m, params).run()
    e = Engine("EURUSD", m, params, trace=True)
    b = e.run()
    pd.testing.assert_frame_equal(a.signals, b.signals)
    pd.testing.assert_frame_equal(a.trades, b.trades)
    assert a.rejects == b.rejects
    assert e.story.trace and any(x["ev"] == "confirmed" for x in e.story.trace)
    assert e.entry.trace is not None
