import os
import pandas as pd
import pytest
from kk2.engine.bars import load_h1
from kk2.engine.engine import Engine, run_pair
from kk2.engine.params import DEFAULT, PARAM_SOURCES

DATA = "/tmp/claude-0/s/439278906345/scratchpad/prices/EURUSD_H1.csv.gz"
pytestmark = pytest.mark.skipif(not os.path.exists(DATA), reason="price data not present")


@pytest.fixture(scope="module")
def runs():
    h = load_h1(DATA)
    full = h.iloc[:11000]
    cut_n = 8500
    r_full = run_pair("EURUSD", full)
    r_cut = run_pair("EURUSD", full.iloc[:cut_n])
    return full, cut_n, r_full, r_cut


def test_no_lookahead_truncating_future_does_not_change_earlier_signals(runs):
    full, cut_n, r_full, r_cut = runs
    cut_time = full["time"].iloc[cut_n - 1] + pd.Timedelta(hours=1)
    a = r_full.signals[r_full.signals["time"] <= cut_time].drop(columns=["status"]).reset_index(drop=True)
    b = r_cut.signals.drop(columns=["status"]).reset_index(drop=True)
    assert len(b) > 0, "need signals in the window for a meaningful test"
    cols = sorted(set(a.columns) | set(b.columns))
    pd.testing.assert_frame_equal(a.reindex(columns=cols), b.reindex(columns=cols), check_dtype=False)
    ta = r_full.trades[r_full.trades["exit_time"] < cut_time - pd.Timedelta(days=0)]
    tb = r_cut.trades
    tb = tb[tb["exit_time"] < cut_time].reset_index(drop=True); ta = ta.reset_index(drop=True)
    cols = sorted(set(ta.columns) | set(tb.columns))
    pd.testing.assert_frame_equal(ta.reindex(columns=cols), tb.reindex(columns=cols), check_dtype=False)


def test_storyline_machines_prefix_stable(runs):
    full, cut_n, r_full, r_cut = runs
    ids_cut = [(m.id, m.dir, m.grade, m.confirm_end) for m in r_cut.machines if m.state == "CONFIRMED" or m.grade]
    full_by = {m.id: (m.id, m.dir, m.grade, m.confirm_end) for m in r_full.machines}
    for t in ids_cut:
        assert full_by[t[0]][:2] == t[:2]


def test_deterministic(runs):
    full, cut_n, r_full, r_cut = runs
    again = run_pair("EURUSD", full.iloc[:cut_n])
    pd.testing.assert_frame_equal(again.signals, r_cut.signals, check_dtype=False)


def test_signals_are_well_formed(runs):
    _, _, r, _ = runs
    s = r.signals
    long = s["dir"] > 0
    assert (s.loc[long, "stop"] < s.loc[long, "entry"]).all() and (s.loc[long, "target"] > s.loc[long, "entry"]).all()
    assert (s.loc[~long, "stop"] > s.loc[~long, "entry"]).all() and (s.loc[~long, "target"] < s.loc[~long, "entry"]).all()
    assert (s["rr"] >= DEFAULT.min_rr).all() and s["grade"].isin(["A+", "A", "B"]).all()
    assert {"f_same_period", "f_not_fresh", "f_inducement"} <= set(s.columns)


def test_params_documented():
    assert "min_rr" in PARAM_SOURCES and PARAM_SOURCES["k_pivot"][1].startswith("spec/01")
