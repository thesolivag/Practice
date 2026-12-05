# Parameter / engine changes during replay

Final state: **no engine code change and no parameter change.** `kk2/engine/` is untouched; final params == `DEFAULT`.
All numbers below are TRAIN-only (hold-out records never scored in a sweep: `run_replay --only train`; the engine itself
runs on whole price files but is causal, see REPORT.md). Metrics: trade dir = same-direction order within window +-1d (n=24 scored);
trade full = and entry within 0.1% (n=18); no-trade pass (n=4); bias = engine storyline dir at window end (n=10);
FP = unmatched engine orders per pair-week inside TRAIN sample windows.

| # | name | change vs default | trade dir | trade full | no-trade pass | bias | FP/pair-wk | decision |
|---|---|---|---|---|---|---|---|---|
| 0 | base | none | 0/24 | 0/18 | 4/4 | 4/10 | 0.00 | keep |
| 1 | h4off | gate_h4_required=False | 0/24 | 0/18 | 4/4 | 4/10 | 0.00 | rejected: no gain |
| 2 | rr35 | min_rr 4.0 -> 3.5 | 0/24 | 0/18 | 4/4 | 4/10 | 0.00 | rejected: no gain alone |
| 3 | rr3 | min_rr 3.0 | 0/24 | 0/18 | 4/4 | 4/10 | 0.00 | rejected |
| 4 | zgoff | zone_htf_gate=False | 1/24 | 0/18 | 4/4 | 4/10 | 0.00 | rejected: +1 direction-only, and the gate is a spec rule (04 s2.1.4) |
| 5 | cap25 | stop caps 25 / 40 pips | 0/24 | 0/18 | 4/4 | 4/10 | 0.00 | rejected |
| 6 | mrb1 | mrb_swing_n 2 -> 1 | 0/24 | 0/18 | 4/4 | 3/10 | 0.00 | rejected: worse bias |
| 7 | c1 | min_rr 3.5 + entry_tfs M also 1H | 0/24 | 0/18 | 3/4 | 4/10 | 0.06 | rejected: +1 FP, no match |
| 8 | c2 | c1 + zone_htf_gate off | 1/24 | 0/18 | 3/4 | 4/10 | 0.06 | rejected |
| 9 | c3 | c2 + gate_h4_required off | 1/24 | 0/18 | 3/4 | 4/10 | 0.06 | rejected |
| 10 | c4 | c1 + stop caps 25/40 | 0/24 | 0/18 | 3/4 | 4/10 | 0.06 | rejected |
| 11 | ceiling | min_rr 2, caps 40/60, zone gate off, H4 gate off, M entry 4H+1H | 3/24 | 1/18 | 3/4 | 4/10 | 0.32 | rejected: diagnostic only, "everything relaxed" still matches 1/18 entries |

Why nothing was adopted: no combination improved the TRAIN entry match (0/18 -> at best 1/18 with every filter loosened, at
8x the false-positive rate and a failed no-trade check). The failures are upstream of the tunable thresholds (storyline/alignment
gate gives no aligned bias in 15 of 24 TRAIN trade windows; the rest die at zone/stop/RR geometry that no single parameter fixes).
Adopting a loosened set would have been fitting 1 record. Raw sweep rows: `out/sweep_train.jsonl`.

Bug review: no rule found that contradicts its cited spec id, so no regression test added (engine tests: 45 pass).
Observed spec-vs-evidence conflict (not an engine bug): spec/04 s7 MIN_RR=4.0 while its own evidence row shows Kevin taking RR 3.91 (D3-3);
spec/03 s8 says 3. See REPORT recommendations.

Replay-code-only change after the first default run: added per-window diagnostics (reject log, bias fraction) and an M/W/D-only level metric to
`run_replay.py`; default-params summary was re-run and is bit-identical to the first run (verified).
