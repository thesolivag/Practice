"""ENGINE_M15: M15 base data, intra-hour execution, XAUUSD class, 4H/2H presets, ltf_refine (kk2/telegram/ENGINE_M15.md)."""
import os
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from kk2.engine.bars import drop_off_session, load_bars, load_h1, m15_to_h1, resample, resample_ltf, build_mtf, build_mtf_m15, base_minutes
from kk2.engine.engine import Engine
from kk2.engine.entry import Order, pip_size, stop_cap_pips, stop_rules
from kk2.engine.params import DEFAULT, PRE_ALIGN, TAUGHT, TAUGHT_1H, TAUGHT_LTF
from kk2.engine.story import CONFIRMED

FLAT = (1.1005, 1.1008, 1.1002, 1.1005)
BARS = "/tmp/claude-0/s/439278906345/scratchpad/bars"
PRICES = "/tmp/claude-0/s/439278906345/scratchpad/prices"
M15F, H1F = f"{BARS}/EURUSD_M15.csv.gz", f"{PRICES}/EURUSD_H1.csv.gz"
have = pytest.mark.skipif(not (os.path.exists(M15F) and os.path.exists(H1F)), reason="price data not present")


def _m15(rows, start="2024-01-02 00:00"):
    t = pd.date_range(start, periods=len(rows), freq="15min", tz="UTC")
    a = np.array(rows, float)
    return pd.DataFrame({"time": t, "open": a[:, 0], "high": a[:, 1], "low": a[:, 2], "close": a[:, 3]})


# ------------------------------------------------------------------ bars
def test_off_session_m15_bars_dropped():
    m = _m15([FLAT] * 3, start="2023-11-05 21:00")                  # Sunday 16:00 NY (after the DST change): before the week opens
    m = pd.concat([m, _m15([FLAT] * 2, start="2023-11-05 22:00")], ignore_index=True)
    assert list(drop_off_session(m).time.dt.hour) == [22, 22]


def test_m15_to_h1_and_30m_buckets():
    rows = [(1.0, 1.2, 0.9, 1.1), (1.1, 1.3, 1.0, 1.2), (1.2, 1.25, 0.8, 1.0), (1.0, 1.1, 0.95, 1.05), (1.05, 1.06, 1.04, 1.06)]
    m = _m15(rows)
    h = m15_to_h1(m)
    assert len(h) == 2 and list(h.iloc[0][["open", "high", "low", "close"]]) == [1.0, 1.3, 0.8, 1.05]
    assert h.time.iloc[0] == pd.Timestamp("2024-01-02 00:00", tz="UTC")
    r30 = resample_ltf(m, "30m")                                     # 00:00, 00:30; the 01:00 bucket is incomplete (ends 01:30 > 01:15) -> dropped
    assert len(r30) == 2 and r30.high.iloc[0] == 1.3 and r30.low.iloc[1] == 0.8 and r30.end.iloc[1] == pd.Timestamp("2024-01-02 01:00", tz="UTC")
    assert base_minutes(m) == 15 and base_minutes(h) == 60


@have
def test_m15_aggregates_exactly_to_the_h1_file_and_every_htf_is_identical():
    m, h = drop_off_session(load_bars(M15F)), load_h1(H1F)
    h1 = m15_to_h1(m)
    h1 = h1[(h1.time >= h.time.iloc[0]) & (h1.time <= h.time.iloc[-1])]
    j = h.merge(h1, on="time", suffixes=("", "_m"))
    assert len(j) == len(h) == len(h1)                            # same hours (after dropping the pre-open Sunday M15 bars) and same prices
    for c in ("open", "high", "low", "close"):
        assert np.allclose(j[c], j[c + "_m"], atol=0, rtol=0)
    mm = m[(m.time >= h.time.iloc[0]) & (m.time < h.time.iloc[3000] + pd.Timedelta(hours=1))]
    a = build_mtf(h.iloc[:3001], ("1H", "2H", "4H", "D", "W", "M"))
    b = build_mtf_m15(mm, ("1H", "2H", "4H", "D", "W", "M"))
    for tf in a:
        pd.testing.assert_frame_equal(a[tf].df, b[tf].df, check_dtype=False)


# ------------------------------------------------------------------ regression: H1-only logic on M15 data == the H1-file engine
@have
@pytest.mark.parametrize("params", [DEFAULT, PRE_ALIGN, TAUGHT], ids=["default", "pre_align", "taught"])
def test_exec_1h_on_m15_data_reproduces_the_h1_file_engine(params):
    h = load_h1(H1F).iloc[:11000]
    m = load_bars(M15F)
    m = m[(m.time >= h.time.iloc[0]) & (m.time < h.time.iloc[-1] + pd.Timedelta(hours=1))]
    r1 = Engine("EURUSD", h, params).run()
    r2 = Engine("EURUSD", m, replace(params, exec_tf="1H")).run()
    assert len(r1.signals) > 10 and len(r1.trades) > 3
    pd.testing.assert_frame_equal(r1.signals, r2.signals)
    pd.testing.assert_frame_equal(r1.trades, r2.trades)


@have
def test_m15_execution_keeps_the_orders_and_only_changes_management():
    h = load_h1(H1F).iloc[:11000]
    m = load_bars(M15F)
    m = m[(m.time >= h.time.iloc[0]) & (m.time < h.time.iloc[-1] + pd.Timedelta(hours=1))]
    r1 = Engine("EURUSD", h, DEFAULT).run()
    r2 = Engine("EURUSD", m, DEFAULT).run()
    cols = ["time", "order", "story", "tf_e", "dir", "entry", "stop", "target", "rr"]
    # orders are created on 4H/1H closes from identical bars; only the order book's later evolution (fills -> daily limits / siblings) may differ
    a, b = r1.signals[cols], r2.signals[cols]
    k = min(len(a), len(b))
    first_diff = next((i for i in range(k) if not a.iloc[i].equals(b.iloc[i])), k)
    assert first_diff >= min(10, k)


# ------------------------------------------------------------------ no lookahead with M15 execution and ltf_refine
@have
@pytest.mark.parametrize("params", [TAUGHT, TAUGHT_LTF, replace(TAUGHT_1H, partial_r=2.0, be_r=2.0)], ids=["taught", "ltf", "h1_pbe"])
def test_no_lookahead_m15(params):
    m = load_bars(M15F).iloc[:40000]
    cut_n = 31000
    full = Engine("EURUSD", m, params).run()
    cut = Engine("EURUSD", m.iloc[:cut_n], params).run()
    cut_time = m["time"].iloc[cut_n - 1] + pd.Timedelta(minutes=15)
    a = full.signals[full.signals["time"] <= cut_time].drop(columns=["status"]).reset_index(drop=True)
    b = cut.signals.drop(columns=["status"]).reset_index(drop=True)
    assert len(b) > 0
    cols = sorted(set(a.columns) | set(b.columns))
    pd.testing.assert_frame_equal(a.reindex(columns=cols), b.reindex(columns=cols), check_dtype=False)
    ta = full.trades[full.trades["exit_time"] < cut_time].reset_index(drop=True)
    tb = cut.trades[cut.trades["exit_time"] < cut_time].reset_index(drop=True)
    cols = sorted(set(ta.columns) | set(tb.columns))
    pd.testing.assert_frame_equal(ta.reindex(columns=cols), tb.reindex(columns=cols), check_dtype=False)


# ------------------------------------------------------------------ intra-hour execution
FLAT = (1.1005, 1.1008, 1.1002, 1.1005)


def _run_m15(rows, params=DEFAULT, entry=1.1000, stop=1.0990, target=1.1050):
    e = Engine("EURUSD", _m15(rows), params)
    assert e.xtf == "15m"
    e.ladder_machines["S1"] = SimpleNamespace(id="S1", state=CONFIRMED)
    e.pend.append(Order("O1", "S1", "EURUSD", "4H", 1, "CM", entry, stop, target, 5.0, None, (0, 0), {}, "A", 5))
    for n in range(e.xb.n):
        e._manage(n)
    return e.trades


def test_same_m15_bar_stop_and_target_is_stop_first_and_flagged():
    t = _run_m15([FLAT, (1.1004, 1.1006, 1.0999, 1.1003), (1.1003, 1.1060, 1.0985, 1.1000)])
    assert len(t) == 1 and t[0]["reason"] == "stop" and abs(t[0]["r"] + 1) < 1e-9 and t[0]["ambiguous"]


def test_m15_orders_stop_before_target_inside_one_hour():
    # one H1 bar would contain both the stop (bar 2) and the target (bar 3); M15 orders them: stop first, not ambiguous
    t = _run_m15([FLAT, (1.1004, 1.1006, 1.0999, 1.1003), (1.1003, 1.1004, 1.0985, 1.0990), (1.0990, 1.1060, 1.0989, 1.1055)])
    assert t[0]["reason"] == "stop" and not t[0]["ambiguous"]
    t = _run_m15([FLAT, (1.1004, 1.1006, 1.0999, 1.1003), (1.1003, 1.1060, 1.1001, 1.1055), (1.1055, 1.1056, 1.0985, 1.0990)])
    assert t[0]["reason"] == "target" and abs(t[0]["r"] - 5.0) < 1e-9 and not t[0]["ambiguous"]


def test_partial_be_on_m15_bars():
    p = replace(DEFAULT, partial_r=1.0, be_r=1.0)
    t = _run_m15([FLAT, (1.1004, 1.1006, 1.0999, 1.1003), (1.1003, 1.1012, 1.1002, 1.1010), (1.1010, 1.1011, 1.0998, 1.1000)], p)
    assert abs(t[0]["r"] - 0.5) < 1e-9 and t[0]["reason"] == "breakeven"


# ------------------------------------------------------------------ XAUUSD class
def test_xau_pip_buffer_floor_and_caps():
    assert pip_size("XAUUSD") == 0.1 and pip_size("EURUSD") == 1e-4 and pip_size("USDJPY") == 0.01
    assert stop_rules("XAUUSD", DEFAULT) == (10.0, 30.0) and stop_rules("EURUSD", DEFAULT) == (1.0, 5.0)
    assert stop_cap_pips("XAUUSD", DEFAULT, "4H") == 320 and stop_cap_pips("XAUUSD", DEFAULT, "2H") == 320
    assert stop_cap_pips("XAUUSD", DEFAULT, "1H") == 100 and stop_cap_pips("XAUUSD", DEFAULT, "15m") == 100
    assert stop_cap_pips("EURUSD", DEFAULT, "4H") == 20 and stop_cap_pips("GBPJPY", DEFAULT, "1H") == 30


# ------------------------------------------------------------------ presets and ltf_refine on real data
def test_presets_entry_tfs():
    for b in ("M", "W", "D"):
        assert TAUGHT.entry_tfs_for(b) == ("4H", "2H")
    assert TAUGHT_1H.entry_tfs_for("D") == ("4H", "2H", "1H") and TAUGHT_LTF.ltf_refine and not TAUGHT.ltf_refine
    assert not DEFAULT.ltf_refine and DEFAULT.exec_tf == "auto"


def test_ltf_refine_needs_m15():
    h = pd.DataFrame({"time": pd.date_range("2024-01-02", periods=30, freq="1h", tz="UTC"), "open": 1.1, "high": 1.1, "low": 1.1, "close": 1.1})
    with pytest.raises(ValueError):
        Engine("EURUSD", h, TAUGHT_LTF)


@have
def test_taught_and_ltf_orders_on_real_m15():
    m = load_bars(M15F).iloc[:60000]
    r = Engine("EURUSD", m, TAUGHT).run()
    assert len(r.signals) and set(r.signals.tf_e) <= {"4H", "2H"} and (r.signals.tf_e == "2H").any()
    r = Engine("EURUSD", m, TAUGHT_LTF).run()
    s = r.signals
    assert len(s) and set(s.tf_e) <= {"30m", "15m"} and r.rejects.get("ltf_armed", 0) > 0
    for o in s.itertuples():                                   # the refined V-shape wick lies inside the 4H/2H zone [htf stop .. htf entry]
        lo, hi = sorted((o.f_htf_stop, o.f_htf_entry))
        assert lo <= o.f_ltf_far <= hi and o.rr >= TAUGHT.min_rr
    if (s.tf_e == "15m").any():
        assert s[s.tf_e == "15m"].f_inducement.all()
