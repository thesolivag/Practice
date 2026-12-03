"""Check target choice for the two marked December GBPCAD entry levels."""
from pathlib import Path

import pandas as pd

from . import candles, entry, live
from .kk_full_replay import dump, frame, read

PAIR = "GBPCAD"
SETUPS = (
    ("2026-11-27 18:00", 1.86679, 1.86866),
    ("2026-11-30 00:00", 1.86679, 1.86866),
    ("2026-12-01 08:00", 1.86379, 1.86612),
    ("2026-12-01 15:00", 1.86379, 1.86612),
)


def main():
    h = frame(read(Path("december") / f"{PAIR}.json"))
    rows = []
    with candles.market(PAIR):
        for stamp, price, stop in SETUPS:
            now = pd.Timestamp(stamp, tz="UTC")
            prefix = h[h.index < now]
            active = now.tz_convert(None).to_datetime64()
            # Zero isolates price-side target selection without assuming a story target.
            order = {"active": active, "entry": price, "stop": stop, "tp2": 0.0,
                     "tp1": price - 3 * (stop - price)}
            result = {}
            for name, prefer in (("nearest", False), ("daily_first", True)):
                cfg = {**entry.DEFAULT, "ranked_entry_selection": True,
                       "prefer_daily_liquidity_target": prefer}
                px = entry._Pair(PAIR, prefix, cfg)
                target = entry._refresh_ranked_tp1(px, order, True)
                result[name] = {k: target[k] for k in (
                    "tp1", "R_tp1", "tp1_known_at", "tp1_source") if k in target}
            after = h[h.index >= now]
            limit_touch = after[after.high >= price]
            first = limit_touch.index[0] if len(limit_touch) else None
            post_limit = after[after.index >= first] if first is not None else after.iloc[:0]
            stops = post_limit[post_limit.high >= stop]
            rows.append({"checkpoint_utc": stamp, "entry": price, "stop": stop, **result,
                         "first_later_bid_entry_touch_utc": first,
                         "bid_touch_inside_2h": bool(first is not None and first < now + pd.Timedelta(hours=2)),
                         "first_bid_stop_touch_after_entry_utc": stops.index[0] if len(stops) else None})
    first_touch = h[(h.index >= pd.Timestamp("2026-11-25 18:00", tz="UTC")) & (h.low <= 1.85676)]
    dump("shared-target/evidence.json", {"checkpoint_type": "hypothetical before possible entry touch",
        "scope": "Target-only comparison using broker bid candles; chart approval and actual fills unverified.",
        "checkpoints": rows, "first_source_level_touch_utc": first_touch.index[0]})
    assert abs(rows[0]["daily_first"]["tp1"] - 1.85676) > 1e-8
    assert abs(rows[1]["nearest"]["tp1"] - 1.86230) < 1e-8
    assert all(abs(row["daily_first"]["tp1"] - 1.85676) < 1e-8 for row in rows[1:3])
    assert abs(rows[3]["daily_first"]["tp1"] - 1.85676) > 1e-8
    assert first_touch.index[0] == pd.Timestamp("2026-12-01 14:00", tz="UTC")


if __name__ == "__main__":
    main()
