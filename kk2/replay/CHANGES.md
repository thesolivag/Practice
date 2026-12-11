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


---

# Diagnosis session (TRAIN only): engine changes

Branch claude/cool-turing-kmlmlq. Full analysis: `DIAGNOSIS.md`. Everything below is measured on the 45-record TRAIN split only
(`exp.py` = `run_replay --only train`; hold-out records are never scored or read; the single hold-out aggregate run is recorded at the end of
`DIAGNOSIS.md`). Metrics as above: trade dir (n=24), trade full = + entry within 0.1% (n=18), no-trade pass (n=4), bias (n=10), FP = unmatched
engine orders per pair-week inside TRAIN sample windows (15.67 pair-weeks). "legacy" = defaults before this session (`params.LEGACY`).
`kk2/engine/tests`: 45 -> 51 tests, all pass (`test_diagnosis_fixes.py`).

## Adopted (cumulative, each with course evidence + a regression test)

| id | change (param) | course evidence | trade dir | trade full | no-trade | bias | FP orders (unmatched) / pair-wk |
|---|---|---|---|---|---|---|---|
| 0 | legacy defaults | - | 0/24 | 0/18 | 4/4 | 4/10 | 0 (0) / 0.00 |
| C1 | T6/N6 "target tagged before breakout" ignores targets inside the rejection candle's own range (`n6_exclude_rej_range`=True). **Engine bug**: `target_ref` was the nearest fresh level, often 3-5 pips from K and inside the rejection candle, so 48% of D / 49% of W / 44% of M machines died IDLE at creation. | asm-trade-review [1766-1779s] "price already tap, so we cannot consider this as the liquidity"; asm-building-a-bias [2822-2862s] (the "target made" rule is post-breakout, not the rejection candle's own wick); regression `test_n6_target_inside_rejection_candle...` | 0/24 | 0/18 | 4/4 | **6/10** | 2 (2) / 0.13 |
| C2 | stop = origin-candle wick + 1 pip (was +max(5 pips, 0.5 x zone)), and 5 pips is a stop-LENGTH floor (`stop_buffer_min_pips`=1, `stop_buffer_zone_frac`=0, `stop_min_total_pips`=5) | asm-day-3 [421-433s] ("three pips... too small... keep it at five pips stop", a refined 1H stop length); frame asm-day-3/f_00372.jpg (4H box: stop at the origin wick); stop-vs-wick offsets of 4H zones D3-3 +1.4p, D4-1 -1.5p, TR-A2d +1.3p; `test_stop_buffer_and_min_total_length` | 0/24 | 0/18 | 4/4 | 6/10 | 2 (2) / 0.13 |
| C3 | `min_rr` 4.0 -> 3.5 (spec/04 s7 vs its own s5.2: 3.81 shown, D3-3 3.91; spec/03 s8 says 3). H1 data reproduces D3-3 at RR 3.58 (entry/stop 1.7-1.9 pip off the chart), so 4.0 cannot admit the one H-confidence shown trade | asm-day-3 [364-376s] "one ratio three points nine which is almost one ratio four" | **1/24** (D3-3) | **1/18** | 4/4 | 6/10 | 2 (2) / 0.13 |
| C4 | HTF-zone gate also passes a zone sitting on a key level of the NEXT-HIGHER TF (+-0.05%) (`zone_gate_htf_levels`=True), not only inside the B rejection candle (left far behind on W stories: HF-B2 rejected 14x `outside_htf_zone`) | asm-how-to-find-good-setup [972-1031s] "this entry of your four hours... is inside a daily open close... switch to the next time frame and see if it aligns with any key level"; spec/04 s2.6; `test_zone_on_next_higher_tf_level...` | 1/24 | 1/18 | 4/4 | 6/10 | 2 (2) / 0.13 |
| C5 | entry target T1 searched in the storyline-TF (B) key-level book only; breakout-TF (L) key levels (dense) no longer count, structure liquidity of B and L still does (`entry_target_books`="B"; was "BL" -> T1 0-3 pips from entry, RR 0.01-0.9) | spec/03 s7 T3 ("next key level of the storyline's B TF"), spec/04 s5.1; asm-day-4 weekly KL 1.39172 as TP; `test_entry_target_uses_storyline_tf_levels_only` | **5/24** (D3-3, D4-1, D5-7, D6-1, WR-A5) | **3/18** (D3-3, D4-1, D6-1) | 4/4 | 6/10 | 8 (5) / 0.32 |

Final = row C5: TRAIN trade dir 0/24 -> 5/24, full 0/18 -> 3/18, no-trade 4/4 -> 4/4, bias 4/10 -> 6/10, FP 0 -> 0.32 orders/pair-week
(5 unmatched, 2 of them filled = 0.13/pair-wk) in the 15.67 TRAIN sample pair-weeks. Over the full history of the 19 TRAIN pairs (3,887 pair-weeks, aggregate only):
engine orders/pair-week 0.062 (fills 0.031) legacy -> 0.322 (0.127) after C1-C4 -> 0.793 (0.259) after C5 (about 5 fills a week over 19 pairs;
Kevin's own cadence is ~1 trade/day, so the engine is still sparse, not noisy). Machines ever CONFIRMED (19 pairs): D 6,446 -> 11,177,
W 665 -> 1,203, M 152 -> 247.

D6-1 (EURUSD sell, A+ 8.4R): final engine order entry 1.15578 (Kevin 1.1558, derived), filled 26 Mar 20:00 UTC (same hour as the replay in spec/04 s6 row 10), +10.5R.
D3-3: engine entry 0.57524/stop 0.57615/target 0.57198 vs Kevin 0.57507/0.57586/0.57198 (target identical; the order is cancelled because price
ran to the target on the next H1 bar and only returned to the zone the next day, which Kevin traded anyway: see DIAGNOSIS s5).

## Tested and rejected (TRAIN, on top of C1-C3 unless stated; none adopted)

| tag | variant | trade dir | full | no-trade | bias | FP orders (unmatched) / pair-wk | decision |
|---|---|---|---|---|---|---|---|
| dx_b | `allow_h4_origin` (4H-origin stories, 1H breakout) | 2/24 | 1/18 | 4/4 | 6/10 | 3 (3) / 0.19 | rejected: the extra "match" (D4-1) is a 31 Mar 1H order 190 pips from Kevin's entry (window is 10 days) |
| dx_c | dx_b + `gate_h4_required`=False | 3/24 | 1/18 | 4/4 | 6/10 | 8 (7) / 0.45 | rejected |
| dx_d | `enable_engulf_model` | 1/24 | 1/18 | 4/4 | 6/10 | 2 (2) / 0.13 | rejected: no gain (the bias gate still applies; the AUDJPY engulf trades need their own bias path) |
| dx_e | `zone_htf_gate`=False | 1/24 | 1/18 | 4/4 | 6/10 | 2 (2) / 0.13 | rejected: no gain |
| dx_f | h4-origin + gate `2of3` (>=2 of W,D,4H) | 7/24 | 1/18 | 2/4 | 8/10 | 15 (13) / 0.83 | rejected: FP x6, no-trade check fails |
| dx_g | h4-origin + gate `none` (storyline only) | 12/24 | 3/18 | 1/4 | 8/10 | 28 (25) / 1.60 | rejected: diagnostic ceiling of the alignment gate |
| dx_h | dx_g + zone-KL gate + engulf | 13/24 | 3/18 | 1/4 | 8/10 | 32 (29) / 1.85 | rejected |
| dx_i | dx_g + zone gate off, min_rr 2, caps 40/60 | 16/24 | 5/18 | 1/4 | 8/10 | 57 (49) / 3.13 | rejected: "everything relaxed" ceiling |
| dx_m | (after C5) `cancel_target_first`=False | 5/24 | 3/18 | 4/4 | 6/10 | 8 (5) / 0.32 | rejected: D3-3 still unfilled (daily-limit cancel), global fills +5% |
| dx_l | (after C5) T1-tag on CLOSE instead of wick | 5/24 | 3/18 | 4/4 | 6/10 | 8 (5) / 0.32 | rejected: no effect |

(dx_b-dx_i were run before C5; the ranking by recall/precision is what matters.) Raw per-run TRAIN summaries are regenerated by
`python3 -m kk2.replay.exp TAG 'JSON'`; `out/*dx_*` scratch files were deleted.

## Non-behavioural changes

- `StoryEngine.live`: loops iterate non-terminal machines only; `pivots_before()` windows the pivot scan to the last 300 L-TF closes.
  Verified bit-identical orders/trades/machine states/direction logs on EURGBP, CADCHF, USDCAD, EURUSD against the previous engine; 20x faster (full pair 30s -> 2s).
- `allow_h4_origin` used to crash (`KeyError: '1H'`, no 1H level book) and had no entry TF; fixed (4H stories enter on 1H). Still default off.
- `diagnose_trace.py` (append-only debug trace, `verify_same()` asserts identical orders/trades/rejects), `diagnose.py`, `diagnose_table.py`, `zone_find.py`,
  `bars_view.py`, `exp.py`, `fp_global.py`: analysis tooling, no engine effect.

## Hold-out aggregate (single run, `--tag final`)
trade dir 3/13, full 2/9, no-trade 2/4, bias 2/6, FP 0.93 unmatched orders/pair-week (TRAIN: 5/24, 3/18, 4/4, 6/10, 0.32).


---

# WHY_NOT_ALIGNED session (TRAIN validation, no behavioural change adopted)

See `WHY_NOT_ALIGNED.md` (qualitative study of all trade records, train + hold-out read) and `SETUP_MATCH.md` (tier-2 definition, frozen before scoring).
Added (default OFF, behaviour of DEFAULT unchanged, 55 tests pass): `Params.t8_done` (False = CONFIRMED storyline is not set DONE by a final-target tag),
`gate_mode` `HTF` / `HTFM` (W agrees and M does not oppose; D/4H free), `kk2/replay/setup_score.py` (tier 1 / tier 2 / tier 2b scorer),
`kk2/engine/tests/test_why_not_aligned.py`. TRAIN only (hold-out not run again), 15.67 pair-weeks, baseline = C5:

| variant | trade dir /24 | full /18 | tier 2b /24 | no-trade /4 | bias /10 | FP unmatched orders / pair-wk | decision |
|---|---|---|---|---|---|---|---|
| baseline (C5) | 5 | 3 | 4 | 4/4 | 6/10 | 0.32 | keep |
| gate_mode HTF | 7 | 4 | 4 | 4/4 | 4/10 | 0.70 | rejected: bias worse, FP x2 |
| t8_done False | 5 | 2 | 4 | 4/4 | 7/10 | 0.70 | rejected: loses a full match, FP x2 |
| HTF + t8 off | 7 | 3 | 5 | 4/4 | 5/10 | 1.02 | rejected |
| mrb_swing_n 1 | 6 | 2 | 6 | 3/4 | 5/10 | 0.77 | rejected: no-trade check fails |
| mrb 1 + HTF | 6 | 3 | 4 | 3/4 | 6/10 | 1.08 | rejected |

Setup-level scoring (final engine): TRAIN tier1 3/24, tier2 3/24, tier2b 4/24; HOLD-OUT aggregate (re-score of existing output) 2/13, 2/13, 3/13.
No fix met the "course-backed and TRAIN-validated without precision loss" bar, so the engine defaults are unchanged.


---

# COUNTER_TREND session (spec/05; all additions default OFF, defaults bit-identical)

See `COUNTER_TREND_REPORT.md`. Added `gate_mode="counter_trend"` (separate CT ladder, `ladder` / `f_counter_trend` on every order and trade, per-ladder daily limits and setup bookkeeping), `use_2h` (2H bars and entries), `engulf_bias` (EB) and `retest_bos` (RB) modules (`kk2/engine/ladders.py`), trade flag `ambiguous` (same-bar stop+target), `ct_eval.py`, 22 new tests (77 pass). Result: no ladder is adopted (TRAIN recall gains cost 3-4x false positives and the no-trade check; no edge over with-trend on 26 pairs; HOLD-OUT contaminated). Engine defaults unchanged.


---

# Verification audit (spec vs code): engine change

Full findings: `VERIFICATION.md`. Branch claude/cool-turing-kmlmlq. `kk2/engine/tests`: 77 -> 84 tests (`test_verification.py`), all pass.

| id | change | evidence | effect (default engine, 4 pairs CADCHF/EURUSD/GBPAUD/USDJPY) |
|---|---|---|---|
| V1 | `cancel_gap_beyond_stop` default False -> True. A limit whose bar opens at/beyond the stop is cancelled; the legacy path filled at the open and booked a "stop" at the stop price = phantom +1.00R | fixture (long and short) + 4 phantom wins in the 186 baseline trades; same defect reported in PROFITABILITY.md but default never flipped | trades 186 -> 184, mean R +0.2559 -> +0.2261 (CADCHF 56/-0.320 -> 56/-0.355, EURUSD 45/+0.883 -> 43/+0.878, GBPAUD 37/+1.327 -> 37/+1.273, USDJPY unchanged 48/-0.486) |

No other engine or parameter change. Reports/caches produced before this entry used the legacy default.


---

# Component validation (kk2/replay/VALIDATION.md): opt-in engine changes, defaults bit-identical

Truth set 85 items, 50/50 split A (43) / B (42). Both changes default OFF; `python3 -m pytest kk2/engine/tests` 95 pass (11 new in `test_component_validation.py`).

| id | change | evidence | before -> after (component scores, all items) | decision |
|---|---|---|---|---|
| C6 | `Params.oc_gap_atr` (0 = off; `CT_FIX` preset uses 0.12): OC pair tolerance = max(pct, k x ATR14) | gaps of 0.09-0.12 ATR14 in three drawings (AUDJPY 2025-04-04, CADJPY 2025-10-01, EURGBP 2026-01-07) | level recall 15/17 -> 17/17 (A 7/9 -> 9/9; B 8/8 -> 8/8); engine levels 530 -> 589; level precision lift 14.5x -> 12.6x; tap/bias/swing unchanged | opt-in, not default (replay not re-run) |
| C7 | `Params.dir_protected` (False = off): an opposite break flips direction only past the protected swing, else CHOCH | sticky weekly/monthly bias (EURGBP W, USDCAD M) | bias k2 21/23 -> 19/23 (A 10/12 -> 9/12; B 11/11 -> 10/11) | rejected; flag kept, not in `CT_FIX` |

Engine defaults and replay hold-out are untouched.


---

# ENGINE_ALIGNMENT session: findings from Kevin's real Telegram trades as params (all default OFF / neutral)

Full write-up and variant table: `kk2/telegram/ENGINE_ALIGNMENT.md` (script `kk2/telegram/align_eval.py`). Tests: `kk2/engine/tests/test_engine_alignment.py` (13 new; 108 pass).
DEFAULT signals/trades verified bit-identical before/after on EURUSD, GBPJPY, AUDCAD (default and counter_trend), apart from the new `f_align_score` column.

| id | param(s) | what | evidence (kk2/telegram/REPORT.md) |
|---|---|---|---|
| E-a | `gate_mode="grade"`, `min_align_score` (0) | alignment becomes a grade: a storyline passes when >= min_align_score of M/W/D/4H agree (0 = no filter); every order stores `flags.align_score` (count of agreeing stack TFs) in every gate mode | full W+D+4H alignment in 27% of his trades; STORY_GATED 86/243 |
| E-b | `d_confirm_h1`, `h1_confirm_grade_steps` (1) | a D storyline can also be confirmed by an H1 close beyond the H1 breakout reference (anchored at the first H1 tap of K inside the rejection candle, same-candle -> R2), grade one step lower, flag `h1_confirm`; same-period H1 breaks found retroactively at the D close (all bars closed) | 48 trades PENDING on the 4H breakout; he enters on 1H/15m BOS/retest |
| E-c | `target_mode` (nearest / first_ok / story), `target_max_rr` | instead of relaxing min_rr: first_ok = nearest candidate (fresh B-TF level or un-swept B/L swing) that pays >= min_rr; story = the storyline's final target when it pays, else first_ok; flag `target_kind` | min_rr is the largest blocker (39); his RR median 8.5, target 76 pips vs engine 48 |
| E-d | existing `stop_buffer_min_pips`, `stop_min_total_pips` | stop = origin wick + buffer (unchanged code); variants only, distribution vs his reported | his FX median stop 8.9 pips |
| E-e | `partial_r`, `partial_frac` (0.5), `be_r` | in-engine partial + break-even: current stop checked first, partial/BE triggers ignored on the fill bar, BE effective from the next bar; trade rows gain `partial`, `stop_frac` | 58% of his losers reached >= 1R first |
| E-f | `opp_block_r` | spec/02 4.3 hard block: skip an order when a FRESH opposing D/W/M level lies between entry and target within opp_block_r R | REPORT rec 5 (level significance); PROFITABILITY s3 diagnostic |

### ENGINE_ALIGNMENT results (`kk2/telegram/ENGINE_ALIGNMENT.md`, `align_eval.json`)

Pre-registered rule (align_eval.py docstring): a default changes only if a variant beats the old default on TRAIN chance-adjusted coverage (HAD_IT minus direction-flipped) AND TRAIN net mean R, and both again on TEST (run once).

| variant | TRAIN adj cov | TEST adj cov | TRAIN net R | TEST net R | ALL net R [month CI] | decision |
|---|---|---|---|---|---|---|
| old default (nearest target) | -5 | +3 | -0.198 | -0.155 | -0.188 [-0.380, +0.048] | - |
| `target_mode="story"` | +1 | +15 | -0.183 | -0.1545 | -0.176 [-0.352, +0.017] | **adopted as DEFAULT** (rule passed; profit side is a tie, +0.0008 R on TEST; trade-through TEST -0.439 vs -0.286) |
| `target_mode="first_ok"` | +1 | +15 | -0.195 | -0.164 | -0.188 | rejected (TEST net) |
| `stop_buffer_min_pips=2` | -3 | +3 | -0.179 | -0.092 | -0.158 | rejected (TEST coverage not above) |
| TRAIN combination grade2+story+buf2+block3 | +1 | +19 | -0.116 | -0.310 | -0.163 | rejected (TEST net) |
| gate grade0/2/3, d_confirm_h1, partial/BE (p1be1, p2be2, be3), opp_block_r=3, ct | see ENGINE_ALIGNMENT.md | | | | all negative net | rejected on TRAIN |

**DEFAULT change: `target_mode` "nearest" -> "story".** New preset `PRE_ALIGN = replace(DEFAULT, target_mode="nearest")`; `LEGACY` and `CT_FIX` pin "nearest".
Every earlier report script (`profit_eval.py`, `ct_eval.py`, `run_replay.py`, `diagnose_trace.py`, `fp_global.py`, `component_eval.py`, `telegram/engine_run.py`) now imports `PRE_ALIGN as DEFAULT`, so their committed numbers reproduce unchanged.
Engine tests: 108 pass (the integration no-lookahead tests now run the new default).

## ENGINE_M15 (`kk2/telegram/ENGINE_M15.md`, `m15_eval.py`)
- Engine accepts M15 bars (base detection, off-session Sunday pre-open bars dropped, H1 from UTC-hour buckets, higher TFs unchanged). `exec_tf="1H"` reproduces the H1-file engine exactly (all 26 pairs, 1,341 PRE_ALIGN trades); default execution on M15 bars (stop-first on a same-M15-bar stop/target, flagged).
- New presets TAUGHT (4H+2H), TAUGHT_1H (+1H), TAUGHT_LTF (+`ltf_refine`, engine/refine.py). XAUUSD pip/stop class. DEFAULT behaviour on H1 input unchanged; `target_mode` stays `story`.
- Result: primary (TAUGHT, story) net −0.217 R [−0.366, −0.064], 1,801 trades; coverage TRAIN −3, TEST +17. Neither 1H nor ltf_refine passes the TRAIN rule. No default changed.
