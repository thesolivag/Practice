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


def test_forensics_fixes_are_default_off():
    assert DEFAULT.entry_model == "cm" and DEFAULT.t8_done is True and DEFAULT.allow_h4_origin is False and DEFAULT.gate_mode == "WD4"
    assert TAUGHT.entry_model == "cm" and TAUGHT.t8_done is True


@have
def test_bo_retest_orders_sit_on_the_broken_swing_with_fixed_stop():
    m = _slice()
    e = Engine("EURUSD", m, replace(TAUGHT, entry_model="bo_retest"), trace=True)
    r = e.run()
    s = r.signals
    assert len(s) and set(s.model) == {"BO"}
    assert ((s.entry - s.stop).abs().round(6) == 0.0010).all()               # 10 pips FX
    lv = {round(x["brk_level"], 6) for x in e.entry.trace if x["ev"] == "order"}
    assert set(s.entry.round(6)) <= lv                                       # entry = the broken swing close (line chart)
    for x in e.entry.trace:
        if x["ev"] == "order":
            assert (x["entry"] < x["target"]) == (x["dir"] > 0)


@have
def test_t8_off_keeps_confirmed_storylines_alive_longer():
    m = _slice()
    a = Engine("EURUSD", m, TAUGHT, trace=True); a.run()
    b = Engine("EURUSD", m, replace(TAUGHT, t8_done=False), trace=True); b.run()
    assert any(x["ev"] == "done_final_target" for x in a.story.trace)
    assert not any(x["ev"] == "done_final_target" for x in b.story.trace)
