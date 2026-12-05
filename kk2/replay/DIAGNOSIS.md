# Why kk2 misses Kevin's shown trades (TRAIN only)

Scope: 25 TRAIN trade records (24 scorable; WR2-H2 has no direction; 5 XAUUSD records have no price data), 45 TRAIN records overall.
Hold-out per-record outcomes were never opened. Method: `diagnose_trace.py` runs a line-for-line copy of `Engine.run` with append-only logging
(storyline transitions + causes, entry attempts + reject reasons, alignment direction log, structure breaks). `--verify PAIR` asserts it yields
identical orders to the plain engine. `diagnose_table.py` prints the first blocking gate per record at Kevin's fill time.
Evidence = transcripts under knowledge-base/videos/asm-* and frames in kk_frames.

## 1. Blocking gates on the legacy engine (24 scorable TRAIN trades; 0/24 matched)

| group | cause | n | records |
|---|---|---|---|
| G1 | aligned, storyline killed at creation by T6/N6 | 4 | D4-1, D5-7, D6-1, KL-E3 |
| G2 | aligned storyline, entry geometry rejected | 3 | D3-3 (min_rr 4.0 + 5-pip buffer), HF-B2 (HTF-zone gate defined on the weekly rejection candle, 14 rejects), WR-A5 (stop_cap x9 / zone_used) |
| G3a | alignment gate fails: different method / lesson illustration | 6 | AM-2b, AM-2c, TD-E2, TR-A2b, TR-A2d, VD-V7 |
| G3b | alignment gate fails: 4H-origin student-review scalps, lower-TF entry | 7 | TRS1-G/K/S, TRS2-AU/EJ/NZ, D5-6 |
| G3c | explicit counter-trend trade | 1 | D5-3 |
| G3d | MRB direction lag / mismatch | 3 | WR2-E4, WR2-G4, WR2-G5 |

Secondary: 11 of 24 trades are entered on 15m/30m/2H, below the H1 data floor (H1-resolution limit). 17/24 fail the alignment gate at Kevin's fill.

## 2. Classification and evidence

- **Engine bug (G1, 4 + D3-3/HF-B2 partly): T6/N6.** `target_ref` for the "target tagged before breakout -> IDLE" rule was the nearest fresh level or
  un-swept swing, usually inside the rejection candle's own range (3-5 pips from K). 9,640/19,919 D, 1,135/2,302 W, 209/478 M machines died at creation.
  Kevin: asm-trade-review [1766-1779s] "price already tap, so we cannot consider this as the liquidity"; asm-building-a-bias [2822-2862s] the rule concerns a target made after a breakout.
  Fixed (C1). Ever-confirmed machines D 6,446 -> 11,177, W 665 -> 1,203, M 152 -> 247.
- **Over-strict spec (G2): stops.** spec/04 S1-S3 add max(5 pips, 0.5 x zone) beyond the wick. Course shows the stop at the origin wick: frame asm-day-3/f_00372.jpg
  (CADCHF 4H, entry .57507 stop .57586 TP .57198, RR 3.91); asm-day-3 [421-433s] 5 pips is a stop-length floor, not a buffer. Offsets of 4H matches: +1.4p, -1.5p, +1.3p. Fixed (C2).
- **Over-strict spec: min_rr 4.0** (spec/04 s7) contradicts spec/04 s5.2 (shown trades 3.81-3.91; Kevin: "almost one ratio four", asm-day-3 [364-376s]). Fixed to 3.5 (C3).
- **Mis-specified: HTF zone gate** (spec/04 s2.1.4/2.6). Only "inside B rejection candle" was implemented; Kevin checks the next-higher-TF key level
  (asm-how-to-find-good-setup [972-1031s]). Added (C4); neutral on TRAIN but corrects HF-B2's 14 rejects at the gate.
- **Mis-specified: entry target book** (spec/03 s7 T3, spec/04 s5.1). Target is the next key level of the storyline TF; the engine also searched dense L-TF levels,
  so T1 sat 0-3 pips from entry (D6-1 RR 0.05). Fixed (C5), which unlocked D4-1, D5-7, D6-1, WR-A5.
- **Different method (G3a, 6):** asm-trade-review [462-492s] ("sweep as a bias and fully bullish engulfing") for the AUDJPY trades; the engulf model alone did not help because
  the bias gate still applies. Needs a separate bias path.
- **Student-review 4H-origin scalps (G3b, 7):** asm-trade-review-session-part-1 [930-1016s, 2351-2367s] "building from 4H not daily"; entries on 1H and lower. `allow_h4_origin`
  is implemented (and its crash fixed) but gains only 1 spurious match.
- **Counter-trend (G3c):** D5-3, asm-day-5 [399-502s]. Out of the engine's scope by design.
- **MRB lag (G3d, 3):** asm-day-6 [591-652s]; asm-weekly-recap-2 [1191-1204s] states alignment on 3D and 1D stacks the engine does not model. Re-test of MRB definition proposed.
- **H1-resolution limit:** 11 records enter on 15m/30m/2H; D3-3 engine RR 3.58 vs Kevin 3.91 (entry/stop 1.7-1.9 pips off the chart).
- **Open counter-example:** D3-3's order is CANCELLED_TARGET_FIRST (price ran to the target right after the break; Kevin traded on the retest the next day), contradicting spec/04 s2.1.5 / BB 2822.
  Disabling the cancel gave CANCELLED_LIMITS, not a fill, so no change was adopted.

## 3. Results (TRAIN)

| step | trade dir /24 | full /18 | no-trade /4 | bias /10 | FP unmatched orders / pair-wk |
|---|---|---|---|---|---|
| legacy | 0 | 0 | 4 | 4 | 0 |
| +C1 N6 | 0 | 0 | 4 | 6 | 0.13 |
| +C2 stops | 0 | 0 | 4 | 6 | 0.13 |
| +C3 min_rr 3.5 | 1 | 1 | 4 | 6 | 0.13 |
| +C4 zone gate | 1 | 1 | 4 | 6 | 0.13 |
| +C5 B-only targets | 5 | 3 | 4 | 6 | 0.32 (2 filled = 0.13) |

Global frequency (aggregate, 19 TRAIN pairs, 3,887 pair-weeks): orders/pair-week 0.062 -> 0.793, fills 0.031 -> 0.259 (about 12x legacy volume, roughly 5 fills a week across the 19 pairs).
FP stays below one unmatched order per two pair-weeks; flagged honestly as a large relative increase from near zero.

## 4. Ranked proposals (by TRAIN misses fixed)

1. C1 N6 fix (adopted): unblocks the 4 G1 records and raises bias 4/10 -> 6/10.
2. C5 B-only entry targets (adopted): +4 trades (the largest single trade gain).
3. C2+C3 stop buffer and min_rr (adopted): +1 (D3-3).
4. C4 next-TF zone gate (adopted, TRAIN-neutral, course-backed).
5. Alignment-gate relaxations: gate `none` + h4-origin reaches 12/24 but no-trade 1/4 and FP 1.6/pair-week; `2of3` 7/24, no-trade 2/4, FP 0.83. Not adopted: precision cost. The gate is the main recall limiter (17 of 24).
6. 2H/30m/15m data for the 11 lower-TF records (data work, not engine).
7. Separate bias path for the sweep + engulf model (6 records).
8. Re-test the MRB definition / 3D stack (3 records).
9. Target minimum distance and 2H refinement; stop cap vs 2H refinement (D4-1 4H stop 20.6 pips, Kevin refined to 2H 15.2 pips).
10. Revisit the target-first cancel rule (D3-3 counter-example).

## 5. Residual blockers

Alignment gate (17), sub-H1 entry timeframes (11), differing bias model (6), D4-1's match is weak (a 1H order, not Kevin's 4H entry). The rejected experiments and their numbers are in CHANGES.md.

## 6. Hold-out aggregate (run once, recorded as-is; per-record outcomes not read)

| metric | TRAIN | HOLD-OUT |
|---|---|---|
| trade dir | 5/24 | 3/13 (23%) |
| trade full entry | 3/18 | 2/9 (22%) |
| no-trade pass | 4/4 | 2/4 (50%) |
| bias (engine storyline dir) | 6/10 | 2/6 (33%) |
| FP unmatched orders / pair-week | 0.32 | 0.93 (9 unmatched of 11; 0.1 filled) |

Hold-out trade recall (23%) is similar to TRAIN (21%), so the C1-C5 gains do not look overfit on recall; the no-trade pass (50%) and FP rate (0.93) are worse than TRAIN, a precision weakness to address next.
