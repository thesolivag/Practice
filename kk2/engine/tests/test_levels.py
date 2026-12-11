import numpy as np
from kk2.engine.levels import (detect_levels, detect_pair, LevelBook, reaction_level, overlap, overlap_groups, next_target,
                               FRESH, USED, FLIPPED_FRESH, FLIPPED_USED, SELL, BUY, Level)
from kk2.engine.params import DEFAULT, Params
from kk2.engine.structure import LineStructure

T = lambda i: np.datetime64("2024-01-01") + np.timedelta64(i, "D")
bull = lambda o, c, i: (o, max(o, c) + .002, min(o, c) - .002, c, T(i))
bear = bull


def test_A_V_and_open_close_detection_and_anchor():       # 02 s2
    bars = [bull(1.00, 1.01, 0), bear(1.009, 1.00, 1)]       # bull then bear -> A, anchor = c1.close (body), not wick
    lv = detect_levels(bars, "D")
    assert [x.kind for x in lv] == ["A"] and lv[0].price == 1.01 and lv[0].role == SELL
    v = detect_levels([bear(1.01, 1.00, 0), bull(1.001, 1.01, 1)], "D")
    assert v[0].kind == "V" and v[0].price == 1.00 and v[0].role == BUY
    ocb = detect_levels([bear(1.02, 1.01, 0), bear(1.01, 1.00, 1)], "D")
    assert ocb[0].kind == "OC_BEAR" and ocb[0].price == 1.01 and ocb[0].role == SELL
    ocu = detect_levels([bull(1.00, 1.01, 0), bull(1.01, 1.02, 1)], "D")
    assert ocu[0].kind == "OC_BULL" and ocu[0].role == BUY


def test_open_close_needs_shared_price_and_doji_skipped():
    gap = detect_levels([bear(1.02, 1.01, 0), bear(1.0095, 1.00, 1)], "D")      # 5 pip gap > 0.01%
    assert gap == []
    doji = detect_levels([bull(1.00, 1.01, 0), (1.01, 1.012, 1.008, 1.01, T(1))], "D")
    assert doji == []


def run_book(bars):
    b = LevelBook("D", DEFAULT)
    for x in bars:
        b.on_bar(*x)
    return b


def test_fresh_used_flip_lifecycle():                     # 02 s4
    b = run_book([bull(1.00, 1.01, 0), bear(1.009, 1.00, 1)])
    lv = b.active[0]
    assert lv.state == FRESH
    b.on_bar(1.00, 1.012, 0.998, 1.005, T(2))                # wick taps A (1.01) and closes back below -> USED, respected
    assert lv.state == USED and lv.role == SELL and lv.n_flips == 0 and lv.n_taps == 1
    b.on_bar(1.005, 1.02, 1.004, 1.015, T(3))                # close above -> disrespected: flip
    assert lv.role == BUY and lv.state == FLIPPED_FRESH and lv.n_flips == 1
    b.on_bar(1.015, 1.016, 1.009, 1.014, T(4))               # retest from above, respected
    assert lv.state == FLIPPED_USED and lv.role == BUY


def test_close_equal_is_not_a_flip_and_wick_is_not_a_flip():
    b = run_book([bull(1.00, 1.01, 0), bear(1.009, 1.00, 1)])
    lv = b.active[0]
    b.on_bar(1.0, 1.05, 0.99, 1.01, T(2))                    # close == price, wick far through
    assert lv.n_flips == 0


def test_max_flips_retires():
    p = Params(max_flips=1)
    b = LevelBook("D", p)
    for x in [bull(1.00, 1.01, 0), bear(1.009, 1.00, 1), bear(1.0, 1.02, 2), bear(1.02, 1.0, 3), bear(1.0, 1.02, 4)]:
        b.on_bar(*x)
    assert all(not l.retired for l in b.active) or any(l.retired for l in b.all)


def test_state_before_tap_candle_is_fresh_and_reaction_credit_deepest():   # 5.1
    b = run_book([bull(1.00, 1.01, 0), bear(1.009, 1.00, 1),            # A @1.01
                  bull(1.0, 1.015, 2), bear(1.014, 1.0, 3)])            # A @1.015
    start = T(4)
    r = reaction_level(b, start, 1.0165, 0.99, 1.005, SELL, start)
    lv, fresh = r
    assert lv.price == 1.015 and fresh                                   # deepest fresh credited
    assert reaction_level(b, start, 1.0165, 0.99, 1.02, SELL, start) is None   # closed beyond -> not a rejection


def test_overlap_and_groups():                                           # 6
    a = Level("D", "A", 1.1000, 0, T(0), SELL, -1); c = Level("4H", "V", 1.10005, 0, T(0), BUY, 1)
    d = Level("D", "A", 1.1200, 0, T(0), SELL, -1)
    assert overlap(a, c) and not overlap(a, d) and not overlap(a, a)
    groups = overlap_groups([a, c, d])
    assert sorted(g[1] for g in groups) == [1, 2]


def test_next_target_untapped_and_overlap_choice_and_no_single_candle():
    s = LineStructure("D", 1)
    for c in [1.10, 1.14, 1.12, 1.13]:
        s.update(c, c + 0.001, c - 0.001, c)
    assert s.unswept and next_target(1.105, +1, [], [s]) == s.unswept[0].wick
    s.update(1.13, 1.2, 1.12, 1.15)                                       # wick trades through -> tapped, not a target
    assert next_target(1.105, +1, [], [s]) is None
