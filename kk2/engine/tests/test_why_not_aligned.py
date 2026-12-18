"""WHY_NOT_ALIGNED session: new options are default-OFF (behaviour unchanged) and behave as documented when switched on."""
from dataclasses import replace
from kk2.engine.params import DEFAULT
from kk2.engine.story import StoryEngine


def _gate(p, dirs, d):
    return StoryEngine(p, {}, {}, {})._gate_ok(dirs, d)


def test_defaults_unchanged():
    assert DEFAULT.gate_mode == "WD4" and DEFAULT.t8_done is True and DEFAULT.min_rr == 3.5


def test_default_gate_needs_w_d_4h():
    assert _gate(DEFAULT, {"W": -1, "D": -1, "4H": -1}, -1)
    assert not _gate(DEFAULT, {"W": -1, "D": 1, "4H": 1}, -1)       # D5-5 / WR2-E4 shape: D and 4H against


def test_htf_gate_only_w_and_m():
    p = replace(DEFAULT, gate_mode="HTF")
    assert _gate(p, {"M": -1, "W": -1, "D": 1, "4H": 1}, -1)         # WR2-E4: M,W bearish, D/4H rallied into the KL
    assert not _gate(p, {"M": 1, "W": -1, "D": -1, "4H": -1}, -1)    # monthly opposes
    assert not _gate(p, {"M": -1, "W": 1, "D": -1, "4H": 1}, -1)     # weekly opposes (TRS2-AU)


def test_htfm_gate_weekly_flat_monthly_decides():
    p = replace(DEFAULT, gate_mode="HTFM")
    assert _gate(p, {"M": -1, "W": 0, "D": 1}, -1)
    assert not _gate(p, {"M": 1, "W": 0, "D": 1}, -1)
