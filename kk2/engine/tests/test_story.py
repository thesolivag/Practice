import numpy as np
from dataclasses import replace
from kk2.engine.levels import Level, LevelBook, SELL, FRESH
from kk2.engine.params import DEFAULT
from kk2.engine.story import StoryEngine, grade_from_periods, CONFIRMED, PENDING, CHOCH_ONLY, IDLE
from kk2.engine.structure import LineStructure
from .helpers import mk_tf, BASE

K = 1.10
D_CLOSES = [1.090, 1.070, 1.085, 1.080, 1.093, 1.097, 1.098, 1.092, 1.088]


def build(tail, d3_high=1.081, params=DEFAULT):
    """Daily bars 0..; weekly W0 = D0-4, W1 = D5-9.  W1 is the rejecting weekly candle (taps 1.10, closes 1.095)."""
    closes = D_CLOSES + tail
    rows = []
    for i, c in enumerate(closes):
        h = c + 0.001
        if i == 3: h = d3_high
        if i == 6: h = 1.1005                          # first tap of the 1.10 weekly level inside W1
        rows.append((c, h, c - 0.001, c, i, i + 1))
    D = mk_tf("D", rows)
    W = mk_tf("W", [(1.09, 1.095, 1.065, 1.093, 0, 5), (1.097, 1.1005, 1.07, 1.095, 5, 10)])
    mtf = {"D": D, "W": W}
    books = {"W": LevelBook("W", params), "D": LevelBook("D", params)}
    t_form = BASE - np.timedelta64(100, "D")
    lv = Level("W", "A", K, 0, t_form, SELL, -1)
    lv.events.append((t_form, FRESH))
    books["W"].active.append(lv)
    structs = {"W": LineStructure("W"), "D": LineStructure("D")}
    p = replace(params, overlap_collapse=False)
    return StoryEngine(p, mtf, books, structs), D, W


def run(se, D, W, upto):
    se.on_B_close("W", 1)
    for j in range(D.n):
        if j <= upto:
            se.on_L_close("W", j)
    return se.machines[-1] if se.machines else None


def test_tap_reject_close_creates_pending_storyline_candidate():     # 03 T2
    se, D, W = build([1.085, 1.085])
    se.on_B_close("W", 1)
    m = se.machines[0]
    assert m.dir == -1 and m.state == PENDING and m.R.price == 1.080 and m.tap_idx == 6 and not m.same_candle


def test_tap_but_close_beyond_is_not_a_rejection():
    se, D, W = build([1.085])
    W.c[1] = 1.105                                   # weekly closes ABOVE the level: breakout, not rejection
    se.on_B_close("W", 1)
    assert se.machines == []


def test_wick_through_with_close_back_is_valid_rejection():
    se, D, W = build([1.085])
    W.h[1] = 1.2
    se.on_B_close("W", 1)
    assert len(se.machines) == 1


def test_no_breakout_no_storyline():
    se, D, W = build([1.085, 1.085, 1.085])
    m = run(se, D, W, 11)
    assert m.state == PENDING and m.grade is None


def test_breakout_same_period_is_low_grade_flag_not_filter():       # C2 / next-day grade
    se, D, W = build([1.079])                            # D9 closes < R inside the rejecting weekly period
    m = run(se, D, W, 9)
    assert m.state == CONFIRMED and m.grade == "LOW" and m.flags["same_period"] and m.periods_after == 0


def test_breakout_next_period_is_high_grade():
    se, D, W = build([1.085, 1.085, 1.078])                  # D9=1.085? D9 is index 9: tail[0]; D10 next week
    m = run(se, D, W, 11)
    assert m.state == CONFIRMED and m.grade == "HIGH" and m.flags["next_period"] and m.periods_after == 1


def test_late_breakout_medium_and_grade_function():
    assert grade_from_periods(0) == "LOW" and grade_from_periods(1) == "HIGH" and grade_from_periods(2) == "HIGH"
    assert grade_from_periods(3) == "MEDIUM"


def test_wick_below_R_does_not_break():
    se, D, W = build([1.085, 1.085, 1.085])
    D.l[11] = 1.0; 
    m = run(se, D, W, 11)
    assert m.state == PENDING


def test_breakout_with_same_candle_is_only_choch_then_next_break_confirms():   # 03 3.3 / T4 / T5
    se, D, W = build([1.079, 1.085, 1.069], d3_high=1.1005)     # D3 (the V) itself taps 1.10
    m = run(se, D, W, 9)
    assert m.same_candle and m.state == CHOCH_ONLY and m.R2.price == 1.070
    for j in range(10, 12):
        se.on_L_close("W", j)
    assert m.state == CONFIRMED and m.flags["choch_first"] and m.broken_level == 1.070


def test_close_beyond_K_abandons_pending():                  # T6/T7
    se, D, W = build([1.085, 1.085])
    se.on_B_close("W", 1)
    assert se.machines[0].state == PENDING
    se.mtf["W"] = mk_tf("W", [(1.09, 1.095, 1.065, 1.093, 0, 5), (1.097, 1.1005, 1.07, 1.095, 5, 10), (1.095, 1.115, 1.09, 1.11, 10, 15)])
    se.on_B_close("W", 2)
    assert se.machines[0].state == IDLE
