from types import SimpleNamespace

import numpy as np
import pytest

from slk import entry


def clock(hour):
    return np.datetime64("2026-11-27T00", "h") + np.timedelta64(hour, "h")


def candidate(tf, hour, price, expires=12):
    return {
        "tf": tf, "model": "continuation", "entry": price, "stop": price + 1,
        "tp1": 95, "tp2": 90, "c1_time": "2026-11-26 14:00",
        "level_known_at": clock(hour), "active": clock(hour), "expires": clock(expires),
    }


@pytest.fixture
def build(monkeypatch):
    def run(plans, highs, blocked=(), timeframe_closes=None):
        def candidates(px, tf, *args):
            px._ranking_inventory.extend(p for p in (*plans, *blocked) if p["tf"] == tf)
            return [p for p in plans if p["tf"] == tf], {}

        monkeypatch.setattr(entry, "_candidates", candidates)
        start = np.array([clock(hour) for hour in range(len(highs))], dtype="datetime64[ns]")
        tape = {"start": start, "end": start + np.timedelta64(1, "h"),
                "high": np.array(highs), "close": np.full(len(start), 97.0)}
        daily = {key: values[:0] for key, values in tape.items()}
        daily.update(open=daily["close"], low=daily["close"])

        def bars(tf):
            if tf == "D":
                return daily
            closes = (timeframe_closes or {}).get(tf, tape["close"])
            return {**tape, "close": np.asarray(closes)}

        px = SimpleNamespace(
            cfg={**entry.DEFAULT, "entry_tfs": {"D": ("H4", "H2")}, "entry_models": ("continuation",),
                 "alignment": "off"},
            P=0.01, h1=tape, bars=bars,
        )
        return entry._ranked_entry(px, {"story": "D", "target": 90}, True, clock(0), clock(0), clock(14), {})

    return run


def test_h4_takes_priority_when_both_are_actionable(build):
    plans = [candidate("H2", 4, 99), candidate("H4", 4, 101)]
    result = build(plans, [97, 97, 97, 97, 99, 97, 101])
    assert (result["tf"], result["entry"], result["fill_time"]) == ("H4", 101, "2026-11-27 06:00")
    assert result["level_selection"][0]["excluded"] == [
        {"tf": "H2", "entry": 99.0, "reason": "H4 third-candle rejection takes priority"}
    ]


def test_h2_stays_selected_when_h4_appears_later(build):
    plans = [candidate("H2", 2, 99), candidate("H4", 4, 101)]
    prefix = build(plans[:1], [97, 97, 97])
    result = build(plans, [97, 97, 97, 97, 97, 99, 101])
    assert prefix["status"] == "PENDING"
    assert (prefix["tf"], prefix["entry"]) == (result["tf"], result["entry"]) == ("H2", 99)
    assert result["fill_time"] == "2026-11-27 05:00"


def test_expiry_can_select_existing_h4_only_at_expiry_clock(build):
    plans = [candidate("H2", 2, 103, expires=6), candidate("H4", 4, 101)]
    result = build(plans, [97, 97, 97, 97, 101, 97, 97, 101])
    assert (result["tf"], result["created_time"], result["fill_time"]) == (
        "H4", "2026-11-27 06:00", "2026-11-27 07:00",
    )
    assert [r["status"] for r in result["level_selection"]] == ["MISSED", "TRIGGERED"]


def test_structural_h4_risk_veto_does_not_enable_h2_fallback(build):
    plans = [candidate("H2", 4, 99)]
    result = build(plans, [97, 97, 97, 97, 99], blocked=[candidate("H4", 4, 101)])
    assert result["status"] == "NO_SETUP"
    assert result["level_selection"][0]["excluded"] == [
        {"tf": "H2", "entry": 99.0, "reason": "H4 third-candle rejection takes priority"},
        {"tf": "H4", "entry": 101.0, "reason": "entry stop, target or timing rejected by the scanner"},
    ]


def test_h2_own_qm_waits_for_break_and_directional_confirmation():
    rows = [
        ("2026-11-13T14", 0.96766, 0.96792, 0.96509, 0.96572),
        ("2026-11-13T16", 0.96572, 0.96689, 0.96555, 0.96664),
        ("2026-11-13T18", 0.96665, 0.96733, 0.96631, 0.96661),
        ("2026-11-13T20", 0.96662, 0.96687, 0.96587, 0.96598),
        ("2026-11-15T22", 0.96534, 0.96758, 0.96534, 0.96723),
        ("2026-11-16T00", 0.96722, 0.96732, 0.96494, 0.96564),
        ("2026-11-16T02", 0.96567, 0.96685, 0.96534, 0.96578),
    ]
    start = np.array([r[0] for r in rows], dtype="datetime64[ns]")
    bars = {"start": start, "end": start + np.timedelta64(2, "h"),
            **{key: np.array([r[i] for r in rows]) for i, key in enumerate(("open", "high", "low", "close"), 1)}}
    config = {**entry.DEFAULT, "qmr_rejection_ladder": True, "qmr_shoulder_entry": True, "qmr_h2_pivot_order": 1}
    story = {"story": "D", "tap_time": "2026-11-13 14:00", "target": 0.96375}
    px = SimpleNamespace(cfg=config, P=0.0001, bars=lambda tf: bars, piv=lambda tf: [], _ranking_inventory=[])
    confirm = np.datetime64("2026-11-16T03", "ns")
    cutoff = np.datetime64("2026-11-17", "ns")
    prefix = SimpleNamespace(**{**vars(px), "bars": lambda tf: {key: a[:5] for key, a in bars.items()}})
    assert entry._qmr_candidates(prefix, "H2", story, True, confirm, cutoff)[0] == []
    [candidate], _ = entry._qmr_candidates(px, "H2", story, True, confirm, cutoff)
    assert candidate["entry"] == 0.96664
    assert candidate["tf"] == candidate["qm_tf"] == "H2"
    assert candidate["neckline_known_at"] == "2026-11-16 02:00"
    assert candidate["active"] == confirm


def test_reclaimed_h2_does_not_add_confluence(build):
    h2 = {**candidate("H2", 4, 101), "level_known_at": clock(2)}
    result = build([h2, candidate("H4", 4, 101)], [97, 97, 97, 97, 101],
                   timeframe_closes={"H2": [97, 97, 102, 97, 97]})
    assert result["tf"] == "H4"
    assert not result["level_selection"][0]["confluence"]


def test_daily_support_only_counts_while_known_and_unreclaimed(build, monkeypatch):
    monkeypatch.setattr(entry, "_ranked_daily_support", lambda px, sell: [(101, clock(3), clock(5))])
    for hour, expected in [(2, ()), (4, ("D",)), (6, ())]:
        result = build([candidate("H4", hour, 101)], [97] * hour + [101])
        assert result["level_selection"][0]["confluence"] == expected


def test_ranked_pair_omits_forming_and_incomplete_h4_bars():
    import pandas as pd

    index = pd.to_datetime(["2026-11-26 22:00Z", "2026-11-26 23:00Z",
                            "2026-11-27 01:00Z", "2026-11-27 02:00Z",
                            "2026-11-27 03:00Z", "2026-11-27 04:00Z",
                            "2026-11-27 05:00Z", "2026-11-27 06:00Z"])
    h1 = pd.DataFrame(1.0, index=index, columns=["open", "high", "low", "close"])
    ranked = entry._Pair("GBPUSD", h1, {"ranked_entry_selection": True})
    baseline = entry._Pair("GBPUSD", h1, {})
    assert list(ranked.bars("H4")["end"]) == [np.datetime64("2026-11-27T06", "ns")]
    assert len(baseline.bars("H4")["end"]) == 3

