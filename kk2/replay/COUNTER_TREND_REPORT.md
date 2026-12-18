# Counter-trend ladder, 2H entries, engulf-bias path, retest-of-BOS: what was built and what it does

Branch claude/cool-turing-kmlmlq. Rules come from `kk2/spec/05_counter_trend.md` (written from the course evidence BEFORE any engine code). Engine code: `kk2/engine/ladders.py`, `entry.py`, `engine.py`, `bars.py`, `params.py`.
Evaluation: `kk2/replay/ct_eval.py` (outputs `out/ct_eval.json`, `out/ct_ablation.json`), reusing `run_replay.py` scoring and `setup_score.py` (tiers frozen in SETUP_MATCH.md). 26 pairs, 5,319 pair-weeks of H1 (Dec 2022 - Nov 2026).

**Honesty box.**
1. HOLD-OUT is **CONTAMINATED** for every rule here: WHY_NOT_ALIGNED read the hold-out records qualitatively and the rules (counter ladder from AI-A3/PI-P1/D5-5, engulf bias from TR-A2a/c, retest from WR-B2, 2H from WR-B2) were derived partly from them. The HOLD-OUT columns are printed for completeness and must not be read as an out-of-sample test. Success is judged on TRAIN and on the precision / false-positive side.
2. The ablation in section 4 was run on TRAIN AFTER seeing the first TRAIN numbers, so its "best" row is selected on TRAIN, not validated.
3. Direction-match counts are inflated whenever a view emits many orders; each view therefore also reports `opp` = records that ALSO have an order of the opposite direction in the same +-1 day window (a chance control).

## 1. What was built (all default OFF; default engine output is bit-identical)

| piece | switch | what it does | course basis (spec/05) |
|---|---|---|---|
| Counter-trend ladder (CT) | `gate_mode="counter_trend"` | with-trend WD4 ladder unchanged + a separate ladder: CONFIRMED storyline on D or W (daily/weekly reject + lower-TF breakout) that FAILS the W+D+4H gate, fresh level, <= `ct_max_age_hours` (96 h) after the breakout. Own stop cap 15 pips (JPY 23), min RR 3.5, grade -2 and capped at A. Optional filters `ct_require_next_period`, `ct_require_zone_kl`. | A1-A4 (day-5 [397-714], how-to-find, price-intention) |
| 2H bars + entries | `use_2h` | 2H bars on the 4H clock; CM and engulf entry models on 2H; chain 4H -> 2H -> 1H; HTF-zone check against the 4H book | B (day-5 [761-1070]) |
| Engulf bias (EB) | `engulf_bias` | 4H fully-engulfing (sweep) on a fresh D level, or a 4H level within 0.1% of a D level, arms a bias machine for 12 4H bars; entries 1H (2H if `use_2h`) | C (trade-review [960-1180, 1830-2080]) |
| Retest of BOS (RB) | `retest_bos` | with-trend (W,D,4H aligned); the first H1 retest of the D MRB's last break level (<= 5 D bars old), read inside the forming daily candle, arms a 24 h bias machine | D (weekly-recap [736-770]) |

- Every order and every trade carries `ladder` (WT/CT/EB/RB) and `f_counter_trend` (True for CT; for EB True when W or D MRB oppose; False for WT and RB). Daily setup/win/loss limits, `max_entries_per_setup`, sibling cancellation and pending replacement are all keyed per ladder, so with-trend orders/trades are **bit-identical** whether or not the other ladders are on (verified on 26 pairs: WT trades 1354 in both runs; test `test_with_trend_signals_unchanged_when_new_ladders_are_on`). `use_2h` is not isolated by construction (2H orders are with-trend orders).
- Trades gained an `ambiguous` flag (stop and target both inside the exit bar; resolved stop-first, `same_bar_priority="stop"`).
- Default behaviour: orders/trades/rejects of the unchanged defaults verified identical to the pre-change engine on EURUSD, CADCHF, GBPAUD, USDJPY (full history). Tests: **77 pass** (55 before + 22 new in `test_counter_trend.py`: one or more per rule - CT eligibility, fresh/age/origin/next-period filters, 15-pip cap, grade penalty and A cap, flag on every signal, zone-on-KL filter, 2H bars/no-lookahead/entry TFs/CM on 2H, EB engulf/sweep/level/fresh/role/invalidation/age, RB alignment/age/close-back/first-retest/life/D-close kill, per-ladder isolation, no-lookahead with every module on, well-formed signals). The original no-lookahead test and the new all-modules truncation test pass.
- Fixed a trap while evaluating: `run_replay.params_key` keyed the cache on params only, so engine code changes silently reused stale pickles; it now includes a hash of the engine sources.
- Not implemented (documented in spec/05 A7 and COVERAGE.md): target advance only on a 4H close beyond the prior low (engine uses the nearest un-swept target), the fresh-opposing-level block, M-origin CT.

## 2. Method

Views (a view = only the orders it names; with-trend and counter-trend are never pooled unless the row says `+` or COMBINED):
WT_base (default), CT (ladder CT only), WT+CT, 2H (with-trend orders with 2H available; "2H-only" = just the tf_e=2H orders), EB, RB, COMBINED (all four on), COMBINED_new_only (CT+EB+RB).
Records: 24 TRAIN / 13 HOLD-OUT directional trade records with price data, 4+4 no-trade, 10+6 bias records. Tier 1 strict (entry within 0.1%), tier 2 setup (direction, time, entry inside Kevin's stop..target, engine stop inside Kevin's stop, engine story K in Kevin's entry zone), tier 2b (tier 2 without the K-zone test, post-hoc). Tier 2 uses ALL engine orders of the view regardless of status. FP = view orders in Kevin's sampled windows (<=14 d) that match no Kevin trade, per pair-week of those windows (TRAIN 15.67, HOLD-OUT 9.67 pair-weeks).
Baseline reproduces the previous numbers exactly (TRAIN dir 5, tier1 3, tier2 3, tier2b 4, no-trade 4/4, bias 6/10, FP 0.32; HOLD-OUT 3, 2, 2, 3, 2/4, 2/6, 0.93).

## 3. Results on Kevin's records

TRAIN (n=24; the judged column set). dir = same-direction order in window / `opp` = also an opposite-direction order.

| view | dir / opp | tier1 | tier2 | tier2b | no-trade | bias | FP orders per pair-week (filled) |
|---|---|---|---|---|---|---|---|
| WT_base | 5 / 3 | 3 | 3 | 4 | 4/4 | 6/10 | 0.32 (0.13) |
| CT only | 4 / 3 | 1 | 3 (TRS2-EJ, D5-3, D5-6) | 3 | 2/4 | n/a | 1.02 (0.26) |
| WT + CT | 9 / 4 | 4 | 6 | 7 | 2/4 | 6/10 | 1.34 (0.38) |
| 2H (with-trend) | 5 / 3 | 3 | 3 | 4 | 4/4 | 6/10 | 0.38 (0.13) |
| 2H-only orders | 4 / 0 | 2 | 3 | 4 | 4/4 | - | 0.06 (0.06) |
| EB only | 7 / 4 | 2 | 4 | 7 | 2/4 | 3/10 | 0.77 (0.32) |
| RB only | 0 / 0 | 0 | 0 | 0 | 4/4 | - | 0.00 |
| COMBINED (all ladders) | 13 / 9 | 5 | 8 | 12 | 1/4 | 6/10 | 3.06 (0.96) |
| CT+EB+RB only | 8 / 8 | 2 | 5 | 8 | 1/4 | 3/10 | 2.68 (0.83) |

HOLD-OUT (n=13) - **CONTAMINATED, do not use for selection or as evidence of generalisation**:

| view | dir / opp | tier1 | tier2 | tier2b | no-trade | bias | FP (filled) |
|---|---|---|---|---|---|---|---|
| WT_base | 3 / 2 | 2 | 2 | 3 | 2/4 | 2/6 | 0.93 (0.10) |
| CT only | 7 / 0 | 3 | 5 | 7 | 3/4 | 2/6 | 0.52 (0.31) |
| WT + CT | 8 / 2 | 5 | 6 | 8 | 1/4 | 4/6 | 1.45 (0.41) |
| 2H (with-trend) | 3 / 2 | 2 | 2 | 3 | 1/4 | 2/6 | 1.65 (0.41) |
| EB only | 8 / 1 | 3 | 7 | 7 | 4/4 | 1/6 | 0.52 (0.21) |
| RB only | 0 / 0 | 0 | 0 | 0 | 4/4 | 0/6 | 0 |
| COMBINED | 13 / 3 | 6 | 12 | 13 | 1/4 | 4/6 | 2.89 (0.72) |

Reading the TRAIN rows:
- **CT** does not raise the TRAIN setup count by itself (3 -> 3), it matches different records (D5-3 = Kevin's explicit "counter trade" at tier 1 and 2, TRS2-EJ, D5-6) than the with-trend ladder (WR-A5, D5-7, D6-1). The union is 6/24, but FP triples-to-quadruples (0.32 -> 1.34) and the no-trade check fails 2 of 4 windows. The three CT matches are TRAIN records that WHY_NOT_ALIGNED classed as counter-trend or short-ladder (D5-3, TRS2-EJ, D5-6).
- **2H** adds no TRAIN record at any tier (the 3 + 1 matches are the same records as baseline); 2H-only orders re-match D4-1, D6-1 (strict) and WR-A5, D5-7, D6-1 (setup). It raises with-trend order density 0.77 -> 1.22 per pair-week. No 2H order appears for D5-3 (the explicit 2H trade): its match comes from a 1H order of the CT ladder.
- **EB** reaches the three AUDJPY engulf records (TR-A2b/d, TD-E2) mostly at tier 2b only: the engine order sits at 92.88 (1H BOS after the engulf) vs Kevin's 30m entries 92.27/92.75, so the setup is "seen" but not the entry; the tier-2 price-range test is lenient for his long targets (stop 92.107 .. target 93.358), so these are weak matches. FP 0.77, no-trade 2/4.
- **RB** produces no order in any Kevin window (it is rare: 0.064 orders per pair-week). Inspecting WR-B2 (hold-out, read only to explain the miss, nothing tuned): the lifecycle works as specified - a machine was armed on the H1 retest of the 19 Feb daily BOS level (1.91189) at 20 Feb 05:00 UTC, 4 h before Kevin's entry - but every CM entry it then tried was rejected by `stop_cap` (zone stop > 20 pips; Kevin's stop is 18.6 pips from a 2H/4H zone near 1.9145) or `min_rr`. The residual WR-B2 gap is entry-zone geometry, not the storyline lifecycle.
- **D5-3 caveat**: the CT order that counts is a 1H CM at 1.84812 / stop 1.84862 (5 pips) / RR 4.7, 0.09% from Kevin's 2H entry 1.8497; it was CANCELLED_TARGET_FIRST (never filled), and the tier-1 test (0.1%) is generous at this stop size. A second, early EB order for D5-3 on 24 Mar (entry 1.8408) is a different idea and was filled.
- **COMBINED** is a recall ceiling (TRAIN tier 2 8/24, tier 2b 12/24) paid for with 3 unmatched orders per pair-week and 1/4 no-trade passes: not a precision-compatible setting.
- Bias: the CT ladder's own bias is not comparable to Kevin's bias records; WT bias is unchanged (6/10).

## 4. Ablation (TRAIN only, exploratory, run after seeing section 3 - selection on TRAIN)

| variant | dir/opp | t1 | t2 | t2b | no-trade | FP (filled) | orders/pw | fills/pw | target frac of closed | mean R pess / opt | breakeven hit | tier-2 ids |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CT default | 4/3 | 1 | 3 | 3 | 2/4 | 1.02 (0.26) | 0.807 | 0.348 | 0.130 | -0.029 / 0.011 | 0.121 | TRS2-EJ, D5-3, D5-6 |
| CT + next-day only | 2/3 | 1 | 1 | 1 | 2/4 | 0.89 (0.19) | 0.331 | 0.121 | 0.139 | 0.047 / 0.121 | 0.114 | D5-3 |
| CT + zone on next-TF KL | 3/3 | 0 | 2 | 2 | 3/4 | 0.45 (0.13) | 0.421 | 0.216 | 0.139 | 0.028 / 0.085 | 0.121 | TRS2-EJ, D5-6 |
| CT + next-day + zone KL | 1/3 | 0 | 0 | 0 | 3/4 | 0.45 (0.13) | 0.168 | 0.076 | 0.146 | 0.114 / 0.214 | 0.114 | - |
| CT max age 48 h | 5/3 | 1 | 3 | 4 | 3/4 | 0.70 (0.13) | 0.594 | 0.262 | 0.133 | -0.011 / 0.041 | 0.123 | TRS2-EJ, D5-3, AM-2b |
| CT without fresh filter | 6/7 | 2 | 3 | 5 | 1/4 | 1.79 (0.64) | 1.317 | 0.566 | 0.134 | -0.015 / 0.011 | 0.121 | TRS2-EJ, D5-3, D5-6 |
| WT + CT default | 9/4 | 4 | 6 | 7 | 2/4 | 1.34 (0.38) | 1.576 | 0.603 | 0.128 | 0.017 / 0.043 | 0.112 | WR-A5, TRS2-EJ, D5-3, D5-6, D5-7, D6-1 |
| WT + CT zone KL | 8/4 | 3 | 5 | 6 | 3/4 | 0.77 (0.26) | 1.191 | 0.470 | 0.132 | 0.057 / 0.087 | 0.110 | WR-A5, TRS2-EJ, D5-6, D5-7, D6-1 |
| WT + CT next + zone KL | 6/4 | 3 | 3 | 4 | 3/4 | 0.77 (0.26) | 0.938 | 0.331 | 0.130 | 0.088 / 0.117 | 0.105 | WR-A5, D5-7, D6-1 |
| WT + CT max age 48 h | 10/4 | 4 | 6 | 8 | 3/4 | 1.02 (0.26) | 1.363 | 0.517 | 0.129 | 0.034 / 0.065 | 0.112 | WR-A5, TRS2-EJ, D5-3, D5-7, D6-1, AM-2b |
| WT + CT without fresh | 11/8 | 5 | 6 | 9 | 1/4 | 2.11 (0.77) | 2.087 | 0.820 | 0.131 | 0.015 / 0.035 | 0.115 | as default |
| EB, max age 6 bars | 3/2 | 1 | 1 | 2 | 3/4 | 0.13 (0.00) | 0.927 | 0.416 | 0.144 | 0.055 / 0.113 | 0.132 | TRS2-EJ |
| EB, no fresh / no D-level filter | 9/5 | 2 | 5 | 9 | 2/4 | 1.21 (0.45) | 1.751 | 0.768 | 0.144 | 0.070 / 0.116 | 0.130 | TD-E2, TRS2-EJ, D5-3, D5-6, HF-B2 |

(The CT freshness filter is the single most useful precision filter: removing it doubles FP and fails the no-trade check. Next-day-only and zone-on-KL trade recall for precision; no variant keeps the three CT matches AND keeps FP near the baseline 0.32.) The hit-rate columns are the broad-history numbers of section 5 for the same variant.

## 5. Precision on a broader basis: the whole history of 26 pairs (5,318.9 pair-weeks)

Signal = an order (limit placed at an entry-TF close). Fill/exit simulated on H1 by the engine: limit fills at the near edge (gap fills at the open), stop and first target T1 on H1 bars, **same-bar stop+target = stop first** (conservative). `ambiguous` counts the same-bar cases; `target frac opt` resolves them as target hits (upper bound); the difference is tiny (WT 2 of 1,354 closed trades; CT 12 of 1,851; EB 29 of 3,175). Mean R is per closed trade; `pess` = as simulated, `opt` = ambiguous as target. `breakeven hit` = 1/(1+average planned RR). Open positions at the end of data are not counted as closed.

| view | grade | orders/pw | fills/pw | target / stop (closed) | ambiguous | target frac of closed (pess-opt) | target frac of ALL orders | mean R pess / opt | avg planned RR | breakeven hit |
|---|---|---|---|---|---|---|---|---|---|---|
| WT_base (with-trend) | ALL | 0.770 | 0.255 | 169 / 1185 | 2 | 0.125-0.126 | 0.041 | 0.081 / 0.089 | 8.73 | 0.103 |
| | A+ | 0.111 | 0.034 | 23 / 159 | 0 | 0.126 | 0.039 | -0.063 | 7.63 | 0.116 |
| | A | 0.370 | 0.129 | 84 / 604 | 2 | 0.122-0.125 | 0.043 | 0.058 / 0.074 | 8.70 | 0.103 |
| | B | 0.288 | 0.091 | 62 / 422 | 0 | 0.128 | 0.040 | 0.167 | 9.19 | 0.098 |
| CT (counter-trend) | ALL | 0.807 | 0.348 | 241 / 1610 | 12 | 0.130-0.137 | 0.056 | -0.029 / 0.011 | 7.30 | 0.121 |
| | A+ | 0 | 0 | - | - | - | - | - | - | - (capped) |
| | A | 0.159 | 0.059 | 45 / 270 | 5 | 0.143-0.159 | 0.053 | 0.021 / 0.110 | 7.36 | 0.120 |
| | B | 0.647 | 0.289 | 196 / 1340 | 7 | 0.128-0.132 | 0.057 | -0.039 / -0.010 | 7.28 | 0.121 |
| WT + CT (never pooled in stats above; shown for the union) | ALL | 1.576 | 0.603 | 410 / 2795 | 14 | 0.128-0.132 | 0.049 | 0.017 / 0.043 | 7.90 | 0.112 |
| 2H (with-trend incl. 2H) | ALL | 1.222 | 0.298 | 204 / 1380 | 4 | 0.129-0.131 | 0.031 | 0.057 / 0.070 | 9.06 | 0.099 |
| 2H-only orders | ALL | 0.452 | 0.083 | 64 / 375 | 2 | 0.146-0.150 | 0.027 | 0.120 / 0.143 | 10.73 | 0.085 |
| EB | ALL | 1.326 | 0.597 | 457 / 2718 | 29 | 0.144-0.153 | 0.065 | 0.061 / 0.118 | 6.58 | 0.132 |
| | A / B | 1.128 / 0.199 | 0.505 / 0.092 | | | | | 0.037 / 0.192 | | |
| RB | ALL | 0.064 | 0.030 | 28 / 131 | 0 | 0.176 | 0.083 | 0.331 | 7.02 | 0.125 |
| COMBINED | ALL | 4.248 | 1.438 | 1087 / 6561 | 55 | 0.142-0.149 | 0.048 | 0.063 / 0.106 | 7.13 | 0.123 |
| | A+ / A / B | 0.212 / 2.508 / 1.529 | | | | | | 0.006 / 0.075 / 0.049 | | |

Order outcome mix (WT_base): FILLED 1,355, cancelled target-first 804, cancelled by daily limits 946, replaced 684, cancelled story 216, sibling 87. (CT: filled 1,851, cancelled target-first 1,080.)

What these say:
- Roughly **12.5-14.5% of filled trades reach the first target, 85-87% hit the stop first**, for every ladder, with planned RR averaging 6.6-10.7: i.e. the hit rate sits slightly above the breakeven 10-13%. Mean R per trade is small and **not distinguishable from zero** (standard error about 0.06-0.08 R at n of 1,350-3,200, because R has a heavy right tail), for the with-trend ladder as well (+0.08 R, 169 target hits).
- **CT is not better than with-trend**: same hit rate (13.0% vs 12.5%), lower planned RR (7.3 vs 8.7, because the stop cap is tighter but the first low is nearer), mean R -0.03 pess (+0.01 opt) vs +0.08. Its density (0.81 orders and 0.35 fills per pair-week, mostly grade B) equals the with-trend ladder's, i.e. it doubles the number of signals without adding edge; grade A CT (0.16/pw) is a small and equally noisy subset.
- 2H-only orders hit the target slightly more often (14.6%) with a lower breakeven (planned RR 10.7), mean R +0.12 (n=439, not significant). 2H adds 59% more with-trend orders but reduces mean R over the union (0.057 vs 0.081) because 2H fills use up the per-day/per-setup limits that 4H/1H fills would have used.
- Grades do not rank outcomes: A+ with-trend trades are no better than B (hit 12.6% vs 12.8%; mean R -0.06 vs +0.17), a pre-existing property of the grade thresholds (which are the engine author's, spec/04 s5.6) that the new ladders inherit.
- RB looks best (17.6% hit, +0.33 R) but is 28 target hits in total at 0.03 fills per pair-week; treat as noise.

## 6. What remains unmatched, and why (TRAIN, combined ladders; tier 2 = 8/24, tier 2b = 12/24)

| records | why |
|---|---|
| TRS1-S/K/G, TRS2-AU/NZ (student-review CADJPY/GBPUSD/AUDUSD/NZDUSD scalps) | 4H- or 1H-origin stories entered on 15m/30m; the engine builds from M/W/D and has no sub-1H data; even `allow_h4_origin` gave one spurious match earlier. No order of the right direction at all. |
| WR2-G4, WR2-G5 (CHFJPY buys) | the D most-recent-break read lags Kevin's (n=2 close pivots), so there is no D storyline of that direction; the CT ladder needs a CONFIRMED D/W storyline and none exists (WHY_NOT_ALIGNED s2). |
| HF-B2 (GBPAUD sell, no stated prices) | with-trend story exists but its entries were rejected by min_rr x3 and the stop cap (WHY_NOT_ALIGNED); only matched (direction+time only, no price test) by the loosened EB variant. |
| VD-V7, AM-2b, AM-2c | lesson illustrations (alignment lesson, advanced-MS model), not documented trades; 30m entries. |
| TR-A2b/d, KL-E3, D4-1, D3-3 (direction matched, tier 2 not) | K-zone test fails (EB's story level 92.459 sits outside Kevin's entry zone; the engine's weekly/4H K differs from Kevin's body-top line for D3-3/D4-1/KL-E3), and for D3-3 the engine stop is 2.9 pips wider than Kevin's (0.57615 vs 0.57586); EB entries are 1H BOS orders (92.88) vs Kevin's 30m entries (92.27/92.75). |
| WR-B2 (hold-out, retest of the 19 Feb daily BOS) | counted by the CT ladder (tier 1/2) via 1H orders at 1.91189 created 23 Feb 23:00, three days after Kevin's 20 Feb entry (inside the record's +-1 day window, so a loose time match); the RB module armed at the right time (20 Feb 05:00) but its entries died on `stop_cap`/`min_rr`. |
| Lower-TF entry TFs below 1H (30m/15m) generally | unobservable from H1 data: price is matched only through the higher-TF order. |

D5-3 (the explicit counter trade) is the one record that the new ladder reproduces for the right reasons (D reject -> 4H breakout -> entry under the 15-pip cap), but only as a never-filled 1H order, not as Kevin's 2H entry.

## 7. Recommended defaults

- Keep `gate_mode="WD4"`, `use_2h=False`, `engulf_bias=False`, `retest_bos=False`: none of the ladders improves TRAIN recall without multiplying false positives or failing the no-trade check, and on the 26-pair history none shows an edge over the with-trend ladder (all means within noise of zero).
- If the user wants Kevin's counter trades visible (as a labelled, separate stream): `gate_mode="counter_trend"` with `ct_require_zone_kl=True` was the best FP/no-trade trade-off tested (WT+CT: TRAIN tier 2 5/24 vs 3, no-trade 3/4 vs 4/4, FP 0.77 vs 0.32; CT-only 0.42 orders per pair-week, mean R +0.03). That choice was made after looking at TRAIN, so it is a hypothesis for fresh data, not a validated default.
- `use_2h=True` is safe to enable when entry-stop sizing matters (4H stops usually exceed the cap; 2H-only orders re-find 3 TRAIN setups with FP 0.06) but adds order volume (+59%) and does not add TRAIN matches.
- Before any further tuning: get 30m/15m data (most unmatched records), a labelled sample of days Kevin did NOT trade for the precision of the CT filters, and an untouched hold-out (the current one is spent).

## 8. Reproduce

`python3 -m pytest kk2/engine/tests -q` (77 pass), `python3 -m kk2.replay.ct_eval` (about 3 min, 4 cores), `python3 -m kk2.replay.ct_eval --ablate`.
