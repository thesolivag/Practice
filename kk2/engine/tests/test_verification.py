"""Verification audit (kk2/replay/VERIFICATION.md): regression tests for the bug fixed (V1) and invariant/fuzz tests
(no lookahead in pivots, incremental == batch, buy/sell mirror symmetry, HTF boundaries)."""
import random
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd

from kk2.engine.bars import resample
from kk2.engine.engine import Engine
from kk2.engine.entry import Order
from kk2.engine.params import DEFAULT
from kk2.engine.structure import LineStructure, pivots_from_closes, breakout_reference
from kk2.engine.story import CONFIRMED


# ---------------------------------------------------------------- V1: gap through entry AND stop must not book +1R
def _h1(rows, start="2024-03-04 00:00"):
    t = pd.date_range(start, periods=len(rows), freq="h", tz="UTC")
    return pd.DataFrame({"time": t, "open": [r[0] for r in rows], "high": [r[1] for r in rows],
                         "low": [r[2] for r in rows], "close": [r[3] for r in rows]})


def _engine_with_order(long, params):
    # 3 flat bars, then bar 3 opens beyond the stop (gap), then 2 more bars
    if long:
        px = 1.1020
        rows = [(px, px + .0005, px - .0005, px)] * 3 + [(1.0900, 1.0910, 1.0890, 1.0905), (1.0905, 1.0915, 1.0895, 1.0910)]
        entry, stop, target = 1.1000, 1.0950, 1.1100
    else:
        px = 1.0980
        rows = [(px, px + .0005, px - .0005, px)] * 3 + [(1.1100, 1.1110, 1.1090, 1.1095), (1.1095, 1.1105, 1.1085, 1.1090)]
        entry, stop, target = 1.1000, 1.1050, 1.0900
    e = Engine("EURUSD", _h1(rows), params)
    m = SimpleNamespace(id="S1", state=CONFIRMED)
    e.ladder_machines["S1"] = m
    o = Order("O1", "S1", "EURUSD", "4H", 1 if long else -1, "CM", entry, stop, target, 2.0, None, (0, 0), {}, "A", 5)
    e.pend.append(o)
    return e, o


def test_v1_gap_beyond_stop_cancels_instead_of_phantom_plus_1r():
    for long in (True, False):
        e, o = _engine_with_order(long, DEFAULT)
        for n in range(e.mtf["1H"].n):
            e._manage(n)
        assert o.state == "CANCELLED_GAP_BEYOND_STOP" and not e.trades and not e.pos


def test_v1_legacy_flag_documents_the_defect():
    for long in (True, False):
        e, o = _engine_with_order(long, replace(DEFAULT, cancel_gap_beyond_stop=False))
        for n in range(e.mtf["1H"].n):
            e._manage(n)
        assert len(e.trades) == 1 and e.trades[0]["reason"] == "stop" and abs(e.trades[0]["r"] - 1.0) < 1e-9   # phantom win


def test_v1_normal_stop_is_minus_one_r_both_sides():
    e, o = _engine_with_order(True, DEFAULT)
    b = e.mtf["1H"]; b.o[3], b.h[3], b.l[3], b.c[3] = 1.1020, 1.1022, 1.0940, 1.0945   # dips through entry and stop, no gap
    for n in range(e.mtf["1H"].n):
        e._manage(n)
    assert len(e.trades) == 1 and abs(e.trades[0]["r"] + 1.0) < 1e-9


# ---------------------------------------------------------------- structure fuzz
def _walk(rng, n, step):
    c = [0.0]
    for _ in range(n):
        c.append(c[-1] + rng.randint(-step, step))
    return c


def test_incremental_structure_equals_batch_prefix_and_mirrors():
    rng = random.Random(7)
    for _ in range(120):
        k, c = rng.choice([1, 2, 3]), _walk(rng, rng.randint(5, 90), rng.choice([1, 3]))
        s, m = LineStructure("X", k), LineStructure("X", k)
        for i, x in enumerate(c):
            s.update(x, x + .5, x - .5, x, i)
            m.update(-x, -x + .5, -x - .5, -x, i)
            ref = pivots_from_closes(c[:i + 1], k)
            assert [(p.idx, p.kind, p.price) for p in s.pivots] == [(p.idx, p.kind, p.price) for p in ref]   # causal: prefix result
        assert [(b.idx, b.dir, b.kind) for b in s.breaks] == [(b.idx, -b.dir, b.kind) for b in m.breaks]    # buy/sell mirror
        for b in s.breaks:
            assert (c[b.idx] > b.level) if b.dir > 0 else (c[b.idx] < b.level)                             # strict close beyond


def test_breakout_reference_mirror_and_same_candle():
    c = [1.12, 1.13, 1.14, 1.15, 1.13, 1.12, 1.125, 1.11, 1.108, 1.105, 1.10, 1.11, 1.12]
    h = [x + .002 for x in c]; l = [x - .002 for x in c]; l[6] = 1.099        # R bar (idx 6) wicks to support K=1.10
    r = breakout_reference(c, h, l, 10, +1, 1, 1.10, True, 60)
    assert r["R"].idx == 6 and r["same_candle"] and r["R2"].idx == 3
    cm, hm, lm = [2.2 - x for x in c], [2.2 - x for x in l], [2.2 - x for x in h]
    q = breakout_reference(cm, hm, lm, 10, -1, 1, 2.2 - 1.10, False, 60)
    assert q["R"].idx == 6 and q["R"].kind == "L" and q["same_candle"] and q["R2"].idx == 3
    assert r["R"].idx <= 10 - 2                                              # SPEC 03 3.1: vertex index <= first_tap - 2


# ---------------------------------------------------------------- bars: boundaries and no lookahead
def _week(start_utc, hours):
    t = pd.date_range(start_utc, periods=hours, freq="h", tz="UTC")
    return pd.DataFrame({"time": t, "open": 1.0, "high": 1.1, "low": 0.9, "close": 1.0})


def test_boundaries_follow_17h_new_york_across_dst():
    # winter week (opens Sun 22:00 UTC) and summer week (opens Sun 21:00 UTC); both end Fri 17:00 NY
    for start, hours, fri_end in (("2024-01-07 22:00", 120, "2024-01-12 22:00"), ("2024-07-07 21:00", 120, "2024-07-12 21:00")):
        h1 = _week(start, hours)
        w = resample(h1, "W"); d = resample(h1, "D")
        assert len(w) == 1 and str(w["end"].iloc[0]) == fri_end + ":00+00:00"
        assert len(d) == 5 and str(d["end"].iloc[-1]) == fri_end + ":00+00:00"
        assert d["start"].iloc[0] == h1["time"].iloc[0]                       # Sunday-evening session belongs to Monday's bar
        assert (resample(h1, "4H")["end"].isin(set(d["end"]))).sum() >= 5


def test_truncation_never_changes_closed_htf_bars():
    h1 = pd.concat([_week("2024-01-07 22:00", 120), _week("2024-01-14 22:00", 120), _week("2024-01-21 22:00", 120)], ignore_index=True)
    h1["close"] = np.linspace(1, 2, len(h1))
    full = {tf: resample(h1, tf) for tf in ("4H", "D", "W")}
    for cut in (30, 77, 119, 150, 241, 301):
        part = h1.iloc[:cut]
        for tf in full:
            p = resample(part, tf)
            assert p.equals(full[tf].iloc[:len(p)])                          # earlier bars identical
            assert (p["end"] <= part["time"].iloc[-1] + pd.Timedelta(hours=1)).all()   # visible only after nominal close
