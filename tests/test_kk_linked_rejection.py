import numpy as np

from slk import kk_level_audit


def test_gbpusd_third_candle_close_is_linked_to_later_structure_break():
    values = np.array([
        (1.30617, 1.31215, 1.30461, 1.31149),
        (1.31151, 1.31292, 1.31144, 1.31163),
        (1.31104, 1.31193, 1.31060, 1.31091),
        (1.31091, 1.31175, 1.30967, 1.31022),
        (1.31018, 1.31188, 1.30970, 1.31093),
        (1.31092, 1.31190, 1.30959, 1.31189),
        (1.31187, 1.31233, 1.31010, 1.31075),
        (1.31079, 1.31089, 1.31041, 1.31050),
        (1.31049, 1.31150, 1.30931, 1.31150),
        (1.31149, 1.31319, 1.31136, 1.31252),
        (1.31251, 1.31307, 1.31153, 1.31262),
        (1.31262, 1.31348, 1.31074, 1.31201),
        (1.31206, 1.31218, 1.30939, 1.30991),
    ])
    names = ("open", "high", "low", "close")
    earlier = dict(zip(names, values[:-1].T))
    assert list(kk_level_audit.linked_rejection_breaks(earlier, True, .0001, 2)) == []
    bars = dict(zip(names, values.T))
    assert list(kk_level_audit.linked_rejection_breaks(bars, True, .0001, 2)) == [(1, 3, 12)]
    assert bars["close"][12] > bars["low"][3]
