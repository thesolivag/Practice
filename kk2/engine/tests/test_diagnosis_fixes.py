"""Regression tests for the changes logged in kk2/replay/CHANGES.md (TRAIN-diagnosis session).  Each cites its course evidence."""
import numpy as np
import pandas as pd
from dataclasses import replace
from types import SimpleNamespace

from kk2.engine.bars import TFBars
from kk2.engine.entry import EntryEngine
from kk2.engine.levels import Level, LevelBook, BUY, SELL, FRESH
from kk2.engine.params import DEFAULT
from kk2.engine.story import StoryEngine, CONFIRMED, IDLE, PENDING
from kk2.engine.structure import LineStructure, Pivot, pivots_before, pivots_from_closes
from .helpers import BASE
from .test_entry import setup
from .test_story import build


def _level(tf, price, role, origin, idx=2):
    t = BASE - np.timedelta64(50, "D")
    lv = Level(tf, "V" if origin > 0 else "A", price, idx, t, role, origin)
    lv.events.append((t, FRESH))
    return lv


# ---- C1: T6 "target tagged before breakout" must not be triggered by the rejection candle's own range
# evidence: asm-trade-review 1766-1779s ("price already tap, so we cannot consider this as the liquidity");
#           asm-building-a-bias 2822-2862s (the "target made" rule is about price running to the target AFTER a breakout).
def test_n6_target_inside_rejection_candle_is_ignored_when_flag_on():
    p_on = replace(DEFAULT, n6_exclude_rej_range=True)
    for flag, params in ((False, DEFAULT), (True, p_on)):
        se, D, W = build([1.079], params=params)
        se.books["W"].active.append(_level("W", 1.090, BUY, +1))          # inside the rejecting weekly range 1.07-1.1005
        se.books["W"].active.append(_level("W", 1.050, BUY, +1))          # beyond the candle: a real target
        se.on_B_close("W", 1)
        for j in range(D.n):
            se.on_L_close("W", j)
        m = se.machines[0]
        if flag:
            assert m.target_ref == 1.050 and m.state == CONFIRMED         # D9 closes below R (1.080) before 1.05 is tagged
        else:
            assert m.target_ref == 1.090 and m.state == IDLE              # legacy behaviour: dies on the candle's own wick


# ---- C2: stop = origin wick + ~1 pip on 4H zones; 5 pips is the stop LENGTH floor (asm-day-3 421-433s; frame f_00372; D3-3/D4-1/TR-A2d)
def test_stop_buffer_and_min_total_length():
    p = replace(DEFAULT, stop_buffer_min_pips=1.0, stop_buffer_zone_frac=0.0, stop_min_total_pips=5.0)
    e, bias, i = setup(params=p)
    o = e.on_tf_close("4H", i, bias)                                       # zone body 1.1000-1.1008, wick low 1.0996
    assert abs(o.stop - (1.0996 - 0.0001)) < 1e-9                          # wick minus 1 pip, no 5-pip buffer
    e2, bias2, i2 = setup(params=p)
    ob = e2._make("4H", i2, bias2["machine"], bias2, "CM", 1.1008, 1.1006, 0.0002, (1.1006, 1.1008), True)
    assert abs(ob.stop - (1.1008 - 0.0005)) < 1e-9                         # tiny zone: stop length floored at 5 pips (CADCHF 1H 5.3p)
    e3, bias3, i3 = setup()                                                # default params unchanged
    assert abs(e3.on_tf_close("4H", i3, bias3).stop - (1.0996 - 0.0005)) < 1e-9


# ---- C3: HTF-zone test accepts a zone sitting on a key level of the next-higher TF (asm-how-to-find-good-setup 972-1031s; spec 04 2.6)
def test_zone_on_next_higher_tf_level_passes_gate_when_flag_on():
    far_rej = (1.20, 1.30)                                                 # weekly rejection candle long left behind
    e, bias, i = setup(rej=far_rej)
    assert e.on_tf_close("4H", i, bias) is None and e.rejects.get("outside_htf_zone") == 1
    book = LevelBook("D", DEFAULT)
    book.active.append(_level("D", 1.1004, BUY, +1))
    e, bias, i = setup(rej=far_rej, params=replace(DEFAULT, zone_gate_htf_levels=True))
    e.books = {"D": book}
    assert e.on_tf_close("4H", i, bias) is not None
    e, bias, i = setup(rej=far_rej, params=replace(DEFAULT, zone_gate_htf_levels=True))
    far = LevelBook("D", DEFAULT)
    far.active.append(_level("D", 1.2000, BUY, +1))                        # level not at the zone: still rejected
    e.books = {"D": far}
    assert e.on_tf_close("4H", i, bias) is None


# ---- allow_h4_origin used to crash (no 1H level book) and had no entry TF
def _tf(tf, rows):
    df = pd.DataFrame({"start": [BASE + np.timedelta64(int(r[4]), "h") for r in rows], "end": [BASE + np.timedelta64(int(r[5]), "h") for r in rows],
                       "open": [r[0] for r in rows], "high": [r[1] for r in rows], "low": [r[2] for r in rows], "close": [r[3] for r in rows], "n": 1})
    return TFBars(tf, df)


def test_h4_origin_story_builds_without_1h_level_book_and_enters_on_1h():
    p = replace(DEFAULT, allow_h4_origin=True, overlap_collapse=False)
    assert p.entry_tfs_for("4H") == ("1H",)
    closes = [1.090, 1.085, 1.092, 1.088, 1.095, 1.093, 1.094, 1.091]
    h1 = _tf("1H", [(c, c + 0.0005, c - 0.0005, c, i, i + 1) for i, c in enumerate(closes * 2)])
    h4 = _tf("4H", [(1.09, 1.0995, 1.088, 1.094, 0, 4), (1.094, 1.1003, 1.09, 1.095, 4, 8)])        # 2nd candle taps 1.10 and closes below
    books = {"4H": LevelBook("4H", p)}
    books["4H"].active.append(_level("4H", 1.10, SELL, -1))
    se = StoryEngine(p, {"4H": h4, "1H": h1}, books, {"4H": LineStructure("4H")})
    se.on_B_close("4H", 1)                                                  # raised KeyError('1H') before the fix
    assert len(se.machines) == 1 and se.machines[0].B == "4H"


# ---- perf helper must be exact where it is used
def test_pivots_before_matches_full_computation_near_the_end():
    rng = np.random.default_rng(7)
    c = 1.1 + np.cumsum(rng.normal(0, 0.001, 3000))
    for end in (400, 1234, 2999):
        full = [(p.idx, p.kind, p.price) for p in pivots_from_closes(c[:end], 1) if p.idx >= end - 120]
        win = [(p.idx, p.kind, p.price) for p in pivots_before(c, end, 1) if p.idx >= end - 120]
        assert full == win
