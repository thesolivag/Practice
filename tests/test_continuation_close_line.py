import numpy as np
import pytest

from slk import entry


@pytest.mark.parametrize("sell", [True, False])
def test_continuation_break_requires_close_line_but_keeps_wick_stop(sell):
    bars = {
        "open": np.array([99, 100, 99.65, 99.50]),
        "close": np.array([100, 99.60, 99.50, 98.80]),
        "high": np.array([100.30, 100.20, 100.10, 99.70]),
        "low": np.array([98.00, 99.30, 99.00, 98.50]),
    }
    if not sell:
        bars = {key: -bars[{"low": "high", "high": "low"}.get(key, key)] for key in bars}
    config = {**entry.DEFAULT, "impulse_mult": 0}
    assert not entry.patterns(bars, sell, config, 0.01)
    config["continuation_break_on_close_line"] = True
    [pattern] = entry.patterns(bars, sell, config, 0.01)
    assert pattern["bo"] == 3
    assert pattern["line"] == (100 if sell else -100)
    assert pattern["c3x"] == (100.10 if sell else -100.10)
    assert pattern["zx"] == (100.30 if sell else -100.30)
    bars["high" if sell else "low"][2] = 99.8 if sell else -99.8
    assert not entry.patterns(bars, sell, config, 0.01)
