"""Replay chart acceptance cases using closed candles and read-only broker history."""
from pathlib import Path
import os

import numpy as np
import pandas as pd

from . import candles, entry, kk_level_audit, live
from .kk_full_replay import dump, frame


PAIR = os.environ.get("KK_REPLAY_PAIR", "CHFJPY")
START = pd.Timestamp("2026-11-24", tz="UTC")
END = pd.Timestamp("2026-12-02 09:00", tz="UTC")
FILL = pd.Timestamp("2026-12-02 05:00", tz="UTC")
CHART_ENTRY = 190.586
CHART_STOP = 190.818
if PAIR == "GBPUSD":
    FILL = pd.Timestamp("2026-11-30 13:00", tz="UTC")
    CHART_ENTRY = 1.31024
    CHART_STOP = 1.31212
elif PAIR == "AUDCAD":
    START = pd.Timestamp("2026-11-13 12:00", tz="UTC")
    END = pd.Timestamp("2026-11-16 11:00", tz="UTC")
    FILL = pd.Timestamp("2026-11-16 02:00", tz="UTC")
    CHART_ENTRY = .96666
    CHART_STOP = .96762


def inspect_h4(px, start, now):
    bars = px.bars("H4")
    floor = start.tz_convert(None).to_datetime64()

    def stamp(value):
        return str(pd.Timestamp(value))

    def candle(index):
        return {"start": stamp(bars["start"][index]), "end": stamp(bars["end"][index]),
                **{key: float(bars[key][index]) for key in ("open", "high", "low", "close")}}

    tolerance = px.cfg["tap_tol_pips"] * px.P
    rejections = [{"first": candle(i), "second": candle(i + 1), "third": candle(i + 2)}
                  for i in entry._third_candle_rejections(bars, True, tolerance)
                  if bars["end"][i + 2] >= floor]
    patterns = [{"first": candle(p["c1"]), "break": candle(p["bo"]), "entry": p["line"]}
                for p in px.pats("H4", True) if bars["end"][p["bo"]] >= floor]
    qms = [{"shoulder": candle(q["shoulder_i"]), "neck": candle(q["neck_i"]),
            "head": candle(q["head_i"]), "break": candle(q["brk"]),
            "known": stamp(bars["end"][known])}
           for q in px.qms("H4", True)
           if (known := entry.qm_known(q, px.cfg["pivot"])) < len(bars["end"]) and bars["end"][known] >= floor]
    return {"as_of": now, "tolerance": tolerance,
            "candles": [candle(i) for i in np.flatnonzero(bars["end"] >= floor)],
            "rejections": rejections, "continuation_breaks": patterns, "confirmed_qms": qms}


def chart_entry_audit(history, evidence):
    """Show when the chart entry was first eligible and what the following H1 bars prove."""
    plans = {}
    variants = {"carry_h4_shoulder", "carry_h4_shoulder_h1_enabled", "ranked"}
    pip = .01 if PAIR == "CHFJPY" else .0001
    for clock in evidence:
        for name, scan in clock["comparison"].items():
            if name not in variants:
                continue
            for plan in scan["approved_scanner_rows"]:
                if abs(plan.get("entry", 0) - CHART_ENTRY) > pip * .3 + 1e-9:
                    continue
                key = (name, plan["story"], plan["tap_time"], plan["created_time"])
                state = plans.setdefault(key, {"first_observed_utc": clock["at"], "plan": plan,
                                              "last_scanner_status": plan["status"]})
                state["last_scanner_status"] = plan["status"]
                if plan["status"] == "TRIGGERED":
                    state["scanner_fill_candle_utc"] = plan["fill_time"]
    for state in plans.values():
        decision = pd.Timestamp(state["plan"]["created_time"], tz="UTC")
        enrolled = max(decision, state["first_observed_utc"])
        retest = history[history.index >= enrolled]
        reached = retest[retest.high >= state["plan"]["entry"]]
        state["first_subsequent_h1_touch"] = ({"open_utc": reached.index[0], **reached.iloc[0].to_dict()}
                                              if not reached.empty else None)
        state["touched_within_two_hour_expiry"] = bool(
            not reached.empty and reached.index[0] < enrolled + pd.Timedelta(hours=2))
        state["chart_stop_difference_pips"] = round((state["plan"]["stop"] - CHART_STOP) / pip, 2)
    return [{"variant": key[0], **state} for key, state in plans.items()]


def main():
    from ctrader.client import CTraderClient

    warmup = START - pd.Timedelta(days=live.HISTORY_DAYS + 4)
    with CTraderClient(env="demo") as client:
        rows = client.trendbar_rows(PAIR, "H1", warmup.to_pydatetime(), END.to_pydatetime())
    history = frame(sorted({int(row[0]): row for row in rows}.values(), key=lambda row: row[0]))
    replay(history, warmup)


def replay(history, warmup):
    if FILL not in history.index or history.index[0] > warmup + pd.Timedelta(days=4):
        raise ValueError(f"{PAIR} history missing the reference candle or bias warmup")
    cfg, ecfg, settings = live.build_cfg({"demo_execution_enabled": "on"})
    ecfg.update(causal_open_horizon=True, enumerate_qm_triggers=True)
    resample = entry.resample
    evidence = []
    gbpusd = PAIR == "GBPUSD"
    audcad = PAIR == "AUDCAD"
    ranked = {"ranked_entry_selection": True, "linked_rejection_entries": True,
              "continuation_break_on_close_line": True, "qmr_rejection_ladder": True,
              "qmr_shoulder_entry": True}
    if audcad:
        ranked["qmr_h2_pivot_order"] = 1
    memo = {}
    with candles.market(PAIR):
        for now in history.index + pd.Timedelta(hours=1):
            if not START <= now <= END:
                continue
            prefix = history[(history.index >= now - pd.Timedelta(days=live.HISTORY_DAYS))
                             & (history.index < now)]
            biases = live.pair_state(PAIR, prefix, now, live.state_stories(settings["stories"], cfg), cfg, memo)
            same_side = [b for b in biases if b["story"] in ("D", "W") and b["side"] == "SELL"
                         and b["status"] == "CONFIRMED"]
            eligible = [b["_story"] for b in same_side if not b.get("no_trade") and b.get("_story")]
            entry.resample = lambda data, tf: resample(live.drop_forming(data, tf, now), tf)
            try:
                traces = {}
                variants = (
                    ("baseline_defaults", {}),
                    ("baseline_h1_enabled", {"entry_tfs": {**ecfg["entry_tfs"], "D": ("H4", "H2", "H1")}}),
                    ("h4_then_h2", {"entry_tfs": {**ecfg["entry_tfs"], "D": ("H4", "H2")},
                                     "qmr_rejection_ladder": True}),
                    ("carry_h4_shoulder", {"entry_tfs": {**ecfg["entry_tfs"], "D": ("H4", "H2")},
                                           "qmr_rejection_ladder": True, "qmr_shoulder_entry": True}),
                    ("carry_h4_shoulder_h1_enabled", {"entry_tfs": {**ecfg["entry_tfs"], "D": ("H4", "H2", "H1")},
                                                      "qmr_rejection_ladder": True, "qmr_shoulder_entry": True}),
                )
                if gbpusd:
                    variants = (("baseline_defaults", {}), ("close_line", {
                        "continuation_break_on_close_line": True,
                        "qmr_rejection_ladder": True, "qmr_shoulder_entry": True,
                    }))
                if audcad:
                    variants = (("baseline_defaults", {}),)
                variants = (*variants, ("ranked", ranked))
                for label, options in variants:
                    params = {**ecfg, **options, "entry_models": ("continuation", "qmr") if gbpusd or audcad else ("qmr",)}
                    plans = entry.find_entries(PAIR, prefix, eligible, params, cfg, sim=False)
                    stamp = now.tz_convert(None).to_datetime64()
                    raw_cfg = {**entry.DEFAULT, **params, "candidate_active_at": stamp, "min_rr_tp2": 0.0}
                    px = entry._Pair(PAIR, prefix, raw_cfg)
                    # An observed low supplies a diagnostic bound only. Actual permission and stops
                    # are evaluated independently against the causal stories above.
                    origin = px.h1["start"][0]
                    raw_story = {"story": "D", "tap_time": str(origin), "target": float(prefix.low.min())}
                    detections = []
                    for tf in params["entry_tfs"]["D"]:
                        horizon = np.datetime64("2262-01-01", "ns")
                        if audcad and label == "ranked" and tf == "H2":
                            found, _, _ = entry._qmr_shoulder_candidates(
                                px, raw_story, True, origin, horizon, tf, ranked["qmr_h2_pivot_order"],
                            )
                        else:
                            found, _ = entry._qmr_candidates(px, tf, raw_story, True, origin, horizon)
                        detections.extend(found)
                    if gbpusd or audcad:
                        if label == "ranked":
                            linked, _ = kk_level_audit.scl_candidates(px, "H4", raw_story, True, origin,
                                                                      origin, np.datetime64("2262-01-01", "ns"))
                            detections.extend(linked)
                        h4 = px.bars("H4")
                        for pattern in px.pats("H4", True):
                            if h4["end"][pattern["bo"]] == stamp:
                                stop, _ = entry._stop(pattern, True, params, px.P)
                                detections.append({"tf": "H4", "model": "continuation",
                                                   "entry": pattern["line"], "stop": stop,
                                                   "c1_time": str(h4["start"][pattern["c1"]])})
                        if now.hour in (2, 6, 10, 14, 18, 22):
                            traces[label + "_H4"] = inspect_h4(px, START, now)
                    traces[label] = {"fresh_patterns": detections, "approved_scanner_rows": plans}
            finally:
                entry.resample = resample
            if not gbpusd and not audcad and now.hour in (2, 6, 10, 14, 18, 22):
                h4_trace = inspect_h4(px, START, now)
                traces["H4_diagnostic"] = h4_trace
            bias_evidence = [{k: b.get(k) for k in ("story", "status", "side", "tap_time", "confirm_time",
                                                   "no_trade", "no_trade_reason", "target")}
                             for b in biases if b["story"] in ("D", "W")]
            latest = {tf: next((b for b in reversed(bias_evidence) if b["story"] == tf), None) for tf in ("D", "W")}
            evidence.append({"at": now, "latest_bias": latest,
                             "confirmed_sell_bias": [b for b in bias_evidence
                                                     if b["side"] == "SELL" and b["status"] == "CONFIRMED"],
                             "comparison": traces})
    summary = chart_entry_audit(history, evidence)
    chart_tolerance = .00003 if PAIR != "CHFJPY" else .003
    raw_matches = [
        {"at": row["at"], "entry": d["entry"], "tf": d["tf"], "model": d["model"],
         "kind": d.get("level_kind"), "stop": d["stop"], "neckline_known_at": d.get("neckline_known_at"),
         "rejection_line": d.get("rejection_line")}
        for row in evidence for d in row["comparison"]["ranked"]["fresh_patterns"]
        if abs(d["entry"] - CHART_ENTRY) <= chart_tolerance
    ]
    print(f"{PAIR}: ranked chart detections={len(raw_matches)}, matching scanner states={len(summary)}", flush=True)
    dump(Path(f"qmr-replay/{PAIR}.json"), {"data_source": "cTrader demo H1 bid", "settings": "code defaults with demo structural stop; H1-enabled diagnostic is hypothetical", "chart_entry": CHART_ENTRY, "chart_stop": CHART_STOP,
                                         "chart_entry_audit": summary, "ranked_raw_chart_matches": raw_matches,
                                         "alert_entry": 189.785 if PAIR == "CHFJPY" else None, "reference_candle_utc": FILL,
                                         "nov30_h1": {str(t): row.to_dict() for t, row in history.iterrows() if gbpusd and t.date() == FILL.date()},
                                         "evidence": evidence})
    if gbpusd:
        assert any(row["kind"] == "linked_rejection_breakout" for row in raw_matches), "GBPUSD linked H4 level missing"
        prohibited = [b for row in evidence if row["at"].date() == FILL.date()
                      for b in row["confirmed_sell_bias"] if b["story"] == "D"]
        assert any("external liquidity" in (b["no_trade_reason"] or "") for b in prohibited), "GBPUSD liquidity veto missing"
        assert not any(p["variant"] == "ranked" for p in summary), "GBPUSD vetoed level sent to scanner"
    else:
        ranked_entries = [item for item in summary if item["variant"] == "ranked"]
        assert any(item["last_scanner_status"] == "TRIGGERED" for item in ranked_entries), (
            f"{PAIR} ranked scanner did not reproduce chart retest")



if __name__ == "__main__":
    main()
