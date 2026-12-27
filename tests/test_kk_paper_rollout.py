from types import SimpleNamespace

import numpy as np

from slk import demo_execution, entry, kk_paper, live


def test_unconfigured_demo_worker_never_sends_orders(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("paper rollout reached demo database or broker")

    monkeypatch.setattr(demo_execution, "account_routes", lambda: {})
    monkeypatch.setattr(demo_execution.db, "execute", fail)
    monkeypatch.setattr(demo_execution, "CTraderClient", fail)
    demo_execution.run(enable=True)


def test_rollout_keeps_daily_ladder_and_uses_one_fixed_target():
    options = kk_paper.entry_config({"entry_tfs": {"D": ("H4", "H2", "H1"), "W": ("D", "H4")}})
    assert options["entry_tfs"] == {"D": ("H4", "H2"), "W": ("D", "H4")}
    assert kk_paper.targets({"entry": 100, "stop": 102}, "SELL", options) == (94, 94)
    assert kk_paper.targets({"entry": 100, "stop": 98}, "BUY", options) == (106, 106)


def test_order_stays_until_retest_or_story_end():
    start = np.datetime64("2026-11-30T00:00")
    closed = np.datetime64("2026-11-30T04:00")
    approved = np.datetime64("2026-11-30T06:00")
    bars = {"close": np.array([99.0]), "start": np.array([start]), "end": np.array([closed])}
    px = SimpleNamespace(bars=lambda tf: bars, P=.01, piv=lambda tf: (),
                         cfg={**entry.DEFAULT, **kk_paper.entry_config({"entry_tfs": entry.ENTRY_TFS})})
    order = entry._setup(px, "H4", {"target": 95}, True, 100, 101, 0, approved, {}, {})
    assert order["active"] == approved
    assert order["expires"] > np.datetime64("2200-01-01")  # no 2-hour window: the story end cuts it


def test_paper_widens_sub_spread_stops():
    start = np.datetime64("2026-11-30T00:00")
    bars = {"close": np.array([99.0]), "start": np.array([start]), "end": np.array([start + np.timedelta64(4, "h")])}
    px = SimpleNamespace(bars=lambda tf: bars, P=.0001, piv=lambda tf: (),
                         cfg={**entry.DEFAULT, **kk_paper.entry_config({"entry_tfs": entry.ENTRY_TFS})})
    order = entry._setup(px, "H4", {"target": 2.42}, False, 2.4029, 2.40267, 0, start, {}, {})  # 2.3-pip stop
    assert order["stop_pips"] == 5.0 and abs(order["stop"] - 2.4024) < 1e-9


def test_expiry_only_cancels_pending_paper_entries():
    created = "2026-11-30 06:00:00"
    pending = {"created_at": created, "status": "PENDING"}
    filled = {**pending, "status": "TRIGGERED"}
    assert live.cancel_entries([pending, filled], {}, now="2026-11-30 08:00", max_pending_hours=2) == [
        (pending, {"status": "CANCELLED"})
    ]


def test_paper_trades_break_retest_qml_and_qmr():
    options = kk_paper.entry_config({"entry_tfs": entry.ENTRY_TFS})
    assert options["break_retest_entries"] and options["entry_models"] == ["continuation", "qmr"]
    assert options["qmr_shoulder_entry"] and options["qmr_entry"] == "trigger"  # QML (shoulder) + QMR (trigger)
