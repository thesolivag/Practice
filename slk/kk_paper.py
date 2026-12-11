"""Release settings for the KK paper rollout."""
import os

PAPER_ONLY = True


def active():
    return PAPER_ONLY and os.environ.get("KK_PAPER_SIGNALS") == "1"


def entry_config(existing):
    return {**existing, "entry_tfs": {**existing["entry_tfs"], "D": ("H4", "H2")},
            "ranked_entry_selection": True, "continuation_break_on_close_line": True,
            "qmr_rejection_ladder": True, "qmr_shoulder_entry": True, "qmr_h2_pivot_order": 1,
            "causal_open_horizon": True, "demo_structural_stop": True,
            "max_stop_pips": float("inf"), "stop_at": "zone", "qmr_entry": "trigger",
            "paper_target_r": 3,
            # 2026-12-11 (trader's correction + paper audit):
            # the entry is the break and retest of a third-candle rejection level of the opposite shape
            # (a sell retests a broken V, a buy a broken A), not a return to the same unbroken level;
            # plus the QM entries: QML = limit at the QM shoulder (third-candle rejection), QMR = price reacts in
            # the QM zone, then a trigger-TF break and its retest
            "break_retest_entries": True, "entry_models": ["continuation", "qmr"],
            "linked_rejection_entries": False, "rejection_candle_break_entries": False,
            # the limit stays at the level until it is retested or the story ends (no 2-hour expiry)
            "paper_order_hours": None, "retest_bars": 100000,
            # no sub-spread stops (paper had 0.5 and 2.3 pips): tighter stops are widened to this
            "min_stop_pips": 5.0,
            # a touch only during the 17:00 New York rollover hour is not a fill
            "skip_rollover_fills": True}


def targets(entry, side, config):
    reward_r = (config or {}).get("paper_target_r")
    if reward_r is None:
        return float(entry["tp1"]), float(entry["tp2"])
    price = float(entry["entry"])
    reward = reward_r * abs(price - float(entry["stop"]))
    target = price - reward if side == "SELL" else price + reward
    return target, target
