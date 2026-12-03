"""Verify the EURNZD rejection-candle hypothesis against frozen broker candles."""
from pathlib import Path

import pandas as pd

from . import candles, entry, live
from .kk_full_replay import dump, frame, load_pair, read


def main():
    root = Path("inputs")
    pair = "EURNZD"
    history = frame(load_pair(root, pair))
    frozen = read(root / "config.json")
    shared = {**frozen["ecfg"], "max_stop_pips": float("inf"), "causal_open_horizon": True,
              "ranked_entry_selection": True, "linked_rejection_entries": True,
              "qmr_h2_pivot_order": 1, "continuation_break_on_close_line": True,
              "qmr_rejection_ladder": True, "qmr_shoulder_entry": True}
    bias_config = frozen["cfg"]
    resample = entry.resample
    evidence = []
    times = pd.date_range("2026-11-18 22:00", "2026-11-19 01:00", freq="h", tz="UTC")
    with candles.market(pair):
        for now in times:
            prefix = history[(history.index < now)
                             & (history.index >= now - pd.Timedelta(days=live.HISTORY_DAYS))]
            bias = live.pair_state(pair, prefix, now, live.state_stories(frozen["stories"], bias_config),
                                   bias_config)
            eligible = [row["_story"] for row in bias if row["story"] == "D"
                        and row["status"] == "CONFIRMED" and not row.get("no_trade") and row.get("_story")]
            entry.resample = lambda data, tf: resample(live.drop_forming(data, tf, now), tf)
            try:
                options = {
                    "prior_ranked": {},
                    "candidate_rule": {"rejection_candle_break_entries": True},
                    "target_refresh": {"rejection_candle_break_entries": True, "refresh_ranked_tp1": True},
                }
                variants = {name: entry.find_entries(pair, prefix, eligible, {**shared, **flags},
                                                     bias_config, sim=False)
                            for name, flags in options.items()}
            finally:
                entry.resample = resample
            evidence.append({"decision_utc": now, "variants": variants})
    dump("eurnzd-acceptance/evidence.json", evidence)
    first = evidence[0]["variants"]["candidate_rule"]
    last = evidence[-1]["variants"]["candidate_rule"]
    assert any(row["status"] == "PENDING" and abs(row["entry"] - 1.99932) < 1e-8 for row in first)
    assert any(row["status"] == "TRIGGERED" and row["fill_time"] == "2026-11-18 23:00"
               and row["level_kind"] == "rejection_candle_breakout" for row in last)
    refreshed = next(row for row in evidence[0]["variants"]["target_refresh"] if row["status"] == "PENDING")
    assert abs(refreshed["tp1"] - 1.99379) < 1e-8 and abs(refreshed["tp2"] - 1.98585) < 1e-8
    assert refreshed["tp1_known_at"] == "2026-11-18 22:00"


if __name__ == "__main__":
    main()
