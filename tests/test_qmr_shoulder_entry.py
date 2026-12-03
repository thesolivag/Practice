from types import SimpleNamespace

import numpy as np
import pytest

from slk import entry


def ts(value):
    return np.datetime64(value, "ns")


@pytest.fixture
def sample():
    starts = np.array([
        ts("2026-11-24T14"), ts("2026-11-24T18"), ts("2026-11-24T22"),
        ts("2026-11-25T10"), ts("2026-11-25T14"), ts("2026-11-25T18"),
        ts("2026-11-29T22"), ts("2026-11-30T02"), ts("2026-11-30T06"),
    ])
    h4 = {
        "start": starts, "end": starts + np.timedelta64(4, "h"),
        "open": np.array([189.982, 190.586, 190.087, 191.048, 191.838, 191.501, 190.417, 190.426, 190.331]),
        "close": np.array([190.586, 190.561, 190.527, 191.844, 191.495, 191.541, 190.423, 190.335, 190.296]),
        "high": np.array([190.721, 190.732, 190.641, 192.188, 192.150, 191.767, 190.806, 190.515, 190.474]),
        "low": np.array([189.958, 190.542, 190.068, 191.038, 191.092, 191.501, 190.357, 190.200, 190.157]),
    }
    qm = {"shoulder_i": 0, "neck_i": 2, "head_i": 3, "brk": 6,
          "shoulder": 190.586, "neck": 190.527, "head": 191.844, "head_x": 192.188}
    h1 = {"start": np.array([ts("2026-11-30T21"), ts("2026-11-30T22"), ts("2026-12-01T08")]),
          "high": np.array([190.700, 190.400, 190.611])}
    px = SimpleNamespace(
        cfg={**entry.DEFAULT, "max_stop_pips": 50, "qmr_rejection_ladder": True, "qmr_shoulder_entry": True},
        P=0.01, bars=lambda tf: h4, qms=lambda tf, sell: [qm], piv=lambda tf: [], h1=h1,
    )
    story = {"story": "D", "tap_time": "2026-11-24 22:00", "target": 188.481}
    return px, story, h4


def test_carries_h4_level_forward_and_fills_only_after_bias(sample, monkeypatch):
    px, story, _ = sample
    fallback_calls = []

    def fallback(*args, **kwargs):
        fallback_calls.append(kwargs["excluded_qms"])
        return [], {"wide_stop": 0, "no_room": 0}

    monkeypatch.setattr(entry, "_qmr_on_trigger_tf", fallback)
    approval, end = ts("2026-11-30T22"), ts("2026-12-02")
    candidates, _ = entry._qmr_candidates(px, "H4", story, True, approval, end)
    assert len(candidates) == 1
    planned = candidates[0]
    assert planned["entry"] == 190.586
    assert planned["stop"] == pytest.approx(190.816)
    assert planned["active"] == approval
    assert planned["rejection_closed_at"] == "2026-11-25 02:00"
    assert planned["neckline_known_at"] == "2026-11-30 02:00"
    assert fallback_calls == [{(0, 6)}, {(0, 6)}]
    _, filled = entry._walk(px, candidates, True, end)
    assert filled == 2


def test_waits_for_neckline_and_respects_story_end(sample):
    px, story, h4 = sample
    approval = ts("2026-11-27T22")
    px.cfg["candidate_active_at"] = ts("2026-11-29T22")
    found, _, _ = entry._qmr_shoulder_candidates(px, story, True, approval, ts("2026-12-02"))
    assert not found
    px.cfg["candidate_active_at"] = ts("2026-11-30T02")
    found, _, _ = entry._qmr_shoulder_candidates(px, story, True, approval, ts("2026-11-30T02"))
    assert not found
    found, _, _ = entry._qmr_shoulder_candidates(px, story, True, approval, ts("2026-12-02"))
    assert len(found) == 1
    h4["high"][2] = 190.550
    found, _, preferred = entry._qmr_shoulder_candidates(px, story, True, approval, ts("2026-12-02"))
    assert not found
    assert not preferred


def test_risk_veto_does_not_fall_back_for_same_qm(sample):
    px, story, _ = sample
    px.cfg["max_stop_pips"] = 20
    found, why, preferred = entry._qmr_shoulder_candidates(
        px, story, True, ts("2026-11-27T22"), ts("2026-12-02"),
    )
    assert not found
    assert why["wide_stop"] == 1
    assert preferred == {(0, 6)}
