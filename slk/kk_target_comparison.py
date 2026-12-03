"""Compare exit targets on the same ranked research orders and H1 fill evidence."""
import argparse
from bisect import bisect_left
from collections import Counter
from pathlib import Path

import pandas as pd

from . import candles, entry, live
from .kk_full_replay import dump, frame, load_pair, read
from .store import fx_closed

ARMS = ("fixed_3r", "local_liquidity", "story_target")


def market_gap(previous, current):
    return any(not fx_closed(pd.Timestamp(t, unit="s", tz="UTC"))
               for t in range(previous + 3600, current, 3600))


def first_fill(rows, order):
    """Resolve the common limit without depending on the tested exit price."""
    sell = order["side"] == "SELL"
    active, price, story_target = (order[name] for name in ("observed_at", "entry", "tp2"))
    previous = active - 3600
    for i, bar in enumerate(rows):
        t, op, high, low = bar[:4]
        if market_gap(previous, t):
            return {"status": "UNKNOWN", "reason": "MISSING_H1_BEFORE_FILL"}
        previous = t
        if t >= active + 7200:
            return {"status": "UNFILLED", "reason": "EXPIRED"}
        touched = high >= price if sell else low <= price
        if touched:
            if (op > price) if sell else (op < price):
                return {"status": "UNKNOWN", "reason": "GAP_THROUGH_LIMIT"}
            return {"status": "FILLED", "bar": i, "fill_at": t}
        if (low <= story_target) if sell else (high >= story_target):
            return {"status": "UNFILLED", "reason": "STORY_TARGET_BEFORE_ENTRY"}
    return {"status": "PENDING", "reason": "DATA_END"}


def evaluate_exit(rows, fill_index, order, target, require_unswept=False):
    if target is None:
        return {"status": "NO_TARGET"}
    sell = order["side"] == "SELL"
    stop, price = order["stop"], order["entry"]

    def target_hit(bar):
        return bar[3] <= target if sell else bar[2] >= target

    def stop_hit(bar):
        return bar[2] >= stop if sell else bar[3] <= stop

    if require_unswept and any(target_hit(bar) for bar in rows[:fill_index]):
        return {"status": "NO_TARGET", "reason": "LOCAL_TARGET_SWEPT_BEFORE_FILL"}
    fill_bar = rows[fill_index]
    if target_hit(fill_bar) or stop_hit(fill_bar):
        return {"status": "UNKNOWN", "reason": "EXIT_TOUCHED_ON_FILL_CANDLE"}
    previous = fill_bar[0]
    for bar in rows[fill_index + 1:]:
        if market_gap(previous, bar[0]):
            return {"status": "UNKNOWN", "reason": "MISSING_H1_AFTER_FILL"}
        previous = bar[0]
        hit_target, hit_stop = target_hit(bar), stop_hit(bar)
        if hit_target and hit_stop:
            return {"status": "UNKNOWN", "reason": "TARGET_AND_STOP_IN_SAME_CANDLE"}
        if hit_target:
            return {"status": "WIN", "r": abs(price - target) / abs(price - stop), "exit_at": bar[0]}
        if hit_stop:
            return {"status": "LOSS", "r": -1.0, "exit_at": bar[0]}
    return {"status": "OPEN"}


def local_target(history, order, cfg):
    now = pd.Timestamp(order["observed_at"], unit="s", tz="UTC")
    prefix = history[(history.index < now) & (history.index >= now - pd.Timedelta(days=90))]
    active = now.tz_convert(None).to_datetime64()
    original = entry.resample
    with candles.market(order["pair"]):
        entry.resample = lambda data, tf: original(live.drop_forming(data, tf, now), tf)
        try:
            options = {**entry.DEFAULT, **cfg, "ranked_entry_selection": True}
            px = entry._Pair(order["pair"], prefix, options)
            plan = {**order, "active": active}
            refreshed = entry._refresh_ranked_tp1(px, plan, order["side"] == "SELL")
        finally:
            entry.resample = original
    source = refreshed.get("tp1_source", "")
    if source in ("H4 unswept swing wick", "D unswept swing wick"):
        return {"price": refreshed["tp1"], "source": source, "known_at": refreshed["tp1_known_at"]}
    return {"price": None}


def compare(source, inputs, out):
    pairs = {}
    for path in sorted(source.rglob("evidence.json")):
        for shard in read(path):
            for order in shard["observations"]["ranked_research"]:
                if not order["permission_passed"]:
                    continue
                key = tuple(order[name] for name in ("observed_at", "story", "side", "entry", "stop", "tp2"))
                pairs.setdefault(shard["pair"], {})[key] = order
    if not pairs:
        raise ValueError("No saved ranked orders")
    cfg = read(inputs / "config.json")["ecfg"]
    results = []
    for pair, keyed in sorted(pairs.items()):
        raw = load_pair(inputs, pair)
        history = frame(raw)
        times = [bar[0] for bar in raw]
        for order in sorted(keyed.values(), key=lambda row: row["observed_at"]):
            rows = raw[bisect_left(times, order["observed_at"]):]
            fill = first_fill(rows, order)
            result = {"order": order, "common_fill": fill}
            if fill["status"] == "FILLED":
                e, s = order["entry"], order["stop"]
                risk = abs(e - s)
                local = local_target(history, order, cfg)
                targets = {"fixed_3r": e - 3 * risk if order["side"] == "SELL" else e + 3 * risk,
                           "local_liquidity": local["price"], "story_target": order["tp2"]}
                result["local_evidence"] = local
                result["exits"] = {name: {"target": target, **evaluate_exit(
                    rows, fill["bar"], order, target, name == "local_liquidity")}
                    for name, target in targets.items()}
            results.append(result)
    fills = [row for row in results if row["common_fill"]["status"] == "FILLED"]
    paired = [row for row in fills if all(
        row["exits"][name]["status"] in ("WIN", "LOSS") for name in ARMS)]
    summary = {"orders": len(results), "common_fill_status": dict(Counter(
        row["common_fill"]["status"] for row in results)), "fully_resolved_common_sample": len(paired),
        "exits": {name: {"counts": dict(Counter(row["exits"][name]["status"] for row in fills)),
                         "gross_resolved_R": sum(row["exits"][name].get("r", 0) for row in fills),
                         "gross_matched_R": sum(row["exits"][name]["r"] for row in paired)}
                  for name in ARMS},
        "scope": ("September, October and November 2026 archived ranked daily-story orders; "
                  "frozen H1 bid candles, two-hour limit expiry, no costs or M1. "
                  "November orders use the earlier ranked candidate configuration. "
                  "The local option uses the nearest standing H4/D swing within the story target "
                  "and at least the frozen TP1 minimum R at approval.")}
    dump(out / "summary.json", summary)
    dump(out / "evidence.json", results)
    print(summary, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("saved"))
    parser.add_argument("--inputs", type=Path, default=Path("inputs"))
    parser.add_argument("--out", type=Path, default=Path("target-comparison"))
    args = parser.parse_args()
    compare(args.source, args.inputs, args.out)
