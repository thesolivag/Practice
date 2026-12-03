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


def first_fill(rows, order, minute_loader=lambda _: []):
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
            if (low <= story_target) if sell else (high >= story_target):
                detailed = minute_loader(t)
                if [int(minute[0]) for minute in detailed] == list(range(t, t + 3600, 60)):
                    for mt, mo, mh, ml, *_ in detailed:
                        hit_entry = mh >= price if sell else ml <= price
                        hit_target = ml <= story_target if sell else mh >= story_target
                        if hit_entry:
                            gap = mo > price if sell else mo < price
                            if hit_target or gap:
                                return {"status": "UNKNOWN", "reason": "AMBIGUOUS_ENTRY_M1"}
                            return {"status": "FILLED", "bar": i, "fill_at": mt}
                        if hit_target:
                            return {"status": "UNFILLED", "reason": "STORY_TARGET_BEFORE_ENTRY_M1"}
                elif detailed:
                    return {"status": "UNKNOWN", "reason": "INCOMPLETE_M1_ENTRY_ORDER"}
            return {"status": "FILLED", "bar": i, "fill_at": t}
        if (low <= story_target) if sell else (high >= story_target):
            return {"status": "UNFILLED", "reason": "STORY_TARGET_BEFORE_ENTRY"}
    return {"status": "PENDING", "reason": "DATA_END"}


def minute_exit(minutes, order, target, filled, require_unswept):
    sell = order["side"] == "SELL"
    price, stop = order["entry"], order["stop"]
    for t, op, high, low, *_ in minutes:
        touches_entry = high >= price if sell else low <= price
        touches_target = low <= target if sell else high >= target
        touches_stop = high >= stop if sell else low <= stop
        if not filled:
            if not touches_entry:
                if require_unswept and touches_target:
                    return {"status": "NO_TARGET", "reason": "LOCAL_TARGET_SWEPT_BEFORE_FILL", "used_m1": True}
                continue
            gap = op > price if sell else op < price
            if gap or touches_stop or touches_target:
                return {"status": "UNKNOWN", "reason": "AMBIGUOUS_FILL_M1", "used_m1": True}
            filled = True
            continue
        if touches_stop and touches_target:
            return {"status": "UNKNOWN", "reason": "AMBIGUOUS_EXIT_M1", "used_m1": True}
        if touches_stop:
            return {"status": "LOSS", "r": -1.0, "exit_at": t, "used_m1": True}
        if touches_target:
            return {"status": "WIN", "r": abs(price - target) / abs(price - stop),
                    "exit_at": t, "used_m1": True}
    return None


def evaluate_exit(rows, fill_index, order, target, require_unswept=False, minute_loader=lambda _: []):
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
    def resolve_minute(hour, filled):
        minutes = minute_loader(hour)
        if [int(bar[0]) for bar in minutes] != list(range(hour, hour + 3600, 60)):
            return None
        return minute_exit(minutes, order, target, filled, require_unswept)

    fill_bar = rows[fill_index]
    if target_hit(fill_bar) or stop_hit(fill_bar):
        resolved = resolve_minute(fill_bar[0], False)
        return resolved or {"status": "UNKNOWN", "reason": "EXIT_TOUCHED_ON_FILL_CANDLE"}
    previous = fill_bar[0]
    for bar in rows[fill_index + 1:]:
        if market_gap(previous, bar[0]):
            return {"status": "UNKNOWN", "reason": "MISSING_H1_AFTER_FILL"}
        previous = bar[0]
        hit_target, hit_stop = target_hit(bar), stop_hit(bar)
        if hit_target and hit_stop:
            resolved = resolve_minute(bar[0], True)
            return resolved or {"status": "UNKNOWN", "reason": "TARGET_AND_STOP_IN_SAME_CANDLE"}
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


def compare(source, inputs, out, client=None):
    minute_cache = {}

    def minutes(pair, hour):
        key = (pair, hour)
        if key not in minute_cache:
            minute_cache[key] = []
            if client and len(minute_cache) <= 60:
                start = pd.Timestamp(hour, unit="s", tz="UTC")
                try:
                    rows = client.trendbar_rows(pair, "M1", start.to_pydatetime(),
                                                (start + pd.Timedelta(hours=1)).to_pydatetime())
                    minute_cache[key] = sorted({int(bar[0]): list(bar[:5]) for bar in rows
                                                if hour <= int(bar[0]) < hour + 3600}.values())
                except Exception:
                    pass
        return minute_cache[key]

    pairs = {}
    for path in sorted(source.rglob("*.json")):
        if path.name == "summary.json":
            continue
        data = read(path)
        shards = data if isinstance(data, list) else [data]
        for shard in shards:
            if "observations" not in shard:
                continue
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
            fill = first_fill(rows, order, lambda hour: minutes(pair, hour))
            result = {"order": order, "common_fill": fill}
            if fill["status"] == "FILLED":
                e, s = order["entry"], order["stop"]
                risk = abs(e - s)
                local = local_target(history, order, cfg)
                targets = {"fixed_3r": e - 3 * risk if order["side"] == "SELL" else e + 3 * risk,
                           "local_liquidity": local["price"], "story_target": order["tp2"]}
                result["local_evidence"] = local
                result["exits"] = {name: {"target": target, **evaluate_exit(
                    rows, fill["bar"], order, target, name == "local_liquidity",
                    lambda hour: minutes(pair, hour))}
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
        "minute_hours_requested": len(minute_cache) if client else 0,
        "minute_hours_complete": sum(len(rows) == 60 for rows in minute_cache.values()),
        "months": sorted({str(pd.Timestamp(row["order"]["observed_at"], unit="s", tz="UTC"))[:7] for row in results}),
        "scope": ("Archived ranked daily-story orders; frozen H1 bid candles and optional complete cTrader M1 to resolve ambiguous exits. "
                  "Two-hour limit expiry, no trading costs. Orders from older studies retain their original candidate settings. "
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
    parser.add_argument("--m1", action="store_true")
    args = parser.parse_args()
    if args.m1:
        from ctrader.client import CTraderClient
        from contextlib import ExitStack

        with ExitStack() as stack:
            try:
                client = stack.enter_context(CTraderClient(env="demo"))
            except Exception:
                client = None
                print("M1 unavailable; ambiguous exits will remain unknown", flush=True)
            compare(args.source, args.inputs, args.out, client=client)
    else:
        compare(args.source, args.inputs, args.out)
