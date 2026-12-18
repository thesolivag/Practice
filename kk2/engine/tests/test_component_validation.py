"""Regression tests for the two component-validation changes (kk2/replay/CHANGES.md C6, C7); evidence: kk2/replay/VALIDATION.md.

Synthetic tests pin the rule; the real-data tests pin Kevin's drawings (skipped when the H1 files are not on disk)."""
import os
import numpy as np
import pytest

from kk2.engine.levels import LevelBook
from dataclasses import replace
from kk2.engine.params import DEFAULT, CT_FIX
PROT = replace(DEFAULT, dir_protected=True)
from kk2.engine.structure import LineStructure

PRICES = os.environ.get("KK2_PRICES", "/tmp/claude-0/s/439278906345/scratchpad/prices")
T = lambda i: np.datetime64("2024-01-01") + np.timedelta64(i, "D")


def _book(params, bars):
    b = LevelBook("D", params)
    for i, (o, c) in enumerate(bars):
        b.on_bar(o, max(o, c) + .01, min(o, c) - .01, c, T(i))
    return b


def _flat(n):                                   # n alternating candles with true range ~0.03 -> ATR14 ~ 0.03
    return [(1.00, 1.01), (1.01, 1.00)] * (n // 2)


# ------------------------------------------------------------------ C6 open-close gap scaled by ATR
def test_oc_small_gap_needs_atr_tolerance():
    pair = [(1.02, 1.01), (1.0085, 1.00)]       # bear, bear: gap 0.0015 = 0.05 ATR (= 0.15%) -> only with oc_gap_atr
    base = _flat(16)
    assert not [lv for lv in _book(DEFAULT, base + pair).all if lv.kind == "OC_BEAR" and abs(lv.price - 1.01) < 1e-9]
    assert [lv for lv in _book(CT_FIX, base + pair).all if lv.kind == "OC_BEAR" and abs(lv.price - 1.01) < 1e-9]


def test_oc_large_gap_still_rejected_with_atr_tolerance():
    pair = [(1.02, 1.01), (1.0, 0.99)]          # gap 0.01 = 0.33 ATR: not "the same price"
    assert not [lv for lv in _book(CT_FIX, _flat(16) + pair).all if lv.kind == "OC_BEAR" and abs(lv.price - 1.01) < 1e-9]


def test_oc_default_is_unchanged():
    assert DEFAULT.oc_gap_atr == 0.0 and DEFAULT.dir_protected is False


@pytest.mark.skipif(not os.path.exists(f"{PRICES}/AUDJPY_H1.csv.gz"), reason="H1 data not on disk")
@pytest.mark.parametrize("pair,kind,price,t_end", [("AUDJPY", "OC_BEAR", 92.424, "2025-04-04T21:00"),       # asm-top-down: daily 92.434 line (gap 14.7 pips, 0.10 ATR)
                                                   ("CADJPY", "OC_BEAR", 106.268, "2025-10-01T21:00"),      # asm-building-a-bias: daily ~106.2 (gap 8.4 pips, 0.12 ATR)
                                                   ("EURGBP", "OC_BULL", 0.86563, "2026-01-07T22:00")])     # asm-all-in-1: daily KL created 7 Jan (gap 2.9 pips, 0.09 ATR)
def test_his_gap_open_close_lines_are_found(pair, kind, price, t_end):
    from kk2.engine.bars import load_h1, build_mtf
    D = build_mtf(load_h1(f"{PRICES}/{pair}_H1.csv.gz").reset_index(drop=True), ["D"])["D"]
    def found(params):
        b = LevelBook("D", params)
        for i in range(D.n):
            b.on_bar(D.o[i], D.h[i], D.l[i], D.c[i], D.end[i])
            if D.end[i] > np.datetime64(t_end) + np.timedelta64(1, "D"):
                break
        return any(lv.kind == kind and abs(lv.price - price) < 2e-5 * price and str(lv.t_form)[:16] == t_end for lv in b.all)
    assert not found(DEFAULT)
    assert found(CT_FIX)


# ------------------------------------------------------------------ C7 protected-swing direction
def _line(closes, protected):
    s = LineStructure("D", 1, 0.0, protected)
    for i, c in enumerate(closes):
        s.update(c, c + .1, c - .1, c, i)
    return s


UP = [5, 3, 6, 4, 8, 5, 10, 7, 12, 9, 11, 8.5, 13]          # HH/HL staircase; the pullback low 9 -> 8.5 is a minor HL


def test_minor_opposite_break_flips_default_but_not_protected():
    cl = UP[:12]                                              # ends with a close at 8.5 < 9 (minor pivot low after the HH 12)
    assert _line(cl, False).direction == -1                   # old rule: any close-through of the last low flips
    s = _line(cl, True)
    assert s.direction == 1 and s.breaks[-1].kind == "CHOCH"


def test_protected_swing_closed_through_flips():
    cl = UP + [10.5, 12, 8]                                   # prot = 8.5 (the low that launched the BOS at 13); 8 < 8.5
    s = _line(cl, True)
    assert s.direction == -1 and s.breaks[-1].kind == "BMS"


def test_protected_off_is_identical_to_old_behaviour():
    cl = UP + [10.5, 12, 8]
    a, b = _line(cl, False), LineStructure("D", 1, 0.0)
    for i, c in enumerate(cl):
        b.update(c, c + .1, c - .1, c, i)
    assert a.direction == b.direction and [(x.dir, x.kind, x.idx) for x in a.breaks] == [(x.dir, x.kind, x.idx) for x in b.breaks]


@pytest.mark.skipif(not os.path.exists(f"{PRICES}/EURGBP_H1.csv.gz"), reason="H1 data not on disk")
@pytest.mark.parametrize("pair,tf,as_of,truth", [("EURGBP", "W", "2026-01-20T04:00:00Z", 1),        # all-in-1: weekly bullish until a weekly close below the HL
                                                  ("USDCAD", "M", "2026-04-30T21:00:00Z", 1)])      # price-intention: monthly bullish bias dies only below the monthly low
def test_his_sticky_bias(pair, tf, as_of, truth):
    import pandas as pd
    from kk2.engine.bars import load_h1
    from kk2.engine.engine import Engine
    h1 = load_h1(f"{PRICES}/{pair}_H1.csv.gz")
    h1 = h1[h1.time + pd.Timedelta(hours=1) <= pd.Timestamp(as_of)].reset_index(drop=True)
    old = Engine(pair, h1, DEFAULT); old.run()
    new = Engine(pair, h1, PROT); new.run()
    assert old.mrb[tf].direction == -truth
    assert new.mrb[tf].direction == truth
