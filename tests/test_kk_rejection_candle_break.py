import numpy as np

from slk import kk_level_audit


def test_eurnzd_rejection_bar_breaks_an_older_confirmed_close_pivot():
    values = np.array([
        (1.99836, 2.00093, 1.99816, 2.00042),
        (2.00007, 2.00091, 1.99559, 1.99981),
        (1.99977, 2.00606, 1.99970, 2.00214),
        (2.00214, 2.00420, 1.99917, 1.99932),
        (1.99930, 2.00200, 1.99809, 2.00056),
        (2.00052, 2.00332, 1.99848, 2.00184),
        (2.00194, 2.00353, 2.00118, 2.00190),
        (1.99930, 2.00249, 1.99523, 2.00032),
        (2.00030, 2.00159, 1.99925, 2.00016),
        (2.00019, 2.00108, 1.99717, 1.99781),
    ])
    names = ("open", "high", "low", "close")
    earlier = dict(zip(names, values[:-1].T))
    assert list(kk_level_audit.rejection_candle_breaks(earlier, True, .0001, 2)) == []
    bars = dict(zip(names, values.T))
    assert list(kk_level_audit.rejection_candle_breaks(bars, True, .0001, 2)) == [(7, 3, 9)]
    assert list(kk_level_audit.linked_rejection_breaks(bars, True, .0001, 2)) == []
