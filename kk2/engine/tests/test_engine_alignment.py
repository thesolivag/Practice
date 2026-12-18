"""ENGINE_ALIGNMENT (kk2/telegram/ENGINE_ALIGNMENT.md): regression tests for the params derived from Kevin's Telegram trades.
(a) alignment grade, (b) H1 breakout confirms a D storyline, (c) farther target instead of a lower min_rr, (e) partial + break-even exits,
(f) hard block into a fresh opposing D/W/M level; defaults neutral; no lookahead with everything switched on."""
import os
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from kk2.engine.bars import load_h1
from kk2.engine.engine import Engine
from kk2.engine.entry import Order
from kk2.engine.levels import Level, LevelBook, FRESH, SELL, BUY, next_target, target_candidates
from kk2.engine.params import DEFAULT, PRE_ALIGN, PARAM_SOURCES
from kk2.engine.story import StoryEngine, Machine, CONFIRMED, PENDING
from kk2.engine.structure import LineStructure, Pivot
from .helpers import mk_tf
from .test_entry import setup as entry_setup
from .test_verification import _h1

STACK = ("M", "W", "D", "4H")


# ------------------------------------------------------------------ defaults
def test_defaults_neutral_and_documented():
    assert DEFAULT.gate_mode == "WD4" and DEFAULT.min_align_score == 0 and not DEFAULT.d_confirm_h1
    assert DEFAULT.target_mode == "story" and PRE_ALIGN.target_mode == "nearest"           # the one default changed (ENGINE_ALIGNMENT.md, pre-registered rule)
    assert PRE_ALIGN == __import__("dataclasses").replace(DEFAULT, target_mode="nearest")
    assert DEFAULT.partial_r == 0 and DEFAULT.be_r == 0 and DEFAULT.opp_block_r == 0
    for k in ("min_align_score + gate_mode=grade", "d_confirm_h1/h1_confirm_grade_steps", "target_mode/target_max_rr", "partial_r/partial_frac/be_r", "opp_block_r"):
        assert k in PARAM_SOURCES


# ------------------------------------------------------------------ (a) alignment as a grade
def _se(params):
    return StoryEngine(params, {}, {}, {})


def test_grade_gate_counts_agreeing_stack_tfs_and_filters_only_optionally():
    dirs = {"M": -1, "W": -1, "D": 1, "4H": 1}                    # only D and 4H with a long: WD4 fails
    assert not _se(DEFAULT)._gate_ok(dirs, 1)
    g0 = _se(replace(DEFAULT, gate_mode="grade"))
    assert g0.align_score(dirs, 1) == 2 and g0.align_score(dirs, -1) == 2 and g0._gate_ok(dirs, 1) and g0._gate_ok({}, 1)
    assert _se(replace(DEFAULT, gate_mode="grade", min_align_score=2))._gate_ok(dirs, 1)
    assert not _se(replace(DEFAULT, gate_mode="grade", min_align_score=3))._gate_ok(dirs, 1)


def test_every_order_stores_align_score():
    e, bias, i = entry_setup()
    bias["aligned_tfs"] = 3
    o = e.on_tf_close("4H", i, bias)
    assert o is not None and o.flags["align_score"] == 3


# ------------------------------------------------------------------ (b) H1 breakout confirms a D storyline
def _d_story(params, h1_closes):
    """one D bar (day 0) whose rejection machine is PENDING on the 4H reference; H1 bars of day 1 given by closes."""
    D = mk_tf("D", [(1.10, 1.1005, 1.09, 1.095, 0, 1), (1.095, 1.096, 1.08, 1.085, 1, 2)])
    H4 = mk_tf("4H", [(1.095, 1.096, 1.094, 1.095, k / 6, (k + 1) / 6) for k in range(12)])
    H1 = mk_tf("1H", [(c, c + 1e-4, c - 1e-4, c, k / 24, (k + 1) / 24) for k, c in enumerate([1.095] * 24 + h1_closes)])
    se = StoryEngine(params, {"D": D, "4H": H4, "1H": H1}, {"D": LevelBook("D", params)}, {"D": LineStructure("D"), "4H": LineStructure("4H")})
    K = Level("D", "A", 1.10, 0, D.start[0], SELL, -1)
    m = Machine("D0S1", "D", "4H", -1, K, 0, D.end[0], (1.09, 1.1005), 3, SimpleNamespace(price=1.0900), None, False, t_formed=D.end[0])
    m.flags = {"not_fresh": False, "choch_first": False, "same_period": False, "sweep_before_break": False, "overlap": False}
    m.h1_tap, m.h1_ref = 20, SimpleNamespace(price=1.0930)
    se.machines.append(m); se.live.append(m)
    return se, m, H1


def test_h1_break_confirms_d_story_with_lower_grade_and_flag():
    p = replace(DEFAULT, d_confirm_h1=True)
    se, m, H1 = _d_story(p, [1.0940, 1.0935, 1.0925, 1.0920])
    for j in range(24, H1.n):
        se.on_h1_close(j)
    assert m.state == CONFIRMED and m.flags["h1_confirm"]
    assert m.confirm_end == H1.end[26] and m.broken_level == 1.0930       # the first H1 CLOSE below the H1 reference (wick does not count)
    assert m.periods_after == 1 and m.grade == "MEDIUM"                    # next-day break = HIGH, one step lower for the H1 confirmation


def test_h1_wick_is_not_a_break_and_4h_story_untouched_without_flag():
    se, m, H1 = _d_story(replace(DEFAULT, d_confirm_h1=True), [1.0940, 1.0935, 1.0931])
    H1.l[25] = 1.0900                                                     # wick through, close back
    for j in range(24, H1.n):
        se.on_h1_close(j)
    assert m.state == PENDING
    e = Engine("EURUSD", _h1([(1.1, 1.1, 1.1, 1.1)] * 30), DEFAULT)
    e.story.on_h1_close = lambda j: (_ for _ in ()).throw(AssertionError("hook must be off by default"))
    e.run()


# ------------------------------------------------------------------ (c) farther target instead of a lower min_rr
def test_target_candidates_nearest_first_and_consistent_with_next_target():
    s = LineStructure("D")
    for k, w in enumerate((1.1040, 1.1300, 1.1150)):
        s.unswept.append(Pivot(k, "H", w - .001, w, k + 1))
    c = target_candidates(1.1008, 1, [], [s])
    assert c == [1.1040, 1.1150, 1.1300] and next_target(1.1008, 1, [], [s], use_overlap=False) == c[0]


def test_first_ok_takes_the_next_liquidity_that_pays_min_rr():
    e, bias, i = entry_setup(target_wick=1.1040)                   # nearest target pays < 3.5R -> rejected by default
    assert e.on_tf_close("4H", i, bias) is None and e.rejects["min_rr"] == 1
    e, bias, i = entry_setup(target_wick=1.1040, params=replace(DEFAULT, target_mode="first_ok"))
    e.structs["D"].unswept.append(Pivot(1, "H", 1.1190, 1.1200, 2))
    o = e.on_tf_close("4H", i, bias)
    assert o is not None and abs(o.target - 1.1200) < 1e-12 and o.rr >= DEFAULT.min_rr and o.flags["target_kind"] == "further"
    e, bias, i = entry_setup(target_wick=1.1040, params=replace(DEFAULT, target_mode="first_ok", target_max_rr=5.0))
    e.structs["D"].unswept.append(Pivot(1, "H", 1.1190, 1.1200, 2))          # 1.1200 pays ~15R > cap -> nothing qualifies
    assert e.on_tf_close("4H", i, bias) is None


def test_story_mode_uses_the_storyline_final_target():
    e, bias, i = entry_setup(params=replace(DEFAULT, target_mode="story"))
    bias["machine"].targets = [1.0900, 1.1250]
    o = e.on_tf_close("4H", i, bias)
    assert o is not None and abs(o.target - 1.1250) < 1e-12 and o.flags["target_kind"] == "story"
    e, bias, i = entry_setup(params=replace(DEFAULT, target_mode="story"))
    bias["machine"].targets = [1.0900]                             # final target behind the entry -> nearest that pays
    o = e.on_tf_close("4H", i, bias)
    assert o is not None and abs(o.target - 1.1100) < 1e-12 and o.flags["target_kind"] == "nearest"


# ------------------------------------------------------------------ (f) block into a fresh opposing HTF level
def test_opp_block_rejects_fresh_opposing_daily_level_between_entry_and_target():
    p = replace(DEFAULT, opp_block_r=3.0)
    e, bias, i = entry_setup(params=p)
    bk = LevelBook("D", p)
    lv = Level("D", "A", 1.1030, 0, np.datetime64("2023-01-01"), SELL, -1); lv.events.append((lv.t_form, FRESH))
    bk.active.append(lv); e.books["D"] = bk
    assert e.on_tf_close("4H", i, bias) is None and e.rejects["opp_fresh_htf_level"] == 1      # 1.1030 is ~1.7R above the 1.1008 entry
    lv.price = 1.1090                                                                          # beyond 3R: allowed
    assert e.on_tf_close("4H", i, bias) is not None
    lv.price, lv.role = 1.1030, BUY                                                            # same-side (support) level never blocks a long
    assert e.on_tf_close("4H", i, bias) is not None


# ------------------------------------------------------------------ (e) partial + break-even exit management
def _run_order(rows, params, entry=1.1000, stop=1.0990, target=1.1050):
    e = Engine("EURUSD", _h1(rows), params)
    e.ladder_machines["S1"] = SimpleNamespace(id="S1", state=CONFIRMED)
    o = Order("O1", "S1", "EURUSD", "1H", 1, "CM", entry, stop, target, 5.0, None, (0, 0), {}, "A", 5)
    e.pend.append(o)
    for n in range(e.mtf["1H"].n):
        e._manage(n)
    return e.trades


FLAT = (1.1005, 1.1008, 1.1002, 1.1005)
FILL = (1.1004, 1.1006, 1.0999, 1.1003)                     # touches the 1.1000 limit, nothing else


def test_partial_at_1r_then_breakeven_books_half_r():
    p = replace(DEFAULT, partial_r=1.0, be_r=1.0)
    rows = [FLAT, FILL, (1.1003, 1.1012, 1.1002, 1.1010), (1.1010, 1.1011, 1.0998, 1.1000), FLAT]
    t = _run_order(rows, p)
    assert len(t) == 1 and abs(t[0]["r"] - 0.5) < 1e-9 and t[0]["reason"] == "breakeven" and t[0]["partial"] and abs(t[0]["stop_frac"] - 0.5) < 1e-9
    t = _run_order(rows, DEFAULT)                                   # single target: still open at the end, no trade
    assert t == []


def test_partial_then_target_and_stop_first_when_stop_and_partial_share_a_bar():
    p = replace(DEFAULT, partial_r=1.0, be_r=1.0)
    t = _run_order([FLAT, FILL, (1.1003, 1.1012, 1.1002, 1.1010), (1.1010, 1.1055, 1.1008, 1.1050)], p)
    assert abs(t[0]["r"] - (0.5 * 1 + 0.5 * 5)) < 1e-9 and t[0]["reason"] == "target"
    t = _run_order([FLAT, FILL, (1.1003, 1.1012, 1.0985, 1.1000)], p)         # +1R and the stop in one bar: stop first, no partial
    assert abs(t[0]["r"] + 1.0) < 1e-9 and not t[0]["partial"]


def test_breakeven_moves_from_next_bar_and_fill_bar_triggers_ignored():
    p = replace(DEFAULT, be_r=1.0)
    t = _run_order([FLAT, FILL, (1.1003, 1.1012, 1.0999, 1.1005), FLAT, (1.1005, 1.1006, 1.0985, 1.0990)], p)
    assert abs(t[0]["r"] - 0.0) < 1e-9 and t[0]["reason"] == "breakeven"        # BE armed at bar 2, its own low 1.0999 is not a BE stop
    p2 = replace(DEFAULT, partial_r=1.0, be_r=1.0)
    t = _run_order([FLAT, (1.1004, 1.1015, 1.0999, 1.1003), (1.1003, 1.1006, 1.0985, 1.0990)], p2)
    assert abs(t[0]["r"] + 1.0) < 1e-9 and not t[0]["partial"]                  # +1R printed in the fill bar does not count


# ------------------------------------------------------------------ integration: no lookahead with every new param on
DATA = "/tmp/claude-0/s/439278906345/scratchpad/prices/EURUSD_H1.csv.gz"
ALL = replace(DEFAULT, gate_mode="grade", min_align_score=1, d_confirm_h1=True, target_mode="story", partial_r=2.0, be_r=2.0, opp_block_r=1.0)


@pytest.mark.skipif(not os.path.exists(DATA), reason="price data not present")
def test_no_lookahead_with_alignment_params():
    h = load_h1(DATA).iloc[:11000]
    full = Engine("EURUSD", h, ALL).run()
    cut_n = 8500
    cut = Engine("EURUSD", h.iloc[:cut_n], ALL).run()
    cut_time = h["time"].iloc[cut_n - 1] + pd.Timedelta(hours=1)
    a = full.signals[full.signals["time"] <= cut_time].drop(columns=["status"]).reset_index(drop=True)
    b = cut.signals.drop(columns=["status"]).reset_index(drop=True)
    assert len(b) > 0 and b["f_h1_confirm"].fillna(False).astype(bool).any()
    cols = sorted(set(a.columns) | set(b.columns))
    pd.testing.assert_frame_equal(a.reindex(columns=cols), b.reindex(columns=cols), check_dtype=False)
    ta = full.trades[full.trades["exit_time"] < cut_time].reset_index(drop=True)
    tb = cut.trades[cut.trades["exit_time"] < cut_time].reset_index(drop=True)
    cols = sorted(set(ta.columns) | set(tb.columns))
    assert len(tb) > 0 and tb["partial"].any()
    pd.testing.assert_frame_equal(ta.reindex(columns=cols), tb.reindex(columns=cols), check_dtype=False)
    m = [x for x in full.machines if x.flags.get("h1_confirm")]
    assert m and all(x.B == "D" for x in m)
