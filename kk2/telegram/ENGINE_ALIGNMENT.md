# Aligning the kk2 engine to Kevin's real Telegram trades (H1 test)

Inputs: the findings in `REPORT.md` (308 distinct trades; 243 FX trades with an entry), H1 prices of 26 FX pairs (2022-12 to 2026-11), and the kk2 engine.
Script: `python3 -m kk2.telegram.align_eval` (about 16 min cold). Outputs: `align_eval.json` and `align_eval_tables.md` (every number below comes from them).
Engine changes: params in `kk2/engine/params.py`, tests in `kk2/engine/tests/test_engine_alignment.py`, log in `kk2/replay/CHANGES.md` (ENGINE_ALIGNMENT section).

## Verdict

- **Coverage of his trades: above chance only in the later half (TEST).** No variant gets above chance on TRAIN.
  - On TRAIN the best chance-adjusted coverage is +1 trade out of 121 (CI includes 0).
  - On TEST, using farther targets instead of a lower `min_rr` (`story` / `first_ok`) gives 19/122 matches against 4 with the direction flipped: +15, CI [+6, +24]. The old default gives 6 vs 3 (+3, CI [-3, +9]).
  - The TRAIN-chosen combination (grade2 + story + buf2 + block3) reaches 26/122 vs 7 on TEST: +19, CI [+9, +29].
  - TRAIN and TEST cover different months of his trading, and only TEST shows the effect, so this is a modest result, not a robust one.
- **Positive expectancy: no.** No variant has positive net expectancy over the full history.
  - Every variant's net mean R (mid spread + slippage) is negative. The best is `floor7` at -0.113, CI [-0.315, +0.142], and its CI still includes 0.
  - Every gross CI includes 0.
  - No variant beats the random-time control on TEST.
  - The combination beats the random-time control on TRAIN (+0.177 R, CI [+0.046, +0.323]), but that is where it was selected. On TEST the margin is +0.063, CI [-0.137, +0.309], and its net mean R falls to -0.310, CI [-0.511, -0.061]. The TRAIN result does not hold up out of sample.
- **One default changed: `target_mode` is now `"story"` (was `"nearest"`).** This follows the rule I wrote down before running anything, and the change passed both TRAIN and TEST.
  - The coverage gain is real.
  - The profit side passed only by a tie: TEST net R -0.1545 vs -0.1553, a difference of +0.0008 R.
  - With the trade-through fill rule, `story` is worse on TEST (-0.439 vs -0.286).
  - The engine stays unprofitable with this change. The preset `PRE_ALIGN` restores the old default, and every earlier report script now imports it so those reports still reproduce.
- **Main limit: the missing sub-H1 data** (see the last section). About 55% of his entries, his 5-15 pip stops and his exit management all sit below the H1 bar, so this data cannot resolve them.

## Method (fixed before any run; see the docstring of `align_eval.py`)

- **TRAIN/TEST split:** the same as `compare.py`. His FX trades with an entry are split at the median first-post time, 2025-12-02 09:20 UTC: 121 TRAIN trades and 122 TEST trades. Engine trades are split by entry time at the same cut: TRAIN is 2022-12 to 2025-12, TEST is about 11 months.
- **Coverage:** this is `compare.py`'s HAD_IT test. It counts an engine order in his direction, created in the 5 days up to his first post, whose entry is within max(his stop, 5 pips) of his entry.
  - Chance control: the same test with his direction flipped.
  - adj = HAD_IT - flipped, with a bootstrap CI over trades.
  - This reproduces `compare.json` exactly for the old default (2 + 6 matched, 10 in the control).
- **Profitability:** all trades of the variant over 26 pairs, using the `profit_eval.py` rules:
  - `cancel_gap_beyond_stop` on, stop first when the stop and the target fall in the same bar, touch fill;
  - a second engine run with `fill_through_pips=1.0` (the trade-through fill rule);
  - mid spread by pair class plus 0.5 pip slippage on stop exits (on the remaining fraction after a partial);
  - 95% CI from a month-cluster bootstrap.
  - This reproduces `PROFITABILITY.md` for the old default: 1,341 trades, gross +0.040, net -0.188.
- **Random-time control:** 50 draws per trade, same pair, entry at the open of a random H1 bar within ±30 days, random direction, same stop in pips, same RR and the same partial/break-even rule. The table reports engine R minus control R.
- **Selection, on TRAIN only:**
  - A variant is coverage-supported if its TRAIN adj is above the old default's.
  - It is profit-supported if its TRAIN net mean R is above the old default's.
  - A default changes only if a variant is both on TRAIN and both again on TEST.
  - Combination: per family, the best coverage-supported member (exits: the best by net R).

## Variants

Columns are coverage as HAD_IT vs flipped → adj [95% CI], and net mean R [95% month-cluster CI] (gross for the column that says so). "Supported" is the TRAIN-only test.

| variant | what | TRAIN coverage | TEST coverage (once) | trades | TRAIN net R | TEST net R (once) | ALL gross R | ALL net R | ALL net, trade-through | engine − random time (ALL, gross) | TRAIN supported cov / profit |
|---|---|---|---|---|---|---|---|---|---|---|---|
| default (`PRE_ALIGN`) | WD4 gate, nearest target | 2 vs 7 → −5 [−11, +1] | 6 vs 3 → +3 [−3, +9] | 1,341 | −0.198 [−0.376, −0.009] | −0.155 [−0.678, +0.642] | +0.040 [−0.147, +0.265] | −0.188 [−0.380, +0.048] | −0.306 | +0.107 [−0.078, +0.331] | − |
| ct | existing counter-trend ladder (REPORT rec 3) | 8 vs 10 → −2 | 14 vs 4 → +10 [+2, +19] | 3,175 | −0.240 | −0.195 | −0.009 | −0.230 [−0.348, −0.096] | −0.367 | +0.086 [−0.031, +0.220] | yes / no |
| (a) grade0 | `gate_mode=grade`, no minimum | 9 vs 13 → −4 | 21 vs 8 → +13 [+2, +24] | 3,746 | −0.230 | −0.199 | −0.011 | −0.222 [−0.334, −0.087] | −0.316 | +0.083 | yes / no |
| (a) grade2 | ≥2 of M/W/D/4H agree | 8 vs 11 → −3 | 18 vs 9 → +9 [+0, +19] | 3,359 | −0.240 | −0.270 | −0.034 | −0.247 | −0.330 | +0.067 | yes / no |
| (a) grade3 | ≥3 agree | 5 vs 10 → −5 | 12 vs 7 → +5 | 2,083 | −0.253 | −0.247 | −0.029 | −0.251 | −0.369 | +0.064 | no / no |
| (b) h1 | WD4 + H1 break confirms D stories | 1 vs 7 → −6 | 7 vs 3 → +4 | 1,387 | −0.213 | −0.200 | +0.019 | −0.210 | −0.314 | +0.106 | no / no |
| (b) grade2_h1 | grade2 + H1 confirm | 5 vs 12 → −7 | 18 vs 12 → +6 | 3,690 | −0.230 | −0.338 | −0.039 | −0.256 | −0.334 | +0.067 | no / no |
| (c) first_ok | next liquidity that pays min_rr 3.5 | 8 vs 7 → +1 [−7, +9] | 19 vs 4 → +15 [+6, +24] | 2,512 | −0.195 | −0.164 | +0.008 | −0.188 [−0.320, −0.043] | −0.288 | +0.110 | yes / yes |
| **(c) story** (new default) | storyline final target, else first_ok | 8 vs 7 → +1 [−7, +9] | 19 vs 4 → +15 [+6, +24] | 2,537 | −0.183 [−0.359, +0.015] | −0.154 [−0.589, +0.363] | +0.022 [−0.148, +0.211] | −0.176 [−0.352, +0.017] | −0.313 | +0.123 [−0.039, +0.303] | yes / yes |
| (d) buf2 | stop = origin wick + 2 pips | 2 vs 5 → −3 | 6 vs 3 → +3 | 1,261 | −0.179 | −0.092 | +0.045 | −0.158 | −0.258 | +0.149 | yes / yes |
| (d) floor7 | stop length ≥ 7 pips | 2 vs 7 → −5 | 6 vs 3 → +3 | 1,274 | −0.120 | −0.092 | +0.083 [−0.114, +0.326] | −0.113 [−0.315, +0.142] | −0.226 | +0.167 [−0.034, +0.411] | no / yes |
| (e) p1be1 | 50% at 1R, BE at 1R | = default | = default | 1,315 | −0.316 | −0.300 | −0.092 | −0.312 [−0.409, −0.207] | −0.407 | +0.003 | no / no |
| (e) p2be2 | 50% at 2R, BE at 2R | = default | = default | 1,326 | −0.268 | −0.296 | −0.052 | −0.274 | −0.364 | +0.034 | no / no |
| (e) be3 | BE at 3R (REPORT rec 6) | = default | = default | 1,350 | −0.233 | −0.188 | +0.006 | −0.223 | −0.327 | +0.083 | no / no |
| (f) block3 | skip if a fresh opposing D/W/M level lies within 3R | 1 vs 5 → −4 | 6 vs 2 → +4 | 1,092 | −0.198 | +0.040 [−0.585, +0.942] | +0.096 | −0.143 | −0.255 | +0.194 [−0.041, +0.476] | yes / no |
| **TRAIN combination** | grade2 + story + buf2 + block3 | 12 vs 11 → +1 [−8, +10] | 26 vs 7 → +19 [+9, +29] | 4,112 | −0.116 [−0.254, +0.035] | −0.310 [−0.511, −0.061] | +0.034 | −0.163 [−0.284, −0.027] | −0.231 | +0.150 [+0.040, +0.280]; TRAIN +0.177 [+0.046, +0.323], TEST +0.063 [−0.137, +0.309] | yes / yes |

Pre-registered rule applied to TEST:
- **story:** coverage +15 > +3 and net −0.1545 > −0.1553. **Adopted**, with the caveats in the verdict.
- **first_ok:** net −0.164 < −0.155. Not adopted.
- **buf2:** coverage +3, which is not above +3. Not adopted.
- **combination:** net −0.310. Not adopted.

The "coverage-supported" bar is low because the old default's TRAIN adj is −5. Several variants (buf2, block3) pass only because their flipped control dropped by 2 trades, which is noise.

## Per finding

**(a) Alignment as a grade.** `flags.align_score` (how many of M/W/D/4H agree) is now stored on every order.
- With `gate_mode=grade` and no minimum, the engine's orders closely match his own trades.
  - His trades at post time, by number of agreeing TFs (0/1/2/3/4): 4/13/30/37/17%.
  - grade0 orders: 4/16/33/31/15%.
- Dropping the filter raises coverage on TEST (+13, CI [+2, +24]) but not on TRAIN (−4).
- It costs about 0.03 R per trade (net −0.222 vs −0.188), from 2.8× as many trades.
- The score does not rank outcomes. TRAIN net R by score 0/1/2/3/4 is −0.07/−0.18/−0.27/−0.19/−0.31; TEST is +0.05/+0.04/−0.24/−0.42/−0.02. Full alignment is not better.
- This matches his own data: his outcomes do not depend on gate status. The grade describes him; it is not an edge.

**(b) H1 breakout confirming a D storyline.**
- It confirms 13% of orders under WD4 and 18% under grade2.
- It did not raise coverage: TRAIN 1 vs 2 under WD4; grade2_h1 gives 5 vs 8 on TRAIN and +6 vs +9 on TEST, because the control rose from 9 to 12.
- Its trades are not better. Under WD4, h1-confirmed trades score −0.212 vs −0.213 on TRAIN and −0.403 vs −0.160 on TEST.
- His actual confirmation is a 15m/1H break-and-retest. An H1 close is the closest the data allows, and it adds orders at prices that are not his.

**(c) Farther target instead of a lower min_rr.**
- This is the one change that moves coverage: TRAIN 2 → 8 matched while the control stays at 7, and TEST 6 → 19 while the control goes from 3 to 4.
- Why it works: the nearest target used to fail `min_rr` (the largest blocker), so those orders were never placed. Keeping min_rr at 3.5 and aiming at the storyline's final target, or the next liquidity that pays it, places them.
- Planned RR now matches his: `story` gives a median of 8.0 (p25 5.1, p75 14.7), against his median of 8.5 (6.4-10.9).
- Expectancy is unchanged within noise: net −0.176 vs −0.188.
- `story` trades whose target is the storyline target do best: TRAIN −0.135, TEST −0.043. The "further" fallback is the weakest part: TRAIN −0.43.
- This was the one variant change, apart from the combination, that met both pre-registered tests. Hence the new default.

**(d) Stop sizing: origin wick + buffer.**

| stop pips | p10 | p25 | p50 | p75 | p90 | ≤10 | ≤15 |
|---|---|---|---|---|---|---|---|
| his FX stops (n=197) | 5.3 | 6.3 | 8.9 | 12.3 | 15.5 | 60% | 88% |
| old default engine orders | 5.0 | 5.5 | 8.5 | 13.3 | 18.1 | 59% | 81% |
| buf2 | 5.0 | 6.3 | 9.4 | 14.0 | 18.5 | 54% | 79% |
| floor7 | 7.0 | 7.0 | 9.0 | 13.7 | 18.3 | 56% | 79% |
| story (new default) | 5.0 | 6.2 | 9.9 | 14.7 | 19.0 | 51% | 76% |

- The engine's median stop already matches his. It has more stops sitting at the 5-pip floor and a fatter tail above 15 pips (the engine's cap is 20, and he rarely goes above 15).
- On matched trades (HAD_IT), the engine's median stop is 6.0 pips vs his 6.8 under the old default, and 10.0 vs 7.8 under story.
- Wider stops (buf2, floor7) improve net R, mostly by cutting the spread cost: floor7 is −0.113 vs −0.188 net, within noise. They do not raise coverage. No change was adopted.
- The decisive factor is his 15m/30m origin candles, which H1 cannot produce (REPORT rec 1).

**(e) Exit management: partial + break-even vs a single target**, implemented in the engine.
- Bar rules: the stop is checked first; partial and break-even triggers are ignored on the fill bar; a break-even move applies from the next bar.
- Every partial/BE rule is worse than the single target:

  | rule | net mean R |
  |---|---|
  | single target | −0.188 |
  | 50% at 1R + BE | −0.312 [−0.409, −0.207] |
  | 50% at 2R + BE | −0.274 |
  | BE at 3R | −0.223 |

- None beats its own random-time control with a CI that excludes 0 (margins +0.003 to +0.083 R).
- This agrees with his own data: on his clean pre-trade sample, his far targets beat banking at 1-5R.
- Under these bar rules the "58% of losers reached 1R" pattern does not become profit. Within an H1 bar, the 1R touch and the stop cannot be ordered: the optimistic bound in PROFITABILITY s4 differs by 0.5-0.7 R.

**(f) Other REPORT recommendations that H1 can observe.**
- **Spec/02 4.3 hard block into a fresh opposing D/W/M level** (`opp_block_r=3`):
  - TRAIN net R is unchanged (−0.198), so it is not profit-supported, and it is coverage-supported only through noise.
  - TEST is +0.040, CI [−0.585, +0.942]. That is the only positive TEST net R, but it was not selectable on TRAIN.
- **Rec 3 (counter-trend ladder as the default):** in the table as `ct`. Coverage improves on TEST (+10) but net R is worse (−0.230).
- **Rec 7 (XAU pip class):** not implemented. There is no XAUUSD H1 file among the 26 pairs, so it cannot be tested here.
- **Rec 8 (do not tune grade weights):** followed. No weights were changed.

## What remains blocked by the missing sub-H1 data

1. **About 55% of his entries are on 5m-30m.**
   - The engine builds entry zones and stops only on 1H/4H origin candles. His 15m zones, and the 5-10 pip stops attached to them, cannot be produced.
   - Coverage therefore stays at 2-21% of his trades per half, even when it is above chance.
   - Spec 04 s2.3 (lower-TF breakout entry) and s2.6 (15m/30m refinement) remain deferred.
2. **His confirmation step (15m/1H break and retest) can only be approximated by an H1 close** (finding b). The approximation adds orders at the wrong prices.
3. **Fills and exits inside the hour.**
   - With 5-10 pip stops, the fill bar and the 1R/stop ordering decide the result.
   - The touch vs trade-through gap is 0.07-0.14 R per trade.
   - The partial/BE question cannot be answered: the bounds differ by 0.5-0.7 R.
4. **Costs relative to his stop size.** At 9-pip stops, 1-1.5 pips of spread costs 0.15-0.2 R. Whether his broker feed and fills differ by 1-3 pips cannot be checked without tick or M1 bid/ask data.

Next step, unchanged from REPORT/PROFITABILITY: add M1 (or M15 plus M1) bid/ask data for 2024-2026, implement 15m/30m zones (04 s2.3/2.6), and re-run this exact script. The pre-registered rules and the TRAIN/TEST cut stay the same.
