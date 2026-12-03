"""Small matched legacy/ranked replay on the completed frozen study inputs."""
import argparse
import os
from collections import Counter
from pathlib import Path

import pandas as pd

from . import candles, entry, live
from .kk_full_replay import dump, frame, load_pair, outcome, read


PAIRS = ("AUDCAD", "CADJPY", "CHFJPY", "EURNZD", "EURUSD", "GBPUSD", "NZDCHF")
PERIOD = os.environ.get("KK_REPLAY_PERIOD")
START = pd.Timestamp(PERIOD + "-01" if PERIOD else "2026-11-09", tz="UTC")
END = START + pd.offsets.MonthBegin(1) if PERIOD else pd.Timestamp("2026-11-29", tz="UTC")
ARMS = {
    "legacy": {},
    "ranked_research": {
        "ranked_entry_selection": True,
        "linked_rejection_entries": True,
        "continuation_break_on_close_line": True,
        "qmr_rejection_ladder": True,
        "qmr_shoulder_entry": True,
        "qmr_h2_pivot_order": 1,
        "rejection_candle_break_entries": PERIOD is not None,
    },
}
KEY_FIELDS = ("story", "tap_time", "confirm_time", "side", "tf", "model", "entry", "stop", "created_time")
DETAIL_FIELDS = (*KEY_FIELDS, "pair", "tp1", "tp2", "parent_entry", "confirmation_tf", "confirmation_model",
                 "level_kind", "qm_tf", "neckline_known_at", "rejection_closed_at")


def to_observation(plan, now, allowed, permission_reason):
    """A historical scanner row never becomes a newly observed order."""
    if plan["status"] != "PENDING":
        return None
    created = pd.Timestamp(plan["created_time"], tz="UTC")
    if created < START or created > now:
        return None
    return {**{field: plan[field] for field in DETAIL_FIELDS if field in plan},
            "observed_at": int(now.timestamp()), "permission_passed": allowed,
            "permission_reason": permission_reason}


def resolve_order(rows, row):
    """Cancel if the story target trades before any entry touch."""
    sell = row["side"] == "SELL"
    for index, bar in enumerate(rows):
        if bar[0] >= row["observed_at"] + 7200:
            break
        if (bar[2] >= row["entry"]) if sell else (bar[3] <= row["entry"]):
            break  # The common outcome model determines fill and same-bar ambiguity.
        if (bar[3] <= row["tp2"]) if sell else (bar[2] >= row["tp2"]):
            prefix_result = outcome(rows[:index + 1], row, row["tp2"], lambda _: [])
            if prefix_result["status"] == "UNKNOWN":
                return prefix_result
            return {"status": "UNFILLED", "reason": "STORY_TARGET_BEFORE_ENTRY"}
    return outcome(rows, row, row["tp2"], lambda _: [])


def replay(inputs, out, pair):
    config = read(inputs / "config.json")
    if "D" not in config["stories"]:
        raise ValueError("The frozen settings must enable the daily story")
    raw = load_pair(inputs, pair)
    if raw is None:
        raise ValueError(f"Missing frozen history for {pair}")
    h1 = frame(raw)
    initial = START - pd.Timedelta(days=live.HISTORY_DAYS - 4)
    if h1.index[0] > initial or h1.index[-1] < END - pd.Timedelta(days=3):
        raise ValueError(f"Incomplete frozen window for {pair}")
    hours = pd.Timedelta(hours=1)
    clocks = h1.index + hours
    clocks = clocks[(clocks >= START) & (clocks < END)]
    cfg = config["cfg"]
    variants = {name: {**config["ecfg"], "max_stop_pips": float("inf"), "causal_open_horizon": True,
                       **options} for name, options in ARMS.items()}
    scanners = {name: Counter() for name in ARMS}
    bias_counts = Counter()
    memo = {}
    observations = {name: {} for name in ARMS}
    original_resample = entry.resample
    with candles.market(pair):
        for now in clocks:
            prefix = h1[(h1.index < now) & (h1.index >= now - pd.Timedelta(days=live.HISTORY_DAYS))]
            biases = live.pair_state(pair, prefix, now, live.state_stories(config["stories"], cfg), cfg, memo)
            daily = [bias for bias in biases if bias["story"] == "D" and bias["status"] == "CONFIRMED"
                     and bias.get("_story")]
            if not daily:
                bias_counts["no_confirmed_daily_story"] += 1
                continue
            bias_counts["confirmed_daily_story"] += 1
            for bias in daily:
                reason = str(bias.get("no_trade_reason") or "NO_TRADE") if bias.get("no_trade") else None
                bias_counts[reason or "permitted_daily_story"] += 1
            entry.resample = lambda data, tf: original_resample(live.drop_forming(data, tf, now), tf)
            try:
                for name, options in variants.items():
                    plans = entry.find_entries(pair, prefix, [bias["_story"] for bias in daily],
                                               cfg=options, story_cfg=cfg, sim=False)
                    for bias, plan in zip(daily, plans, strict=True):
                        scanners[name][plan["status"]] += 1
                        allowed = not bias.get("no_trade")
                        reason = None if allowed else str(bias.get("no_trade_reason") or "NO_TRADE")
                        row = to_observation(plan, now, allowed, reason)
                        if row is None:
                            continue
                        key = tuple(row.get(field) for field in KEY_FIELDS)
                        # A still-pending setup denied at an earlier clock can become permissible
                        # at a later clock. A recorded order keeps its first observable time.
                        previous = observations[name].get(key)
                        if previous is None or (allowed and not previous["permission_passed"]):
                            if previous is not None:
                                row["first_denied_at"] = previous["observed_at"]
                                row["first_denied_reason"] = previous["permission_reason"]
                            observations[name][key] = row
            finally:
                entry.resample = original_resample
    armed = {}
    for name, rows in observations.items():
        resolved = []
        for row in rows.values():
            if row["permission_passed"]:
                pos = int(h1.index.searchsorted(pd.Timestamp(row["observed_at"], unit="s", tz="UTC")))
                result = resolve_order(raw[pos:], row)
            else:
                result = {"status": "BLOCKED"}
            resolved.append({**row, **result})
        armed[name] = resolved
    dump(out / f"{pair}.json", {"pair": pair, "clocks": len(clocks), "bias_clocks": bias_counts,
                               "scanner_rows": scanners, "observations": armed})


def summarize(source, out):
    evidence = [read(path) for path in sorted(source.rglob("*.json")) if path.stem in PAIRS]
    if sorted(item["pair"] for item in evidence) != sorted(PAIRS):
        raise ValueError("Incomplete comparative replay")
    summary = []
    for name in ARMS:
        for pair, subset in [(item["pair"], [item]) for item in evidence] + [("ALL", evidence)]:
            rows = [row for item in subset for row in item["observations"][name]]
            counts = Counter(row["status"] for row in rows)
            closed = counts["WIN"] + counts["LOSS"]
            summary.append({"arm": name, "pair": pair, "pending_setups": len(rows),
                            "ever_denied": counts["BLOCKED"] + sum("first_denied_at" in row for row in rows),
                            "orders": len(rows) - counts["BLOCKED"],
                            "recorded_fills": sum(row.get("fill_at") is not None for row in rows),
                            "wins": counts["WIN"], "losses": counts["LOSS"], "unknown": counts["UNKNOWN"],
                            "open": counts["OPEN"], "unfilled": counts["UNFILLED"],
                            "still_pending_at_data_end": counts["UNFILLED_END"],
                            "resolved_win_rate": counts["WIN"] / closed if closed else None,
                            "gross_R": sum(row.get("r", 0.0) for row in rows)})
    assumptions = [
        "Daily-story entries only. Both arms use the frozen direction and NO_TRADE settings. The ranked arm"
        " includes H4/H2 ranking, one-bar H2 QMR pivots, shoulder carry-forward, close-line breaks and linked rejection discovery.",
        "The historical holdout also enables trading a standing close pivot broken by the rejection candle. This is a research option.",
        "A pending configuration is counted once per story and structural order signature. Scanner status counts"
        " describe observed evaluation rows. A confirmed raw pattern with no daily story is outside this scan.",
        "The common execution model starts a two-hour limit window at the first observed, permitted PENDING"
        " decision. The underlying scanner still uses its own historical visibility and pending timers.",
        "No M1 data or broker credentials. Ambiguous H1 observations are UNKNOWN. Results use the story TP2"
        " and are gross, with overlapping independent observations and no commissions, spread or compounding.",
        "Orders are canceled on a target-only bar before entry. Same-bar target and entry touches remain"
        " unknown without minute evidence. Other story re-evaluation during the two-hour window is outside this comparison.",
        "The frozen price export ends before the Nov 30 GBPUSD and Dec 1 CHFJPY chart retests."
        " Those cases require the separate focused validation runs.",
    ]
    dump(out / "summary.json", {"scope": [str(START), str(END)], "pairs": PAIRS, "assumptions": assumptions,
                               "summary": summary})
    dump(out / "evidence.json", evidence)
    print([row for row in summary if row["pair"] == "ALL"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("replay", "report"))
    parser.add_argument("--pair", choices=PAIRS)
    parser.add_argument("--inputs", type=Path, default=Path("inputs"))
    parser.add_argument("--source", type=Path, default=Path("replays"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.stage == "replay":
        if args.pair is None:
            parser.error("--pair is required for replay")
        replay(args.inputs, args.out, args.pair)
    else:
        summarize(args.source, args.out)

