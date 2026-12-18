from kk2.engine.structure import (pivots_from_closes, LineStructure, label_pivots, sweep_high, sweep_low,
                                  breakout_reference, alignment, find_inducement, structure_lost, current_range)


def feed(s, closes, wick=0.0):
    out = []
    for c in closes:
        out += s.update(c, c + wick, c - wick, c)
    return out


def test_a_and_v_detection_closes():           # SW1
    p = pivots_from_closes([1, 3, 2, 4, 1, 5, 2])
    assert [(x.kind, x.idx) for x in p] == [("H", 1), ("L", 2), ("H", 3), ("L", 4), ("H", 5)]


def test_pivot_confirmed_only_after_k_closes():
    assert pivots_from_closes([1, 3]) == []
    s = LineStructure("D", 1)
    feed(s, [1, 3])
    assert s.raw == []
    feed(s, [2])
    assert s.raw[0].idx == 1


def test_tie_earliest_is_pivot_and_alternation_collapse():   # SW1 tie, SW2
    p = pivots_from_closes([1, 3, 3, 1], 1, collapse=False)
    assert [(x.kind, x.idx) for x in p] == [("H", 1)]
    q = pivots_from_closes([1, 3, 2.5, 3.5, 1], 1)           # H L H -> alternating kept
    assert [x.kind for x in q] == ["H", "L", "H"]
    r = pivots_from_closes([1, 3, 2, 2.5, 2, 3.5, 1], 1)     # two lows in a row? L(2) H(2.5) L(2) ... alternation holds
    assert all(a.kind != b.kind for a, b in zip(r, r[1:]))


def test_labels():
    p = pivots_from_closes([1, 3, 2, 4, 3, 5, 1])
    labs = label_pivots(p)
    assert "HH" in labs and "HL" in labs


def test_break_is_close_based_strict_and_wick_is_not_break():   # sec 3, S1
    s = LineStructure("D", 1)
    feed(s, [1, 3, 2])                         # swing high 3 confirmed
    assert s.update(2, 9, 1, 3.0) == []        # close == level -> not a break (strict); huge wick irrelevant
    b = s.update(3, 3.5, 3, 3.2)
    assert len(b) == 1 and b[0].dir == 1 and b[0].level == 3
    assert s.update(3.2, 4, 3, 3.5) == []      # consumed, no re-trigger
    assert s.direction == 1


def test_bms_vs_bos_and_most_recent_break():
    s = LineStructure("D", 1)
    out = feed(s, [1, 3, 2, 4, 2.5, 1.0, 0.5])     # up break (4>3) then down below last low
    assert out[0].dir == 1
    downs = [b for b in out if b.dir == -1]
    assert downs and downs[0].kind == "BMS" and s.direction == -1      # MR1


def test_sweep_wick_vs_close():                 # sec 5
    assert sweep_high(10.5, 9.8, 10) and not sweep_high(10.5, 10.2, 10)
    assert sweep_low(0.5, 1.2, 1) and not sweep_low(0.5, 0.8, 1)


def test_range_loss_on_close():                 # RG1/RG2
    s = LineStructure("W", 1)
    feed(s, [1, 3, 2, 4, 3, 5, 4.5, 6])
    r = current_range(s)
    assert r and r["bull"]
    assert not structure_lost(r, r["lo"])            # equal is not a break
    assert structure_lost(r, r["lo"] - 0.1)


def test_breakout_reference_normal_and_same_candle_choch():     # sec 4
    closes = [1.09, 1.07, 1.085, 1.08, 1.093, 1.097, 1.098]
    highs = [1.091, 1.071, 1.086, 1.081, 1.094, 1.098, 1.1005]
    lows = [1.089, 1.069, 1.084, 1.079, 1.092, 1.096, 1.097]
    ref = breakout_reference(closes, highs, lows, 6, -1, 1, k_price=1.10, k_support=False)
    assert ref["R"].idx == 3 and not ref["same_candle"] and ref["R2"] is None
    highs2 = list(highs); highs2[3] = 1.1005               # the V candle itself taps the HTF level
    ref2 = breakout_reference(closes, highs2, lows, 6, -1, 1, k_price=1.10, k_support=False)
    assert ref2["same_candle"] and ref2["R"].idx == 3 and ref2["R2"].idx == 1


def test_alignment_and_inducement():
    d, score, a = alignment({"M": 1, "W": 1, "D": 1, "4H": 1}, ("M", "W", "D", "4H"))
    assert d == 1 and a
    d, score, a = alignment({"M": 1, "W": -1, "D": 1, "4H": -1}, ("M", "W", "D", "4H"))
    assert d is None and not a
    s = LineStructure("1H", 1)
    for c, lo in [(5, 4.9), (4, 3.9), (5, 4.5), (3.5, 3.0), (6, 5.5)]:   # minor low at 4 (wick 3.9) swept by bar3 wick 3.0
        s.update(c, c + .1, lo, c)
    assert find_inducement(s, +1, 3, 20) is not None
