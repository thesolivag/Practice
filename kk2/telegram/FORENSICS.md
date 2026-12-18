# Forensics: why the kk2 engine does not see Kevin's own setups

The question: at the moment Kevin posted a trade (first_post_time, no lookahead), what had the engine got, and where did it first part from what he drew?

**Sample.** 47 trades:
- **17 pre-trade setups**, from VERIFY_M1: 9 wins and 8 losses.
- **30 live trades.** Each has H confidence and full entry, stop and target. They were picked round-robin over pairs and dates: 13 wins, 17 losses.

**Ground truth.** For every trade, his chart photo (`kevin_photos/<stem>.jpg`) and the posts around it were read. What he drew is recorded per trade in `NOTES` in `forensics.py` (HTF level, tap, breakout, entry, stop, target).

**Scripts:**
- `python3 -m kk2.telegram.forensics dump` dumps each trade.
  - The engine runs on M15 bars that end at or before his post time. It uses `TAUGHT`, the ENGINE_M15 primary model, plus a second run with no alignment gate.
  - Tracing is on.
  - The dump covers:
    - levels per TF with type and fresh state;
    - k=1 close pivots and the last break per TF;
    - every storyline of the last 30 days with its lifecycle events;
    - the alignment state;
    - every entry rejection, with zone, stop, target and reason;
    - the orders.
- `python3 -m kk2.telegram.forensics classify` writes `forensics_classify.json`: the first divergence per trade and the anchor scan.
- `python3 -m kk2.telegram.forensics_eval` writes `forensics_eval.json`.
  - Its protocol was pre-registered in the docstring before any fix config ran.

**Engine changes:**
1. **Debug tracing.** Turned on with `Engine(..., trace=True)`.
   - It is written to `story.trace`, `entry.trace` and `trace_gate`, and does not change behaviour.
   - A test checks that signals, trades and rejects are identical with and without trace, for DEFAULT and TAUGHT.
2. **One new opt-in entry model**, `entry_model="bo_retest"`.
   - It is default-off; tests are in `kk2/engine/tests/test_forensics.py`.
   - Full suite: 130 tests pass.

## Verdict

1. **His entry is a breakout retest of a line-chart swing close. The engine computes that price, then does not trade it.**
   - The storyline's reference swing R (the swing whose close-break confirms the story) is the price he entered at to within a pip at T002, T007, T131, T138, T169, T249, T252, T272, T299 and others.
   - Overall, an engine R in his direction lies within his stop of his entry at 18/47 trades. The flipped-direction control gives 16/47. R is a natural level, not a selective one.
   - At A, the engine's order is a CM origin-body zone. That zone sits 9–300 pips away, or the storyline holding R has already ended.
2. **First divergence: lifecycle 29/47, alignment 12/47.** By the engine's own definitions, a storyline in his direction exists at all 47 trades, and it confirmed at 46 of them (T296 never broke out).
   - **Lifecycle.** In 25 of the 29 lifecycle cases it was closed by T8: the final target was tagged, so the story was DONE before his retest came.
   - **Alignment.** In the 12 alignment cases, the storyline was alive and CONFIRMED in his direction, but the W+D+4H gate failed.
3. **Fixes.**
   - **Best single fix: the alignment gate as a grade.** It requires 2 of M/W/D/4H to agree instead of W+D+4H all agreeing.
     - It is the only config that passes the pre-registered TRAIN rule and holds on TEST.
     - Coverage of his FX trades over the flipped-direction control:
       - TRAIN +7 (was −3);
       - TEST +30 (was +17).
   - **It is still not profitable after costs.**
     - TEST net is −0.268R, CI [−0.48, −0.03].
     - Full history net is −0.079R [−0.19, +0.06].
     - Gross is +0.070R.
     - It is +0.185R [+0.08, +0.31] better than random-time entries.
   - **No edge is claimed.**
4. **Winners recovered.**
   - Alignment as a grade recovers 4 of his 22 winners in the 47-trade sample: T122, T136, T165, T201. It also matches 5 losers.
   - The full stack (lifecycle + BO-retest + graded alignment) recovers 7 winners. The flipped control rises to 10, so that extra recovery is volume, not recognition.

## Aggregate: first point of divergence

Rule (`forensics.first_divergence`; it is applied in pipeline order and the first failing stage is named):
- **level:** no engine level within his stop of his HTF level.
- **story:** no storyline in his direction.
- **breakout:** a storyline exists but never confirmed.
- **lifecycle:** a confirmed storyline in his direction existed but was no longer alive at A.
- **alignment:** an alive CONFIRMED storyline in his direction was blocked by the gate.
- **entry_zone / stop / target / rr:** the entry rejection reason among the zones nearest his entry.
- **match:** the engine had his order (HAD_IT).

| first divergence | pre W | pre L | live W | live L | all W | all L | total |
|---|---|---|---|---|---|---|---|
| storyline lifecycle (story ended before A) | 5 | 4 | 8 | 12 | 13 | 16 | **29** |
|   of which T8 "final target tagged → DONE" | 4 | 4 | 6 | 11 | 10 | 15 | 25 |
|   of which invalidated / replaced only | 1 | 0 | 2 | 1 | 3 | 1 | 4 |
| alignment (alive CONFIRMED story, gate fails) | 4 | 2 | 4 | 2 | 8 | 4 | **12** |
| entry zone (stop cap / zone used) | 0 | 0 | 1 | 0 | 1 | 0 | 1 |
| stop (stop cap) | 0 | 0 | 0 | 1 | 0 | 1 | 1 |
| breakout (no BO before the B close went beyond K) | 0 | 0 | 0 | 1 | 0 | 1 | 1 |
| match: the engine had it | 0 | 2 | 0 | 1 | 0 | 3 | 3 |
| level detection / level type / freshness / tap / rejection | 0 | 0 | 0 | 0 | 0 | 0 | **0** |
| **total** | 9 | 8 | 13 | 17 | 22 | 25 | 47 |

No case diverges before the storyline. The levels he drew from are in the engine's LevelBook (`level_hit` is true for 47/47), and the tap/rejection fires a storyline in his direction in every case.

**Which gate fails** in the 12 alignment cases: W in 7, D in 6, 4H in 5 (several fail more than one). In T149 he says so himself: "Weekly doesn't align with sells yet". He waits for alignment to come and then trades. The gate does not block a single misaligned TF; it blocks unless all three agree.

**Lifecycle in numbers.** Taken over the confirmed storylines of 5 pairs (TAUGHT, full history):
- The median life from confirmation to end is 20 h (p25 8 h, p75 56 h), and 61% end within 24 h.
- End reasons:

  | end reason | count |
  |---|---|
  | final target tagged (T8) | 2,250 |
  | replaced by a same-direction story | 667 |
  | B close beyond K | 326 |
  | opposite story | 194 |

- His retest typically comes 1–5 days after the breakout. At T002, for example, the D story ended at the 4H high 0.5786 before price came back to 0.5731.
- The CM zone the engine would have used is the origin body of the breaking leg. That zone is further back than the broken swing.

## Per trade: what he drew (A) vs what the engine had at A (B)

How to read the columns:
- **A** is his entry as drawn; the full HTF/tap/BO/stop/target notes are in `NOTES`.
- **B, story** gives:
  - the stories alive at A, or how the confirmed ones ended;
  - which gate TF failed;
  - confirmed/created storylines in the last 30 days.
- **B, price** gives:
  - the his-direction storyline R nearest his entry, as `story-id` and distance in pips (+ means the engine is above his entry);
  - the nearest CM zone edge the entry engine evaluated without the gate;
  - the his-direction orders in the 30-day dump.

| id | pair | set | split | A: his entry (photo) | B: story / gate | B: price | first divergence |
|---|---|---|---|---|---|---|---|
| T002 | AUDCHF buy | pre L | TRAIN | BO retest: limit at 0.57311 after the expansion ('LTF confirmation') | ended done_final_target; 2/6 conf | nearest R D451B472 -0p; CM zone 9p; orders 0 | **lifecycle** |
| T004 | AUDUSD sell | pre W | TRAIN | BO retest: sell 0.67581 = the broken range low, after an IDM sweep (dr | alive W91S517,D454S519; gate fails W+D; 4/6 conf | nearest R D454S519 3p; CM zone -; orders 0 | **alignment** |
| T007 | AUDUSD buy | pre W | TRAIN | BO retest on D: limit at the broken daily level | alive M20B516; gate fails D+4H; 1/5 conf | nearest R W90B509 0p; CM zone 26p; orders 1 | **alignment** |
| T009 | GBPUSD buy | pre W | TRAIN | BO retest on D of the July high | ended invalidated_B_close_beyond_K; 1/3 conf | nearest R M20B512 -21p; CM zone 169p; orders 0 | **lifecycle** |
| T086 | GBPAUD buy | pre L | TRAIN | 4H level itself (limit), 'just 1 line on the chart' | ended done_final_target; 2/3 conf | nearest R D632B687 39p; CM zone -; orders 0 | **lifecycle** |
| T110 | USDJPY sell | pre L | TRAIN | limit at the daily key level 148.14 (retest from below) | ended done_final_target/invalidated_by_opposite; 3/4 conf | nearest R W140S754 32p; CM zone 85p; orders 0 | **lifecycle** |
| T112 | XAUUSD buy | pre W | TRAIN | limit at the 4H zone top (BO candle base) | ended done_final_target/done_replaced_same_dir/invalidated_B_close_beyond_K; 4/4 conf | nearest R D688B680 -52p; CM zone 278p; orders 0 | **lifecycle** |
| T120 | AUDJPY sell | pre L | TRAIN | current price 95.93 under the level | ended done_final_target; 1/1 conf | nearest R D702S788 7p; CM zone -; orders 0 | **lifecycle** |
| T122 | EURUSD buy | pre W | TRAIN | BO retest: 2H line 1.162 ('buy continuation') | ended done_final_target/invalidated_B_close_beyond_K; 3/6 conf | nearest R D708B850 28p; CM zone -; orders 0 | **lifecycle** |
| T126 | EURCHF buy | pre L | TRAIN | 2H line 0.93395 just above the level (retest zone under the H4 BO) | alive D712B876; gate fails D; 4/5 conf | nearest R W140B852 4p; CM zone 4p; orders 0 | **alignment** |
| T131 | EURGBP buy | pre L | TRAIN | limit at the weekly level | alive D716B893; 3/4 conf | nearest R D705B874 0p; CM zone 7p; orders 4 | **match** |
| T136 | USDJPY sell | pre W | TRAIN | limit at the 4H level after IDM sweeps | alive D717S785; gate fails W+D; 2/5 conf | nearest R D699S759 -22p; CM zone 67p; orders 0 | **alignment** |
| T138 | GBPUSD buy | pre L | TRAIN | BO retest of 1.3536 | alive D720B841; gate fails W; 4/5 conf | nearest R D720B841 0p; CM zone 7p; orders 0 | **alignment** |
| T149 | EURJPY buy | pre W | TRAIN | BO retest of 178.319 ('precise entry, good stacking') | ended done_final_target; 1/4 conf | nearest R D756B778 16p; CM zone 122p; orders 0 | **lifecycle** |
| T154 | USDCAD buy | pre L | TRAIN | 2H line 1.40115 (range-low level) | 4/4 conf | nearest R D764B918 7p; CM zone 2p; orders 5 | **match** |
| T202 | GBPCHF buy | pre W | TEST | BO retest of 1.05685 ('my entries are simply break out retest', post 5 | ended done_final_target; 1/4 conf | nearest R D796B1005 89p; CM zone -; orders 0 | **lifecycle** |
| T219 | AUDCHF buy | pre W | TEST | 0.54465 just above the daily zone (planned, conditional on the H4 BO) | alive W166B955,D834B963; gate fails D+4H; 4/5 conf | nearest R D825B957 -2p; CM zone 9p; orders 0 | **alignment** |
| T032 | CHFJPY sell | live W | TRAIN | sell at the flipped daily level | ended done_final_target; 3/5 conf | nearest R W114S565 -4p; CM zone 47p; orders 0 | **lifecycle** |
| T080 | USDCHF buy | live W | TRAIN | BO retest of 0.8172 after the sweep | ended invalidated_B_close_beyond_K; 1/5 conf | nearest R D643B771 56p; CM zone -; orders 0 | **lifecycle** |
| T111 | EURUSD sell | live L | TRAIN | 15m level after the IDM sweep | alive W142S844; gate fails W+D; 1/4 conf | nearest R D697S833 -0p; CM zone -; orders 0 | **alignment** |
| T113 | XAUUSD buy | live W | TRAIN | 15m range top 3370.67 (BO retest) | ended done_final_target/done_replaced_same_dir/invalidated_B_close_beyond_K; 4/4 conf | nearest R D691B685 54p; CM zone 310p; orders 0 | **lifecycle** |
| T132 | AUDUSD buy | live L | TRAIN | the H4 OC level | alive W144B855; rejects stop_cap; 4/6 conf | nearest R D717B857 -10p; CM zone 14p; orders 6 | **stop** |
| T137 | GBPUSD sell | live L | TRAIN | limit at the fresh 45m level | ended done_final_target; 1/5 conf | nearest R D718S838 -24p; CM zone -; orders 0 | **lifecycle** |
| T143 | EURJPY buy | live W | TRAIN | BO retest of the H1BO line | ended done_final_target; 5/7 conf | nearest R D725B759 -7p; CM zone 13p; orders 3 | **lifecycle** |
| T145 | NZDCAD buy | live L | TRAIN | BO retest 0.80553 | ended done_final_target; 1/3 conf | nearest R D749B914 -3p; CM zone 11p; orders 0 | **lifecycle** |
| T148 | EURNZD buy | live W | TRAIN | 45m level 2.03009 (retest) | alive D757B858; gate fails 4H; 3/4 conf | nearest R D744B843 10p; CM zone 1p; orders 1 | **alignment** |
| T165 | GBPAUD buy | live W | TRAIN | BO retest 2.02844 | alive D772B856; gate fails W+4H; 4/5 conf | nearest R D772B856 12p; CM zone -; orders 0 | **alignment** |
| T166 | CADJPY buy | live W | TRAIN | IRL level 110.589 (1st), BO retest 110.93 (2nd) | ended done_final_target; 2/3 conf | nearest R D768B844 3p; CM zone -; orders 0 | **lifecycle** |
| T169 | EURCHF buy | live L | TRAIN | BO retest 0.93251 | ended done_final_target/done_replaced_same_dir; 4/5 conf | nearest R D762B956 -0p; CM zone 12p; orders 0 | **lifecycle** |
| T173 | CHFJPY buy | live L | TEST | 2H level 193.422 (top of base bodies) | ended done_replaced_same_dir/invalidated_B_close_beyond_K; 2/2 conf | nearest R D775B756 62p; CM zone 29p; orders 1 | **lifecycle** |
| T181 | GBPCAD sell | live L | TEST | 15m level 1.84792 under the range high | ended done_final_target/done_replaced_same_dir; 4/7 conf | nearest R D773S837 4p; CM zone -; orders 0 | **lifecycle** |
| T182 | USDJPY buy | live L | TEST | limit at the 45m level | ended done_final_target/done_replaced_same_dir; 4/6 conf | nearest R D781B857 2p; CM zone 3p; orders 0 | **lifecycle** |
| T201 | NZDJPY buy | live W | TEST | 1H level 91.83 | alive M36B867; gate fails 4H; 1/1 conf | nearest R D810B882 -68p; CM zone 7p; orders 0 | **alignment** |
| T218 | AUDJPY buy | live L | TEST | 4H level 109.19 | ended done_final_target/done_replaced_same_dir; 4/4 conf | nearest R D827B898 6p; CM zone 14p; orders 2 | **lifecycle** |
| T229 | NZDUSD sell | live L | TEST | sell at the swing-high level | ended done_final_target; 1/2 conf | nearest R D841S1032 -5p; CM zone -; orders 0 | **lifecycle** |
| T247 | GBPNZD buy | live L | TEST | retest of the range low 2.29326 | ended done_final_target/invalidated_by_opposite; 5/7 conf | nearest R D856B996 26p; CM zone 37p; orders 0 | **lifecycle** |
| T249 | CADCHF buy | live L | TEST | 30m higher-low level 0.57423 | alive W177B1109,D879B1111; gate fails W; 6/7 conf | nearest R D879B1111 0p; CM zone -; orders 0 | **alignment** |
| T252 | CADJPY buy | live L | TEST | BO retest 116.664 | alive D880B949; 2/2 conf | nearest R D880B949 1p; CM zone 1p; orders 2 | **match** |
| T266 | GBPAUD sell | live W | TEST | 15m level 1.88024 | ended done_final_target; 3/3 conf | nearest R D881S959 14p; CM zone 11p; orders 1 | **lifecycle** |
| T269 | USDCHF buy | live L | TEST | 1H level 0.78442 | ended done_final_target; 2/2 conf | nearest R D880B1057 13p; CM zone -; orders 0 | **lifecycle** |
| T272 | EURNZD sell | live L | TEST | BO retest 1.98498 ('entry later came') | ended done_final_target/done_replaced_same_dir; 5/8 conf | nearest R D884S1017 0p; CM zone 33p; orders 0 | **lifecycle** |
| T281 | GBPJPY sell | live L | TEST | 2H level 213.445 | ended done_final_target; 2/4 conf | nearest R D911S954 18p; CM zone -; orders 0 | **lifecycle** |
| T286 | AUDUSD sell | live W | TEST | 0.70069 lower-high level | alive W190S1137,D945S1139; gate fails W; 5/7 conf | nearest R D941S1133 -8p; CM zone 10p; orders 0 | **alignment** |
| T296 | XAUUSD buy | live L | TEST | limit at the daily level | no BO (abandon_B_close_beyond_K); 0/3 conf | nearest R D950B916 -72p; CM zone -; orders 0 | **breakout** |
| T298 | EURUSD sell | live W | TEST | range-top level | ended done_final_target; 2/3 conf | nearest R D1000S1221 -21p; CM zone 7p; orders 1 | **lifecycle** |
| T299 | GBPUSD sell | live W | TEST | range-top level | ended done_replaced_same_dir/invalidated_by_opposite; 2/5 conf | nearest R D997S1222 -0p; CM zone -; orders 0 | **lifecycle** |
| T304 | EURCAD sell | live W | TEST | BO retest 1.54403 | alive M47S1268; rejects stop_cap,zone_used; 3/3 conf | nearest R D1032S1266 146p; CM zone 52p; orders 1 | **entry_zone** |

## What the photos and posts show

From the 47 photos, his entries fall into three drawings. Classified from the `NOTES` entry field:

1. **Breakout retest of a line: 18/47 drawn explicitly as "BO retest", 21/47 with any retest.**
   - Examples: T002, T004, T007, T009, T122, T138, T143, T145, T149, T165, T169, T202, T252, T272, T304.
   - He draws a horizontal line at the last swing close that the breakout candle closed through.
   - He sets a limit at that line.
   - Where the stop is stated in pips, it is 5–16.5 pips beyond the line, most often 6–12. It is not placed at a wick.
2. **Limit at a key HTF (D/W) level before any LTF breakout (6/47).** T032, T110, T120, T131, T219, T296.
3. **Limit at an LTF level (4H…15m) created by the move (20/47).** Examples: T086, T112, T136, T181, T201, T218, T266, T269.

**Quotes:**
- Post 5777: "My entries doesn't need liquidity or inducement … They're only needed when building bias, my entries are simply break out retest … the only problem is identifying which of the breakout and retest price will use."
- Post 6253: "We just need a proper H4 alignment … H4 Breakout after reacting from our daily zone … DRD H4 Bo".
- Post 1528: stops are "5/10/14 pips".
- T149: "Weekly doesn't align with sells yet".

**Anchor scan with a chance control.** His prices were tested against the same test with prices shifted by ±2–4 stops (`forensics.anchors`).

| test | his price | shifted control |
|---|---|---|
| Entry = retest of a swing close broken within the last 20 bars (tolerance 0.2 × his stop), 4H | 30% | 10% |
| same, 2H | 28% | 11% |
| same, D | 15% | 7% |
| Loose tolerance: any BO retest | 0.89 | 0.76 |
| Target at swing liquidity | 0.91 | 0.79 |
| Stop at a swing | 0.91 | 0.63 |

- With a tight tolerance, his entry is about 3× more often than chance at a freshly broken 4H/2H swing close. That is the breakout-retest anchor.
- His stops do not anchor to the wick of the R candle. Where he states them in pips they are small fixed distances, which fits post 1528.
- Loose anchors (any BO retest, any liquidity target) are close to chance. They do not discriminate.

## Fixes, ranked by his winners recovered, and the pre-registered test

Each fix acts at the stage it names. All are params that default to off.

| fix | stage | change | his winners recovered (of 22 in the 47) | his losers matched | flipped |
|---|---|---|---|---|---|
| F1+F3+F2g | stack | the three below | **7**: T112 T122 T148 T165 T201 T266 T298 | 5 | 10 |
| F1+F3+F2 | stack | F1+F3 + HTF gate | 5: T122 T148 T201 T266 T298 | 3 | 5 |
| F1+F3+F2+F4 | stack | + 4H origin | 5 | 3 | 5 |
| **F2g** | alignment | `gate_mode="grade", min_align_score=2`: ≥2 of M/W/D/4H agree | **4**: T122 T136 T165 T201 | 5 | 3 |
| F2 | alignment | `gate_mode="HTF"`: W agrees, M not against; D/4H left to the story | 2: T122 T201 | 3 | 2 |
| F3 | entry | `entry_model="bo_retest"`: limit at the broken entry-TF swing close (line chart); stop 10 pips FX / $6.5 XAU beyond it | 1: T148 | 3 | 0 |
| F1+F3 | stack | | 1 | 2 | 1 |
| F1 | lifecycle | `t8_done=False`: a CONFIRMED story is not closed when its final target is tagged | 0 | 2 | 1 |
| F4 | origin | `allow_h4_origin=True` | 0 | 3 | 1 |
| primary | – | TAUGHT | 0 | 3 (T131 T154 T252) | 0 |

**Lifecycle is the most frequent first divergence, yet F1 alone recovers nothing.**
- Once the story is kept alive, the next stage still diverges. The CM zone is the origin body of the breaking leg, not the broken line, and the gate still applies.
- Lifecycle only pays together with the entry and alignment fixes (F1+F3+F2: T266, T298).

### Pre-registered evaluation (ENGINE_M15 protocol; TRAIN/TEST cut 2025-12-02 09:20 UTC; TEST computed once)

Columns:
- **Coverage:** his FX trades HAD_IT vs the same test with his direction flipped. It is shown as had/flipped, with the chance-adjusted difference and a 95% bootstrap CI.
- **Net R:** mean R after costs (mid spread + slippage) on 27 pairs, with a month-cluster CI.
- **vs random:** net minus a random-time entry control with the same stop and RR.

| config | TRAIN cov | TRAIN net R | TRAIN rule | TEST cov | TEST net R | ALL net R | ALL gross | vs random (ALL) | trade-through net | trades ALL |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 3/6 (−3 [−9, +3]) | −0.192 [−0.34, −0.03] | ref | 19/2 (+17 [+9, +26]) | −0.282 [−0.65, +0.10] | −0.217 [−0.37, −0.06] | −0.067 | +0.044 [−0.11, +0.19] | −0.301 | 1,801 |
| F1 | 4/7 (−3) | −0.187 | no (cov) | 24/5 (+19) | −0.195 | −0.189 | −0.041 | +0.043 | −0.243 | |
| F2 | 7/5 (+2) | −0.153 | yes | 15/3 (+12) | −0.304 | −0.192 | −0.039 | +0.066 | −0.253 | |
| **F2g** | **20/13 (+7 [−3, +17])** | **−0.006 [−0.13, +0.14]** | **yes, best TRAIN net** | **38/8 (+30 [+18, +42])** | **−0.268 [−0.48, −0.03]** | **−0.079 [−0.19, +0.06]** | **+0.070** | **+0.185 [+0.08, +0.31]** | −0.145 | |
| F3 | 7/10 (−3) | −0.107 | no (cov) | 20/5 (+15) | −0.134 [−0.61, +0.47] | −0.115 [−0.29, +0.09] | +0.055 | +0.164 [+0.00, +0.35] | −0.255 | |
| F4 | 6/8 (−2) | −0.172 | yes | 21/4 (+17) | −0.394 | −0.233 | −0.066 | +0.021 | −0.320 | |
| F1+F3 | 7/11 (−4) | −0.142 | no (cov) | 23/7 (+16) | −0.130 | −0.140 | +0.015 | +0.098 | −0.280 | |
| F1+F3+F2 | 20/16 (+4) | −0.253 | no (net) | 31/14 (+17) | −0.243 | −0.252 | −0.102 | −0.025 | −0.307 | |
| F1+F3+F2g | 35/32 (+3) | −0.059 | yes | 54/23 (+31) | −0.244 | −0.092 | +0.066 | +0.132 [+0.02, +0.27] | −0.174 | |
| F1+F3+F2+F4 | 20/16 (+4) | −0.251 | no (net) | 32/15 (+17) | −0.109 | −0.231 | −0.081 | −0.015 | −0.300 | |

Full numbers, including CIs, trade counts, rejects and per-trade HAD_IT, are in `forensics_eval.json`.

**Selection (TRAIN only, as pre-registered).**
- Four configs pass the TRAIN rule: F2, F2g, F4 and F1+F3+F2g.
- F2g has the highest TRAIN net and is the candidate.
- On TEST, F2g holds both conditions:
  - coverage +30 vs +17;
  - net −0.268 vs −0.282.
- **It is therefore recommended over the primary model.**
- **No edge.** Its TEST net CI [−0.48, −0.03] lies below zero. Over the full history the net CI straddles zero, and gross is +0.070R.
- **Graded alignment is the only change here that beats random-time entries with a CI above zero.** That holds for F2g (+0.185) and F1+F3+F2g (+0.132); F3 alone sits at the boundary.

**BO-retest entry (F3).**
- It cuts the loss most among single fixes: ALL −0.115 vs −0.217, and TEST −0.134.
- It is at the edge of beating random (+0.164 [+0.00, +0.35]).
- Its coverage of his trades does not rise above chance on TRAIN (7 vs 10 flipped). The line it uses is the right *kind* of price, but on TRAIN it is not *his* line more often than the flipped side's.
- That is his own "only problem": which breakout and which retest.

## Proposed spec changes (not applied to the spec; the engine has them as opt-in params)

1. **spec/03 §5.3 alignment: grade it, do not gate it.**
   - Require ≥2 of M/W/D/4H in the story direction (`gate_mode="grade", min_align_score=2`).
   - This is the only change that passes TRAIN and holds on TEST.
   - It matches his practice of trading a W-misaligned D story once 4H aligns (post 6253) and of skipping when W is against (T149).
2. **spec/04 entry: add the breakout-retest model.**
   - Limit at the line-chart close of the swing the breakout candle closed through (storyline R or the last entry-TF break).
   - Stop a fixed 10 pips FX / $6.5 XAU (post 1528: "5/10/14 pips").
   - Keep it as a second model beside CM; do not replace CM. It lowers losses and is near the random-control boundary, but on TRAIN it does not pick his line over the flipped one.
3. **spec/03 T8: do not end a CONFIRMED story when the final target is tagged.**
   - Only together with 1+2. Alone it changes nothing he would recognise.
   - The 20 h median story life is the most common reason his retest has no story behind it, but the fix only pays when entry and alignment are fixed too.
4. **4H-level origin (F4): no.** It passes TRAIN narrowly on net R, fails TEST, and recovers no winner.

## Limits

- 47 trades: per-category counts are small, and the 8 vs 4 winner/loser split in alignment is not a test.
- `first_divergence` names the *first* failing stage only. Lifecycle cases also fail at entry zone and alignment once lifecycle is fixed, as F1's zero recoveries show.
- The HAD_IT rule (an order in his direction within max(his stop, 5 pips) of his entry, created in the 5 days before his post) is the compare.py rule. With order volume up 2–6× in the stacks, the flipped control rises with it. The chance-adjusted column is the one to read.
- Kevin's 17 pre-trade setups:
  - primary: 0 winners / 2 losers;
  - F2g: 2 winners (T122, T136) / 3 losers;
  - stack: 2 / 3.
