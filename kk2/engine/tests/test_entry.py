import numpy as np
from types import SimpleNamespace
from dataclasses import replace
from kk2.engine.entry import EntryEngine, fully_engulf, zone_used_before_break, pip_size, stop_cap_pips
from kk2.engine.params import DEFAULT
from kk2.engine.structure import LineStructure, Pivot
from .helpers import mk_tf

BARS = [  # (o,h,l,c): V at idx1 (zone body 1.1000-1.1008), A at idx3, break up at idx5
    (1.1020, 1.1025, 1.1010, 1.1015), (1.1008, 1.1010, 1.0996, 1.1000), (1.1000, 1.1012, 1.0998, 1.1010),
    (1.1010, 1.1030, 1.1008, 1.1025), (1.1025, 1.1026, 1.1015, 1.1018), (1.1018, 1.1050, 1.1016, 1.1045)]


def setup(target_wick=1.1100, rej=(1.09, 1.12), params=DEFAULT, bars=BARS):
    rows = [(o, h, l, c, i * 4 / 24, (i + 1) * 4 / 24) for i, (o, h, l, c) in enumerate(bars)]
    mtf = {"4H": mk_tf("4H", rows)}
    s = {"4H": LineStructure("4H"), "W": LineStructure("W"), "D": LineStructure("D")}
    for o, h, l, c in bars:
        s["4H"].update(o, h, l, c)
    s["D"].unswept.append(Pivot(0, "H", target_wick - .001, target_wick, 1))
    m = SimpleNamespace(id="S1", B="W", L="D", dir=1, confirm_end=np.datetime64("2023-12-31"), rej_range=rej)
    bias = {"machine": m, "flags": {}, "grade": "HIGH", "counter_trend": False, "a_plus_alignment": True}
    e = EntryEngine("EURUSD", params, mtf, s, {})
    return e, bias, len(bars) - 1


def test_continuation_entry_stop_target_geometry():              # 04 2.1 / S1 / S2 / T1
    e, bias, i = setup()
    o = e.on_tf_close("4H", i, bias)
    assert o is not None and o.model == "CM"
    assert abs(o.entry - 1.1008) < 1e-9                           # near edge of origin body
    buf = max(5 * 1e-4, 0.5 * (1.1008 - 1.1000))
    assert abs(o.stop - (1.0996 - buf)) < 1e-9                    # far edge (wick) minus buffer
    assert abs(o.target - 1.1100) < 1e-9
    assert abs(o.rr - (1.1100 - 1.1008) / (1.1008 - o.stop)) < 1e-9 and o.rr >= DEFAULT.min_rr


def test_min_rr_and_stop_cap_gates():
    e, bias, i = setup(target_wick=1.1040)
    assert e.on_tf_close("4H", i, bias) is None and e.rejects.get("min_rr") == 1
    wide = list(BARS); wide[1] = (1.1008, 1.1010, 1.0950, 1.1000)
    e, bias, i = setup(bars=wide)
    assert e.on_tf_close("4H", i, bias) is None and e.rejects.get("stop_cap") == 1


def test_zone_must_sit_in_htf_rejection_range():
    e, bias, i = setup(rej=(1.12, 1.13))
    assert e.on_tf_close("4H", i, bias) is None and e.rejects.get("outside_htf_zone") == 1


def test_not_before_storyline_confirmed():
    e, bias, i = setup()
    bias["machine"].confirm_end = np.datetime64("2030-01-01")
    assert e.on_tf_close("4H", i, bias) is None


def test_zone_used_before_breakout_is_skipped():
    lows = [1.10, 1.0996, 1.1020, 1.1040, 1.1005, 1.1030]   # leaves zone then returns into 1.1008 before break
    highs = [x + .002 for x in lows]
    assert zone_used_before_break(lows, highs, 1, 5, 1.1008, True)
    lows2 = [1.10, 1.0996, 1.1020, 1.1040, 1.1030, 1.1030]
    assert not zone_used_before_break(lows2, [x + .002 for x in lows2], 1, 5, 1.1008, True)


def test_fully_engulfing_needs_sweep():                           # 04 2.4
    c1 = (1.10, 1.101, 1.098, 1.099)                              # bearish
    assert fully_engulf(c1, (1.0985, 1.103, 1.097, 1.1015), True)
    assert not fully_engulf(c1, (1.0985, 1.103, 1.0985, 1.1015), True)         # wick not taken
    assert fully_engulf((1.099, 1.101, 1.098, 1.10), (1.1005, 1.102, 1.095, 1.0985), False)


def test_pip_and_caps():
    assert pip_size("USDJPY") == 0.01 and pip_size("EURUSD") == 0.0001
    assert stop_cap_pips("GBPJPY", DEFAULT) == 30 and stop_cap_pips("EURUSD", DEFAULT) == 20
