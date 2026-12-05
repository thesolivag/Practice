# VERIFICATION audit ("did we build the model right") - kk2/engine vs kk2/spec/01-05

Reviewer: fresh independent read of `structure.py, levels.py, story.py, entry.py, engine.py, bars.py` (+ `ladders.py`, `params.py` for context) against `SPEC.md` and `spec/01-05`.
COVERAGE.md, existing tests and replay reports were not used as evidence. Data: 4 pairs (CADCHF, EURUSD, GBPAUD, USDJPY) H1, 2022-12..2026-11.
Evidence below = hand-built fixtures (`engine/tests/test_verification.py`) plus fuzz/invariant runs done outside the repo (listed in "What was executed").

## Verdict
One clear bug (V1, fixed). No lookahead, no wick-for-close, no sell/buy inversion, no TF-boundary or off-by-one defect was found. The rest are
spec deviations / silently dropped rules (all low-medium, none a defect against an H-confidence spec statement), listed in the tables.

## A. Findings (bugs and deviations)
Severity: BUG = contradicts the spec, changes results; DEV = implemented differently (judgement call); DROP = spec rule silently not implemented; DEAD = code that cannot change a result.

| # | Sev | Spec id | File:line | Evidence | Fix / status |
|---|---|---|---|---|---|
| V1 | BUG (medium) | 04 s5 / S3 realism; RR bookkeeping | engine.py:100-105, 117-119; params.py:91 | A pending limit whose bar OPENS at/beyond the stop was filled at the open and `_exit_check(same_bar=True)` booked a "stop" at the stop price, which is on the profitable side of the fill: exactly +1.00R. 4 of 186 trades on the 4 pairs (CADCHF 1, EURUSD 2, GBPAUD 1; all Sunday/session opens) were such phantom wins. Fixture: long limit 1.1000/stop 1.0950, next bar opens 1.0900 -> trade with r=+1.0. | FIXED: `cancel_gap_beyond_stop` default True (order cancelled). Tests `test_v1_*` (both directions + legacy flag documents the defect). Known earlier from profit_eval; default was never flipped. |
| V2 | DEV (medium) | 01 SW2 2nd sentence | structure.py:57-67, 165-173 | "A low becomes HL only if it produced a HH; a low that did not is skipped" is not implemented: pivots are only alternation-collapsed. Every V/A counts as "last swing" for BOS/BMS and for MRB direction, so direction flips are more sensitive than the spec text (esp. mrb k=2 on 4H). | Not changed (spec wording M confidence, changes bias globally). Needs a user decision. |
| V3 | DEV (medium) | 04 2.1 step 2 (origin of the break) | entry.py:123-139 | Zone = last pivot of the entry side with `idx < broken_level_idx`, i.e. the origin of the leg that CREATED the broken swing, not the pullback pivot between that swing and the breaking close ("the swing from which the breaking leg started"). Both readings are defensible ("two candles into the zone, third rejects, price broke below it"). Existing test fixture encodes the code's reading. | Not changed (ambiguous, open question 04 s8.1). Flagged for the user: alternative gives tighter stops. |
| V4 | DEV (low) | 03 T3/T5 early-break buffering | story.py:120-123, 143-147 | Early (same-period) breaks are found retroactively at the B close (equivalent to the buffered `early_break`). In the same-candle case spec does not buffer an in-period R break nor an in-period R2 break (pseudo-code only buffers `not same_candle`); code treats an in-period R break as CHoCH and may confirm on R2 in the same period (grade LOW). Slightly more permissive. | Not changed. |
| V5 | DEV (low) | 03 s2.3 overlap | story.py:90-94 | `overlap_collapse` DROPS a W/M machine whenever ANY active level of L(B) is within 1e-4 of K, instead of re-running with B'=L(B). Weekly levels share the Friday-close junction with a daily level by construction, so ~1/3 of W machines (EURUSD: 140 vs 208) and 5/26 M machines vanish; a D machine exists only if the D candle itself rejected. No `skipped_tf` flag. | Not changed (documented default). |
| V6 | DEV (low) | 04 5.2 / s7 MIN_RR, stop buffer | params.py:283-291 | Defaults differ from spec s7 (min RR 4.0 -> 3.5, buffer max(5 pips, .5 zone) -> 1 pip + 5-pip length floor). Calibrated in CHANGES.md C2/C3 with cited evidence. | Accepted, documented. |
| V7 | DEV (low) | 04 2.1.4 HTF-zone gate | entry.py:108-118 | "zone inside the HTF zone" is implemented as OVERLAP of the zone with the rejection candle's range (plus the next-higher-TF KL alternative). More lenient than "inside". | Not changed. |
| V8 | DEV (low) | engine fill model | engine.py:99-109 | A bar that both fills a limit and tags the target (no stop) is booked a win (fill assumed first). 1/184 trades (GBPAUD 2024-10-13). Stop-first applies only when stop AND target are both hit. Optimistic but rare; `ambiguous` flag is not set for it. | Not changed. |
| V9 | DEAD | 02 6.4 / 7.3 overlap TP | levels.py:164-190, entry.py:154 | `next_target` overlap branch can never fire: T1 = min/max of candidates that already include every level in the groups, so a group mean can never lie strictly between entry and T1; with `entry_target_books="B"` all levels are one TF (depth 1). Result is always the nearest target. | Not changed. |
| V10 | DEAD | 01 s5 sweeps, RG1/RG2, labels, alignment() | structure.py:70-83, 152-162, 176-212, 261-269 | `label_pivots`, `trend`, `current_range`, `structure_lost`, `sweep_high/low/resolved`, `alignment` are never called by the engine (bias uses `_gate_ok`, invalidation is K/B-close based in story.py). Params `k_pivot`, `n_sweep_bars`, `monthly_inval_price`, `use_single_candle_liq`, `overlap_no_bo`, `t2_advance`, `flip_tf` have no effect. | Documented. |
| V11 | DROP | 01 s6 AMS state machine; s4 nested confirmation; 30m/15m fallback; EXB vs internal | - | Not implemented (M/L-confidence, optional). | Documented. |
| V12 | DROP | 02 4.3 hard block into fresh opposing HTF level; 4.7; 5.5 aggressive last-level entry; 7.5 target advance on close; 7.8 | levels.py, entry.py | Not implemented (spec 05 A7 admits 4.3/7.5). | Documented. |
| V13 | DROP | 03 3.6 flags `skipped_tf`, `internal_range_liquidity_present`, `pre_close_attempt`; N5 (HTF draw-on-liquidity), N8; 5.4 "never target monthly KL" | story.py, entry.py | Flags absent. The monthly-KL rule holds only structurally (targets come from the B book and B/L structure, monthly book is used only when B == M). | Documented. |
| V14 | DROP | 04 2.1.4 "clean/no accumulation", 2.1.5 "CM triggered during market close not usable", 2.2 third candle, 2.3 lower-TF breakout entry, S5 manual exit, XAU/GER40 caps | entry.py | Not implemented; FX only. | Documented. |
| V15 | DROP | 01 s5 IDM details | structure.py:243-257 | Inducement ignores "prefer bullish/bearish candle" and "must not take the single-candle extreme"; grade-only, never a gate. | Documented. |

## B. Rule-by-rule status (spec id -> status)
Legend: OK = implemented as written (verified by fixture/fuzz/read); DIFF = see finding; DROP = not implemented.

### spec/01 structure
| Rule | Status | Where / note |
|---|---|---|
| s0 closed bars only, forming bar never a break | OK | bars.py:364 drops bars whose nominal end > last data; engine.py:198 reveals bar only when end <= t. Truncation fuzz: signals/trades identical for 3 cut points x 2 pairs. |
| SW1 pivots (strict one side, >= other, earliest on tie), confirmed after k closes | OK | structure.py:32-42, 113-131. Fuzz: incremental pivots == batch pivots on every prefix (120 random walks, k=1..3). |
| SW2 alternation + keep higher/lower | OK | structure.py:57-67; HL-only-if-HH sentence DIFF (V2) |
| SW3 price = close of pivot bar | OK | structure.py:39,41,125 (wick kept separately for liquidity) |
| Labels HH/HL.. ; trend | DEAD (V10) | |
| RG1/RG2 range, structure lost | DEAD (V10); RG2 intent covered by story.py:73-77, 153-154 |
| RG3 trading range in counter HTF | DROP (only `counter_trend` grade -1, entry.py:173) |
| s3 BOS/BMS (strict close, eps=0, flip => BMS) | OK | structure.py:104-109, 146-150. Fuzz: every break close strictly beyond level; mirror-symmetric. |
| s3 CHoCH | OK via story same-candle rule (story.py:143-146) |
| s4 breakout_level: last swing before tap, vertex <= tap-2, same-candle -> R2, nearest not larger | OK | structure.py:216-239 (fixture `test_breakout_reference_mirror_and_same_candle`); lookback 60 OK; 30m/15m fallback DROP |
| s4 lower-TF map, wait for HTF close | OK | story.py:15, 63-85 (B-close driven); invariant run: for 4 pairs x ~1200 machines every rejection satisfied tap+close-back, R causal, tap = first touching L bar, confirm close strictly beyond, periods_after consistent. |
| s4 next-day grade (S2) | OK (03 s3.5 form) | story.py:20-24, 158-165: LOW/HIGH(1-2)/MEDIUM(>=3); never a filter |
| s5 sweep helpers | DEAD/OK flag only (`sweep_before_break`, story.py:166-175) |
| s5 inducement | DIFF (V15), grade only |
| s6 AMS | DROP (V11) |
| MR1 most-recent-break direction | OK | structure.py:133; mrb k=2 (params.mrb_swing_n) per 03 s8 |
| Alignment stack M,W,D,4H (3D optional) | OK | story.py:194-206 (WD4 default), params.stack_tfs |

### spec/02 levels
| Rule | Status | Note |
|---|---|---|
| 1.x/2.1-2.4/2.6 detection, anchor = c1.close, doji skipped, OC tolerance 0.010% | OK | levels.py:40-71. Independent re-implementation of lifecycle on D/W/4H books (EURUSD, 6 357 levels): 0 mismatches. |
| 3 break = close strict beyond, tap = wick | OK | levels.py:74-80 |
| 4 lifecycle FRESH/USED/FLIPPED, flip on own-TF close, max flips 3, age 200 (not M/W) | OK | levels.py:93-114 |
| 4.3 hard block / 4.7 | DROP (V12) |
| 4.5 skip used zone | OK entry.py:43-58 |
| 5.1 credit level (last-traded fresh, deepest, newest tie) | OK | levels.py:124-143; evaluated BEFORE the book is updated with the B bar (engine.py:205-211) so a bar that closes through a level is not read as a rejection |
| 6 overlap (flag, group, TP at overlap) | flag OK; collapse DIFF (V5); TP DEAD (V9) |
| 7.1-7.4 untapped targets, wick-tapped liquidity not a target | OK | levels.py:164-190; sells mirrored (checked by engine mirror fuzz) |
| 7.5 target advance | DROP (V12); 7.7 single-candle optional OK (off) |

### spec/03 storyline
| Rule | Status | Note |
|---|---|---|
| T1/T2 tap + close back on origin side, same-candle rejection | OK | story.py:78-85, levels.py:124-143 |
| T3-T5 confirm / CHoCH / R2 | OK, V4 nuance | story.py:134-151 |
| T6 abandon (B close beyond K, target tagged, superseded) | OK | story.py:73-75, 108-110, 149-151; N6 range exclusion param |
| T7 invalidation (B close beyond K; M by weekly close beyond monthly wick) ; opposite larger grade | OK | story.py:76-77, 153-154, 185-191 |
| T8 DONE on final target tag | OK | story.py:155-156 |
| 2.3 overlap collapse | DIFF V5; OVERLAP_NO_BO unused |
| 3.1 R definition, close price of vertex, causal | OK | |
| 3.2 sweep flag | OK (flag) |
| 3.3 same-candle test uses bar high/low vs K, R2 = previous same-type vertex | OK | structure.py:226-237 |
| 3.4 wait for B close | OK |
| 3.5 grade | OK |
| 5.1 priority highest B -> grade -> recency | OK | story.py:219 |
| 5.2 MRB | OK | engine.py:31, 212; duplicate-break suppression (`broken` flag) cannot lose a flip (a new unbroken pivot always forms at the peak first) |
| 5.3 gate W+D+4H (H4 optional flag), M non-contradicting -> counter flag | OK | story.py:194-206 |
| 5.4 counter-monthly: grade -1, no monthly TP | OK/structural | entry.py:173 |
| 5.5 N1-N4, N6, N9, N10 | OK; N5, N7, N8 DROP |
| 6 invalidation table | OK |
| 7 T1=R, T2, T3 targets | OK (used for T8 only; entry computes its own T1 per 04 5.1) |

### spec/04 entry/risk
| Rule | Status | Note |
|---|---|---|
| E0 no entry before breakout confirmed | OK entry.py:85 |
| 2.1 CM: limit at near edge of origin BODY, far edge WICK, retest, used-zone skip, newest wins, cancel if T1 tagged first | OK (origin pivot choice DIFF V3; HTF gate DIFF V7) | entry.py:120-139, engine.py:88-109, 230-233 |
| S1/S2 stop = far edge -/+ buffer, 5-pip length floor, direction correct for sells | OK | entry.py:143-146 (+ sell/buy mirror run: every trade identical after price mirroring, max |dR| = 0) |
| S3 cap 20/30 pips (pip 0.01 for JPY) | OK | entry.py:12-17, 150 |
| 5.1 T1 nearest un-swept target beyond entry, RR gate | OK | entry.py:152-159 |
| 5.3 limits: 1 setup/day, 2 entries/setup, no entry after daily win, 1R daily loss cap | OK | engine.py:51-61 |
| same bar stop+target -> stop first; gap through stop exits at open | OK (V8 nuance); gap-through-entry-and-stop FIXED (V1) |
| 2.4 engulf, 2.2, 2.3, clean filter | optional / DROP (V14) |

### spec/05 (ladders.py, default off)
CT/EB/RB read for sign and lookahead only: gate reuse (`_gate_ok`), freshness before the engulf bar (`state_at(bars.end[i-1])`), invalidation on closes are consistent with spec/05 A/C/D. Not run in default.

## C. What was executed (outside the repo, scratchpad)
1. No lookahead: truncated the data at 35/60/85 % for EURUSD and CADCHF; every signal and closed trade before the cut identical to the full run. HTF bars: truncation never changes earlier closed bars (also in tests).
2. Determinism: two full runs identical (signals and trades).
3. Buy/sell symmetry: price mirror p' = C - p (OHLC high<->low) on 4 quarters x 3 pairs (USDJPY/GBPAUD/CADCHF) and EURUSD full: all trades match one-to-one, direction opposite, |dR| = 0, signal counts equal. (A full-history USDJPY mirror differs by 2 trades only because tolerances are relative to price level and C - p changes the price level by +-40 %.)
4. Boundaries: independent recomputation of D/W/M bars (17:00 NY session labels, Sunday session -> Monday, month end = last weekday 17:00 NY) vs `resample`: OHLC and end times identical for all 1 018 D, 205 W and 47 M bars (EURUSD); D end in 4H ends, W end in D ends; 3D ends always on D ends except three calendar-nominal holiday bars.
5. Structure fuzz: 400 random walks k=1..3 (incremental==batch, mirror, strict breaks).
6. Machine invariants (4 pairs, ~4 800 machines) and order/trade invariants (geometry, RR >= 3.5, risk >= 5 pips, fill price touched, r recomputation): only violation = V1.
7. Crash fuzz: 6 random-walk H1 series x (default | counter_trend+2H+3D+engulf+retest | gate none): no exceptions.
8. Level lifecycle re-implemented independently: 0 mismatches.

## D. Effect of the fix on the default engine (4 pairs, same code, only `cancel_gap_beyond_stop` False -> True)
| pair | trades before | mean R before | trades after | mean R after |
|---|---|---|---|---|
| CADCHF | 56 | -0.3195 | 56 | -0.3552 |
| EURUSD | 45 | +0.8829 | 43 | +0.8775 |
| GBPAUD | 37 | +1.3268 | 37 | +1.2728 |
| USDJPY | 48 | -0.4861 | 48 | -0.4861 |
| all | 186 | +0.2559 | 184 | +0.2261 |

Trade count and mean R changed (2 trades removed on EURUSD; 4 phantom +1R replaced by cancellations or by the next order of the same story). Earlier reports (REPORT, COUNTER_TREND_REPORT, PROFITABILITY) quote numbers from the legacy default and should be read with this in mind; PROFITABILITY.md already uses the corrected setting.
