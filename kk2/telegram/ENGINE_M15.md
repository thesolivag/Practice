# The kk2 engine on M15 data: taught 4H/2H entries, M15 execution, XAUUSD (re-test)

Data: cTrader bid M15 bars for 26 FX pairs and XAUUSD, 2022-12-01 to 2026-12-04, UTC.
Scripts:
- `python3 -m kk2.telegram.m15_eval` produces `m15_eval.json` and `m15_eval_tables.md`. The protocol was written in its docstring before any M15 config ran.
- `python3 -m kk2.telegram.m15_exec_cmp` produces `m15_exec_cmp.json`.

Engine: `kk2/engine` (bars.py, engine.py, refine.py, params.py presets `TAUGHT`, `TAUGHT_1H`, `TAUGHT_LTF`). Tests: `kk2/engine/tests/test_m15.py`; 125 tests pass (108 old + 17 new).

## Verdict

**No.** Moving the engine to M15 data and to Kevin's taught 4H/2H entries does not give it an edge, and it does not make it trade like him.

- **Profitability.** The primary model (4H+2H entries, storyline target, M15 execution) loses after costs over the full history.
  - Net mean R is −0.217, 95% month-cluster CI [−0.366, −0.064], over 1,801 trades on 27 pairs. The CI is entirely below zero.
  - Gross R is −0.067 [−0.214, +0.084]: there is no edge even before costs.
  - With the trade-through fill rule it is −0.301.
  - It is no better than random-time entries with the same stop and RR: +0.044 [−0.105, +0.195].
  - TEST (run once) is −0.282 [−0.647, +0.100].
- **Coverage of his trades: the same picture as on H1.** It is above chance on TEST and not on TRAIN.
  - TEST: 19/122 of his FX trades vs 2 with the direction flipped, +17 [+9, +26].
  - TRAIN: 3 vs 6, −3 [−9, +3].
  - Split by the timeframe of his first chart, the primary model matches none of his ≥2H-chart trades above chance: 4/73 vs 3 flipped. Its matches come from his 1H-chart trades: 10/65 vs 0.
- **Neither variant passes the TRAIN rule.**
  - The 1H variant gets the best TEST coverage (+18) but is not better on TRAIN net R: −0.201 vs −0.192.
  - `ltf_refine` is the worst config on every measure. TEST net R is −0.691 [−1.079, −0.261], and TRAIN coverage is −5.
  - The primary model therefore stays the reference. Nothing is recommended over it.
- **Kevin's 17 pre-trade setups** (+2.71R at M1).
  - The primary model had a matching candidate at 2 of 17, and those 2 were both his losers (T131, T154).
  - It had nothing at any of his 9 winners. The 1H variant had the same 2, and `ltf` had none.
- **M15 execution itself changes almost nothing.** For the same orders, net R moves by about 0.01 R and same-bar ambiguity drops from 8 to 3 of 2,704 trades.
  - His losses come from the entries and stops the engine produces (or fails to produce), not from how exits inside an hour are ordered.

## What changed in the engine

1. **M15 is the base data.**
   - `Engine(pair, frame, params)` detects M15 bars.
   - It drops off-session bars: pre-open Sunday bars after the DST change, which the H1 files never had.
   - It builds H1 from UTC-hour buckets, then 2H/4H/D/W/M from that H1 with the unchanged resampler and the 17:00 New York roll.
   - **Regression:**
     - On all 26 FX pairs the H1 built from M15 equals the old H1 files: same hours, same OHLC.
     - The engine fed M15 with `exec_tf="1H"` reproduces the H1-file engine bit for bit: signals and trades are identical on all 26 pairs, 1,341 trades for `PRE_ALIGN`, the `PROFITABILITY.md` count. This is a unit test on EURUSD for DEFAULT, PRE_ALIGN and TAUGHT, plus a one-off check on all pairs.
2. **M15 execution** (`exec_tf="auto"`, the default when fed M15).
   - Pending fills, stop vs target, partial and break-even are walked per M15 bar.
   - A stop and target inside one M15 bar is booked stop-first and flagged `ambiguous`; counts are below.
   - Orders are still created only on 4H/2H/1H closes, which fall on M15 closes, so there is no lookahead. Truncation tests cover TAUGHT, TAUGHT_LTF, and TAUGHT_1H with partial/BE.
3. **Presets.**
   - `TAUGHT`: 4H + 2H entries. These are the taught entry TFs.
   - `TAUGHT_1H`: adds 1H, the tighter-risk variant.
   - `TAUGHT_LTF`: TAUGHT with `ltf_refine`.
   - The default `target_mode` stays `story`; `nearest` is reported alongside.
4. **`ltf_refine`** (default off; `engine/refine.py`).
   - A 4H/2H CM zone is armed instead of being traded directly.
   - After price taps the zone, a 30m close-break whose V-shape origin wick lies inside the zone gives a 30m CM limit order.
   - If no 30m V-shape formed in the zone, the same is done on 15m, and a 15m inducement is required.
   - The target is the 4H/2H order's target, and min_rr, caps and limits are unchanged.
   - The armed zone dies when the story leaves CONFIRMED, when the target is tagged before the tap, or when an LTF close goes beyond the far wick.
5. **XAUUSD.**
   - Pip is $0.10.
   - Stop buffer $1, from spec/04.
   - Stop-length floor $3. This value is mine.
   - Stop cap $32 for 4H/2H and $10 for 1H and below, from spec/04.
   - Costs: spread $0.30, slippage $0.10.

## Results

All configs are fed the same M15 data on 27 pairs. Coverage counts his trades: FX n = 121 TRAIN / 122 TEST, and FX+XAU n = 133 on TEST. R figures are net mean R (mid spread + slippage) with 95% month-cluster CI. TEST is reported once.

| config | TRAIN cov FX (adj) | TEST cov FX (adj) | trades | same-M15-bar ambiguous | TRAIN net R | TEST net R | ALL gross R | ALL net R | ALL net, trade-through | engine − random time (gross) | XAU net R (n) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ref: old H1 engine (PRE_ALIGN, exec 1H) | 2 vs 7 → −5 [−11, +1] | 7 vs 3 → +4 [−2, +10] | 1,429 | 3 (H1 bars) | −0.187 | −0.088 | +0.062 | −0.161 [−0.346, +0.061] | −0.275 | +0.135 [−0.040, +0.347] | +0.049 (28) |
| ref: H1 default (story, exec 1H) | 8 vs 7 → +1 [−7, +9] | 20 vs 4 → +16 [+7, +25] | 2,704 | 8 (H1 bars) | −0.163 | −0.090 | +0.050 | −0.143 [−0.310, +0.044] | −0.272 | +0.150 [−0.011, +0.330] | +0.530 (69) |
| **primary: 4H/2H, story** | 3 vs 6 → −3 [−9, +3] | **19 vs 2 → +17 [+9, +26]** | 1,801 | 0 | −0.192 [−0.342, −0.028] | −0.282 [−0.647, +0.100] | −0.067 [−0.214, +0.084] | **−0.217 [−0.366, −0.064]** | −0.301 | +0.044 [−0.105, +0.195] | +0.173 (60) |
| primary, nearest | 1 vs 6 → −5 [−11, +0] | 10 vs 1 → +9 [+3, +15] | 908 | 0 | −0.016 [−0.287, +0.292] | −0.275 [−0.709, +0.206] | +0.076 | −0.091 [−0.321, +0.169] | −0.146 | +0.171 [−0.044, +0.405] | +0.433 (22) |
| 1H variant: 4H/2H/1H, story | 8 vs 8 → +0 [−8, +8] | 23 vs 5 → +18 [+8, +28] | 3,062 | 3 | −0.201 | −0.220 [−0.555, +0.163] | −0.020 | −0.206 [−0.342, −0.053] | −0.278 | +0.077 [−0.056, +0.220] | +0.061 (82) |
| 1H variant, nearest | 2 vs 8 → −6 | 11 vs 4 → +7 | 1,683 | 1 | −0.172 | −0.153 | +0.040 | −0.167 [−0.350, +0.052] | −0.273 | +0.137 | +0.112 (36) |
| ltf_refine, story | 0 vs 5 → −5 [−10, −1] | 4 vs 0 → +4 [+1, +8] | 854 | 1 | −0.205 | −0.691 [−1.079, −0.261] | −0.119 | −0.344 [−0.642, +0.019] | −0.396 | +0.020 [−0.282, +0.375] | +0.945 (29) |
| ltf_refine, nearest | 0 vs 5 → −5 | 3 vs 0 → +3 | 445 | 0 | −0.288 | −0.471 | −0.120 | −0.342 [−0.755, +0.200] | −0.312 | −0.001 | +2.525 (9) |

Adding XAUUSD to the coverage changes the TEST numbers by at most one trade. The engine matched none of his 11 TEST gold trades in the primary config: 19/133 vs 3 → +16.

**Selection (pre-registered, TRAIN only).**
- 1H variant: TRAIN coverage 0 > −3, but TRAIN net −0.201 < −0.192. Not supported. It would have held on TEST (+18 > +17, −0.220 > −0.282), but that is irrelevant under the rule.
- ltf_refine: worse on both TRAIN measures. Not supported.
- No edge is claimed: no config has a TEST net CI above 0.

**story vs nearest** (the previous session's default change, kept here).
- On the taught model, `story` buys coverage (+17 vs +9 on TEST) and costs expectancy: net −0.217 vs −0.091, and TRAIN −0.192 vs −0.016.
- Neither CI is above zero.
- If the goal were only expectancy, TRAIN would favour `nearest` on the primary model. The default was not re-selected, per the pre-registered rule.

**Execution resolution, same orders** (`m15_exec_cmp.json`).

| | trades | ambiguous | net R | trade-through net |
|---|---|---|---|---|
| H1 default (story), exec H1 | 2,704 | 8 | −0.143 [−0.310, +0.044] | −0.272 |
| H1 default (story), exec M15 | 2,722 | 3 | −0.134 [−0.301, +0.051] | −0.261 |
| PRE_ALIGN, exec H1 | 1,429 | 3 | −0.161 | −0.275 |
| PRE_ALIGN, exec M15 | 1,438 | 1 | −0.172 | −0.282 |

The remaining ambiguous cases are fill-bar cases: the entry, stop and target all trade in the same M15 bar. They are booked stop-first.

**Orders the engine makes vs his** (his FX stops: median 8.9 pips, 60% ≤10 pips; his planned RR median 8.5).

| config | FX stop median (p25-p75) | ≤10 pips | XAU stop median | RR median |
|---|---|---|---|---|
| primary | 11.6 (7.6-16.0) | 41% | $9.8 | 9.5 |
| 1H variant | 10.1 (6.5-15.0) | 49% | $7.3 | 8.6 |
| ltf_refine | 6.3 (5.0-9.7) | 77% | $7.2 | 17.6 |

- The taught 4H/2H model gives wider stops than he uses, which is consistent with his entries being refined below 2H.
- `ltf_refine` gives his stop size, but its targets are the 4H/2H targets, so its RR runs to about 2× his.

**Coverage by the timeframe of his first chart** (HAD_IT vs flipped, all his trades with an entry, TRAIN+TEST).

| his chart TF | n | old H1 default | primary | 1H variant | ltf_refine |
|---|---|---|---|---|---|
| ≥2H | 73 | 6 vs 4 | 4 vs 3 | 6 vs 5 | 1 vs 2 |
| 1H | 65 | 10 vs 3 | 10 vs 0 | 12 vs 3 | 2 vs 0 |
| <1H (5m-45m) | 115 | 9 vs 5 | 6 vs 6 | 11 vs 6 | 1 vs 3 |
| D/W | 13 | 2 vs 0 | 2 vs 0 | 2 vs 0 | 0 vs 0 |

Even on the trades he charted on 2H or higher, which are the ones the taught model should reproduce, the engine is at chance.

## Kevin's 17 pre-trade setups (VERIFY_M1.md: 9 wins / 8 losses, +2.71R at M1)

"Candidate" means the HAD_IT rule: an order in his direction created in the 5 days up to his post, with its entry within his stop distance.

| trade | pair | his result | primary (4H/2H) | 1H variant | ltf_refine |
|---|---|---|---|---|---|
| T002 | AUDCHF buy | −1 | none | none | none |
| T004 | AUDUSD sell | +8.7 | none | none | none |
| T007 | AUDUSD buy | +5.1 | no (nearest same-dir 2H order 107 pips away) | no (same) | no (30m order 99 pips away) |
| T009 | GBPUSD buy | +9.8 | none | none | none |
| T086 | GBPAUD buy | −1 | none | none | none |
| T110 | USDJPY sell | −1 | none | none | none |
| T112 | XAUUSD buy | +3.2 | none | none | none |
| T120 | AUDJPY sell | −1 | none | none | none |
| T122 | EURUSD buy | +3.3 | no (2H order 23 pips away; stop 14.8 vs his 36.6 pips, target 37.5 pips nearer) | no (same) | none |
| T126 | EURCHF buy | −1 | none | none | none |
| **T131** | EURGBP buy | −1 | **yes**: 4H, entry 7.2 pips off, stop 6.1 vs his 21.3 pips, RR 16.6 vs 3.2 (target 40.5 pips farther), filled, **−1R** | yes (same order) | no (30m order 23.5 pips away) |
| T136 | USDJPY sell | +2.2 | none | none | none |
| T138 | GBPUSD buy | −1 | none | none | none |
| T149 | EURJPY buy | +7.9 | none | no (1H order 22.5 pips away, cancelled) | none |
| **T154** | USDCAD buy | −1 | **yes**: 2H, entry 2.2 pips off, stop 7.1 vs his 5.3 pips, RR 6.5 vs 10.3 (target 10.7 pips nearer); cancelled when the story died, no fill | yes: 1H, entry 0.4 pips off, stop 5.1 vs 5.3, RR 8.7 vs 10.3; replaced, no fill | no (30m order 16.6 pips away) |
| T202 | GBPCHF buy | +5.5 | none | none | none |
| T219 | AUDCHF buy | +8.4 | none | none | none |

- **Summary:** a candidate at 2 of 17 setups (primary and 1H variant) and 0 of 17 (`ltf_refine`). There was no opposite-direction order at any of them.
- At 13 of 17 setups the engine had no order in his direction at all within [A−5d, A+1d].
- Where it did, its stop and target differed from his in both directions; there was no consistent offset. At T131 it used a far tighter stop and a far farther target than he did.
- None of his 9 winners was a candidate in any config.

## Limits

- TRAIN and TEST are again inconsistent: coverage is above chance only on TEST in every config, as on H1. TEST covers 11 months of his most active posting.
- Coverage remains a loose matching rule: same direction, entry within his stop, created within 5 days. Even under it, the taught model matches about 2-16% of his trades.
- XAU results rest on 22-82 trades and are noisy. The positive XAU means (for example +0.945 for ltf, n=29) have wide CIs and were not selectable.
- Costs are the same assumed round numbers as in `profit_eval.py`. With M15 bid data only, the ask side and his broker's feed are not modelled.
- `ltf_refine` encodes one reading of "no V-shape on 30m → 15m with inducement". It is not tuned, and other readings of the course could behave differently.
