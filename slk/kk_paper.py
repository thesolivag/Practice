"""Release settings for the KK paper rollout."""
import os

PAPER_ONLY = True


def active():
    return PAPER_ONLY and os.environ.get("KK_PAPER_SIGNALS") == "1"


def entry_config(existing):
    return {**existing, "entry_tfs": {**existing["entry_tfs"], "D": ("H4", "H2")},
            "ranked_entry_selection": True, "linked_rejection_entries": True,
            "rejection_candle_break_entries": True, "continuation_break_on_close_line": True,
            "qmr_rejection_ladder": True, "qmr_shoulder_entry": True, "qmr_h2_pivot_order": 1,
            "causal_open_horizon": True, "demo_structural_stop": True,
            "max_stop_pips": float("inf"), "stop_at": "zone", "qmr_entry": "trigger",
            "paper_order_hours": 2, "paper_target_r": 3}


def targets(entry, side, config):
    reward_r = (config or {}).get("paper_target_r")
    if reward_r is None:
        return float(entry["tp1"]), float(entry["tp2"])
    price = float(entry["entry"])
    reward = reward_r * abs(price - float(entry["stop"]))
    target = price - reward if side == "SELL" else price + reward
    return target, target
