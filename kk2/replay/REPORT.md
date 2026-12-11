# Replay of Kevin King's shown calls against the kk2 engine (honest report)

Branch claude/cool-turing-kmlmlq. Engine: `kk2/engine/` as committed (default params, unchanged). Ground truth: `kk2/replay/ground_truth.json`
(81 records; 72 with `data_available`). Code: `run_replay.py`, `make_tables.py`, `sweep_train.py`; outputs in `out/`; split in `split.json`
(written and committed before any engine run; hold-out = last hex digit of sha1(id) in 0-5; 27 hold-out / 45 train / 9 no-data).

## Headline

The engine, as specified, does **not** reproduce Kevin's shown trades. Default params, all scorable records:

| call type | TRAIN | HOLD-OUT | all |
|---|---|---|---|
| trade, same-direction order in window +-1d | 0/24 | 1/13 | 1/37 |
| trade, + entry within 0.1% (only records with a stated entry) | 0/18 | 0/9 | 0/27 |
| no_trade, engine silent in window | 4/4 | 3/4 | 7/8 |
| bias, engine storyline direction == stated (aligned CONFIRMED storyline) | 4/10 | 1/6 | 5/16 |
| bias, direction of the signal-TF most-recent-break (W/D/M/4H only) | 9/10 | 4/5 | 13/15 |
| level call, every price has an engine level (0.01%) | 4/4 records (11/11 prices) | none in hold-out | 4/4 |

The one hold-out "trade match" (BB-E3 CADJPY) is direction-only (Kevin gave no entry) so it is weak evidence. Samples are tiny; the numbers
carry no statistical weight beyond "the engine is far too sparse".

## Method

- Bars/engine: engine run once per pair over the full H1 file by an instrumented copy of `Engine.run` (`SnapEngine`), recording the storyline bias,
  per-TF most-recent-break directions, confirmed machines, orders and fills with their timestamps. **No lookahead**: the engine is causal bar by bar,
  and `--causality-check` re-ran EURUSD on data truncated at 2025-06-01: orders and snapshots before the cut are identical to the full run
  (PASS). Reading state stamped <= window end is therefore equal to running "up to the window".
- Time zone: record windows are UTC as in the ground truth. Records before the data start (2022-12-04) are clipped.
- trade: engine order (creation time or fill time) in [start-24h, end+24h], same direction, and, where Kevin gave an entry, entry within 0.1% of price.
  Records without an entry price are scored direction+time only (reported separately above). Matched engine stop/target/RR are compared with Kevin's in
  `out/replay_default.json` (field `engine`): there are **no** matched trades under the default params, so no stop/target/RR comparison table exists
  (the one diagnostic: D3-3 CADCHF, the engine's target 0.57198 coincides exactly with Kevin's, an M-level, but its zone/entry differ, see below).
- no_trade: any engine order created or filled inside the window fails the record.
- bias: engine state at the window end (last H1 close <= end). Two readings are reported: (a) storyline bias = highest-TF CONFIRMED storyline passing
  the W+D+4H alignment gate (the thing that drives entries); (b) the signal-TF most-recent-break direction (what a "weekly bearish / daily BOS" call literally
  says). Records with direction unknown/none are not scored; 3D and 6M signal TFs have no engine alignment (reading (b) n/a).
- level: engine key level (A/V/OC on M/W/D/4H, formed before the window end) within 0.01% of every stated price (params tolerance). Because levels are dense,
  a chance baseline (random prices inside the window range) is computed: it is **0.87** for any-TF levels and 0.36 for M/W/D-only. Hence "4/4 / 11/11" is not
  evidence of anything; the M/W/D-only rate 7/11 (64%) vs 36% chance is mildly better than chance. Across all other records' stated level prices:
  128/143 (90%) vs chance 91%: no discriminating power. A non-dense matching rule (named TF, lifecycle state at the time) would be needed.
- False positives: engine orders created inside the merged sample windows (trade/no_trade/level records, windows <= 14 days) matching no Kevin trade record.
  TRAIN: 15.7 pair-weeks, 0 orders at all. HOLD-OUT: 9.7 pair-weeks, 2 orders, 1 unmatched (USDJPY buy filled 2026-03-29, inside D4-3 where Kevin took no trade)
  = 0.1 per pair-week. Over the full 3.9 years the engine emits 256 orders / 127 fills on 20 pairs = 0.063 orders per pair-week. **Caveat**: Kevin's list is a
  curated subset of what he traded, so "unmatched" is an upper bound on false positives and says nothing about precision on his unshown days. The key problem
  is recall, not noise.

## Match by call_type and confidence (default params; strict criterion)

| split | call_type | H | M | L | all |
|---|---|---|---|---|---|
| TRAIN | trade | 0/3 | 0/13 | 0/8 | 0/24 |
| TRAIN | bias | 1/1 | 3/7 | 0/2 | 4/10 |
| TRAIN | no_trade | - | 2/2 | 2/2 | 4/4 |
| TRAIN | level | - | 2/2 | 2/2 | 4/4 |
| HOLD-OUT | trade | 0/3 | 1/7 | 0/3 | 1/13 |
| HOLD-OUT | bias | 0/1 | 1/4 | 0/1 | 1/6 |
| HOLD-OUT | no_trade | - | 2/3 | 1/1 | 3/4 |

Full machine table: `out/tables_default.md`; per-record results: `out/replay_default.json`; summary `out/summary_default.md`.
Not scored (7 with data available): XAUUSD records (BB-E1, KL-E5, TD-E1, TN2-X1, TR-A1) have no H1 file in the price set; WR2-H2 (train) and PI-P2 (hold-out)
have unknown direction. The 9 no-data records (GER40/crypto) are excluded from the split.

## TRAIN vs HOLD-OUT, default vs final

Final params = default params (see CHANGES.md: 12 sweep configurations on TRAIN; none improved TRAIN entry matches without
raising false positives or failing a no-trade check; the "everything relaxed" ceiling matched 1/18 TRAIN entries). So the final numbers equal the default
numbers above, and TRAIN vs HOLD-OUT differ only by sample noise (0/24 vs 1/13 trade-direction). The hold-out aggregate was looked at only for the default
run (required by the protocol) and no parameter was tuned on it; the per-record mismatch diagnosis below, including hold-out records, was written after
parameters were frozen and changed nothing.

## Why it fails (diagnosis, 24 + 13 trade records)

Counts from `make_tables.py` (rule-based heuristic on where the pipeline stopped):

1. **No aligned storyline bias in the engine during the window**: 21 trade records (plus 2 where the engine's bias was opposite to Kevin's), incl. most Kevin 1H/15m/30m scalps and several H-confidence ones (D5-3, TRS1-K).
   In these windows the engine's W/D/4H most-recent-break directions are mixed or the CONFIRMED storyline is missing/DONE. The bias is "present" in only ~8-15% of H1 bars per pair.
   Category: spec ambiguity (spec/03 s9 #5 alignment-gate scope; s9 #1 R anchor; s9 #3 vertex size) combined with Kevin discretion (he trades lower-TF stories the machine would
   not confirm). The signal-TF direction alone (reading (b)) matches 87%, so the structure module is broadly consistent with Kevin's directional read; the storyline machine + gate is what removes the signals.
2. **Bias present but entry rejected / no qualifying break** (12 + 1 trade records; e.g. WR-A4, WR-A5: `stop_cap` x12 each; D3-3, D3-4: `min_rr`; HF-B2: `outside_htf_zone` x19; WR2-H1, D4-1: `zone_used`).
   Category: spec ambiguity in zone geometry (body of the pivot candle, 04 s7), stop buffer/cap, and the MIN_RR floor.
   Worked example D3-3 (CADCHF, H): engine bias matches (monthly sell), engine target 0.57198 equals Kevin's, but the engine's zone/entry (0.57425, break confirmed 17:00-20:00 UTC) differs from Kevin's earlier 4H
   break/zone (0.57507) and the resulting RR is below 4.0 (spec/04 s7 default) although Kevin's own RR was 3.91 and the spec's evidence says "floor 3.8 shown" - an internal spec inconsistency.
3. **Data limits**: Kevin's entry TF is 30m/15m/2H/H4 for 16 non-matched trade records (not derivable from H1; a secondary cause there); 5 XAUUSD records (3 trades) have no price file; WR2-G1/WR2-E1 bias windows start before the H1 data (2022-12).
4. **Ground-truth issues**: records flagged `mismatch` by the GT verification (WR2-H1, WR2-G5, D6-1, TR-A2c, ...) have uncertain entry dates/prices; they are in the non-match table with that tag. TN2-X2 is `no_trade` with direction `buy` but its outcome says "no sells" (direction semantics ambiguous; engine passes anyway).
5. **Engine bugs**: none found that contradict a cited spec id; no engine code changed.
6. **Kevin discretion**: D4-3 (hold-out no_trade): engine placed/filled a buy where Kevin judged the setup "not clean" - a rule the spec cannot encode ("clean/accumulation check", COVERAGE: S).

The complete per-record non-match list with cause is in `out/tables_default.md` (generated; lists every non-match and not-scored record, then every match).

## Other findings

- Level detection is dense, so the level criterion cannot discriminate; do not read "100%" as validation.
- Engine causal check passed; bar roll verified in COVERAGE.

## Recommendations (top)

1. Make the storyline->entry coupling less brittle: Kevin's shown trades mostly occur when only W+D (or D+4H) agree or when the storyline is in a lower-TF build; test `gate_h4_required=False`, allowing 4H-origin stories (`allow_h4_origin`), and the "most recent zone" rule on a larger, unbiased sample (the 81-record GT cannot fit this).
2. Resolve MIN_RR: spec/04 (4.0) vs spec/03 (3) vs observed 3.8-3.91 (D3-3). Use 3.5 or compute RR to Kevin's target definition (last swing low incl. M/W levels) rather than nearest-fresh.
3. Zone/entry geometry: origin zone and break detection on 4H vs Kevin's 1H/2H refinement are the main entry-price mismatches; derive 2H and sub-1H data (or accept a TF-relaxed match) before judging entry price.
4. Replace the any-TF level metric with state-aware matching (level FRESH at that time, named TF) and add chance baselines; the GT `levels` fields lack TF/state labels for most records.
5. Extend the ground truth with price-only labelled sampling (every day Kevin did *not* trade) before drawing precision conclusions; add XAUUSD H1 and 15m/30m data.
6. Do not tune further until the storyline step is evaluated alone against bias/level records (e.g. 5/16 storyline vs 13/15 TF-direction suggests the gate, not structure, is the bottleneck).
