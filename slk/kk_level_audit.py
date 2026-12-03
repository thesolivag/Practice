"""Research-only candidate inventory for a selected directional breakout."""
from dataclasses import dataclass

import numpy as np

from . import entry


@dataclass(frozen=True)
class Level:
    tf: str
    kind: str
    price: float
    known_at: np.datetime64
    third_candle_rejection: bool
    structural_stop: float
    supporting_timeframes: tuple = ()
    reclaimed_at: np.datetime64 | None = None


def linked_rejection_breaks(bars, sell, tolerance, pivot_order):
    """Research hypothesis: a rejection candle's close can form its own break level.

    The original rejected line and the later broken pivot remain distinct.
    Yield only the first strict close through each confirmed pivot.
    """
    rejection_pivots = {int(first) + 2: int(first)
                        for first in entry._third_candle_rejections(bars, sell, tolerance)}
    closes = bars["close"]
    direction = "L" if sell else "H"
    for pivot, kind, level, known in entry.pivots(closes, pivot_order):
        if kind != direction or pivot not in rejection_pivots:
            continue
        broken = closes[known + 1:] < level if sell else closes[known + 1:] > level
        bars_after = np.flatnonzero(broken)
        if len(bars_after):
            yield rejection_pivots[pivot], pivot, known + int(bars_after[0]) + 1


def rejection_candle_breaks(bars, sell, tolerance, pivot_order):
    """Test a separate hypothesis: the rejecting candle breaks an older standing close pivot."""
    closes = bars["close"]
    kind = "L" if sell else "H"
    pivots = entry.pivots(closes, pivot_order)
    for first in entry._third_candle_rejections(bars, sell, tolerance):
        j = int(first) + 2
        for pivot, direction, price, known in reversed(pivots):
            if direction != kind or known >= j:
                continue
            earlier = closes[known + 1:j]
            crossed = closes[j] < price if sell else closes[j] > price
            already_broken = np.any(earlier < price) if sell else np.any(earlier > price)
            if crossed and not already_broken:
                yield int(first), pivot, j
                break


def scan_levels(bars, tf, sell, start, at, cfg, pip, pivot_order, *, allow_linked_rejection=False):
    """Find broken close pivots and QMs using only closed bars through at."""
    B = {key: values[bars["end"] <= at] for key, values in bars.items()}
    closes = B["close"]
    pivots = entry.pivots(closes, pivot_order)
    rejected = set(entry._third_candle_rejections(B, sell, cfg["tap_tol_pips"] * pip))
    wick = "high" if sell else "low"
    direction = "L" if sell else "H"
    levels = []

    def record(kind, price, known, rejection, stop):
        crossed_back = closes[known + 1:] > price if sell else closes[known + 1:] < price
        invalidations = np.flatnonzero(crossed_back)
        reclaimed = B["end"][known + 1 + invalidations[0]] if len(invalidations) else None
        return Level(tf, kind, float(price), B["end"][known], rejection, float(stop),
                     reclaimed_at=reclaimed)

    for i, kind, price, known in pivots:
        if kind != direction or known >= len(closes):
            continue
        crossed = closes[known + 1:] < price if sell else closes[known + 1:] > price
        hits = np.flatnonzero(crossed)
        if not len(hits):
            continue
        j = known + 1 + int(hits[0])
        if B["end"][j] >= start:
            levels.append(record("breakout", price, j, i in rejected and i + 2 < j, B[wick][j]))
    for pattern in entry.patterns(B, sell, cfg, pip):
        j = pattern["bo"]
        if B["end"][j] >= start:
            stop, _ = entry._stop(pattern, sell, cfg, pip)
            levels.append(record("breakout", pattern["line"], j, True, stop))
    if allow_linked_rejection:
        for _, pivot, j in linked_rejection_breaks(B, sell, cfg["tap_tol_pips"] * pip, pivot_order):
            if B["end"][j] >= start:
                levels.append(record("linked_breakout", closes[pivot], j, True, B[wick][j]))
    completed_lines = {level.price for level in levels if level.third_candle_rejection}
    for i in sorted(rejected):
        j = i + 2
        if B["end"][j] >= start and float(closes[i]) not in completed_lines:
            levels.append(record("unconfirmed_rejection", closes[i], j, True, B[wick][j]))
    for qm in entry.qm_structures(B, pivots, sell, cfg["qmr_max_bars"]):
        j, i = qm["brk"], qm["shoulder_i"]
        known = entry.qm_known(qm, pivot_order)
        if known < len(closes) and B["end"][known] >= start:
            levels.append(record("qmr", qm["shoulder"], known, i in rejected and i + 2 < j, B[wick][j]))
    return levels


def rank_levels(levels, sell, market_close, target, min_reward_risk):
    """Order usable H4 levels first; use H2 only if H4 lacked a qualifying rejection."""
    levels = list(levels)
    eligible = []
    reasons = []
    def reclaimed(level):
        return level.reclaimed_at is not None or (market_close > level.price if sell else market_close < level.price)

    preferred_tf = next((tf for tf in ("H4", "H2") if any(
        level.tf == tf and level.kind != "unconfirmed_rejection" and level.third_candle_rejection
        and not reclaimed(level) for level in levels)), None)
    for level in levels:
        risk = level.structural_stop - level.price if sell else level.price - level.structural_stop
        reward = level.price - target if sell else target - level.price
        if reclaimed(level):
            reason = "level reclaimed by the decision close"
        elif level.kind == "unconfirmed_rejection":
            reason = "rejection identified, but no qualifying breakout"
        elif not level.third_candle_rejection:
            reason = "third-candle rejection not identified"
        elif level.tf != preferred_tf:
            reason = f"{preferred_tf} third-candle rejection takes priority"
        elif risk <= 0 or reward <= 0 or reward / risk < min_reward_risk:
            reason = "structural stop or target does not satisfy minimum R"
        else:
            eligible.append(level)
            continue
        reasons.append((level, reason))
    eligible.sort(key=lambda level: (
        len(set(level.supporting_timeframes)), level.kind == "qmr", level.known_at,
    ), reverse=True)
    return eligible, reasons

def scl_candidates(px, tf, story, sell, t_bo, t_conf, t_end):
    """Adapt the linked-rejection hypothesis to the opt-in research scanner."""
    if tf != "H4":
        return [], {}
    bars = px.bars(tf)
    cfg = px.cfg
    out, why = [], {"wide_stop": 0, "no_room": 0}
    tolerance = cfg["tap_tol_pips"] * px.P
    sequences = [(first, pivot, j, "linked_rejection_breakout")
                 for first, pivot, j in linked_rejection_breaks(bars, sell, tolerance, cfg["pivot"])]
    if cfg.get("rejection_candle_break_entries", False):
        sequences.extend((first, pivot, j, "rejection_candle_breakout")
                         for first, pivot, j in rejection_candle_breaks(bars, sell, tolerance, cfg["pivot"]))
    for first, pivot, j, kind in sequences:
        close_at = bars["end"][j]
        active = max(t_conf, close_at)
        if close_at < t_bo or active >= t_end:
            continue
        if cfg.get("candidate_active_at") is not None and active != cfg["candidate_active_at"]:
            continue
        level = float(bars["close"][pivot])
        buffer = cfg["stop_buffer_pips"] * px.P
        stop = float(bars["high"][j] + buffer if sell else bars["low"][j] - buffer)
        candidate = entry._setup(px, tf, story, sell, level, stop, j, t_conf, why, {
            "model": "continuation", "level_kind": kind,
            "stop_at": "breakout_wick", "c1_time": entry._s(bars["start"][first]),
            "rejection_line": float(bars["close"][first]),
            "rejection_closed_at": entry._s(bars["end"][first + 2]),
            "level_break_closed_at": entry._s(close_at),
        })
        if candidate and candidate["active"] < candidate["expires"]:
            out.append(candidate)
    return out, why
