import numpy as np

from slk.kk_level_audit import Level, rank_levels


def test_h4_qmr_default_and_aligned_breakout_override():
    now = np.datetime64("2026-11-30T14:00")
    qmr = Level("H4", "qmr", 190.586, now, True, 190.806)
    breakout = Level("H4", "breakout", 190.423, now, True, 190.816)
    fallback = Level("H2", "qmr", 190.5, now, True, 190.8)
    ranked, rejected = rank_levels([breakout, qmr, fallback], True, 190, 189.23, 1)
    assert ranked == [qmr, breakout]
    assert rejected == [(fallback, "H4 third-candle rejection takes priority")]

    aligned = Level("H4", "breakout", 190.423, now, True, 190.816, ("D", "H2"))
    assert rank_levels([qmr, aligned], True, 190, 189.23, 1)[0] == [aligned, qmr]


def test_fallback_retains_unqualified_h4_and_excludes_reclaimed_h2():
    now = np.datetime64("2026-11-30T14:00")
    unqualified = Level("H4", "breakout", 1.31022, now, False, 1.31218)
    fallback = Level("H2", "qmr", 1.31024, now, True, 1.31218)
    assert rank_levels([unqualified, fallback], True, 1.309, 1.3046, 1)[0] == [fallback]

    reclaimed = Level("H2", "qmr", 1.31024, now, True, 1.31218, reclaimed_at=now)
    assert rank_levels([reclaimed], True, 1.309, 1.3046, 1)[0] == []
