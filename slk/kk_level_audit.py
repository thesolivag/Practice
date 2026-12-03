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


def scan_levels(bars, tf, sell, start, at, cfg, pip, pivot_order):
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
