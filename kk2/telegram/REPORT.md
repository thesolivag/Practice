# Kevin King's own Telegram trade posts vs the kk2 engine

Inputs: 439 post records that 5 agents read from Kevin's chart photos (tg/detail_0..4.jsonl), H1 prices (26 FX pairs to 2026-11-06, XAUUSD from cTrader to 2026-10-14), and the kk2 engine (DEFAULT, plus existing switches only).
Reproduce with: `python3 -m kk2.telegram.engine_run all` (cache), then `build`, `verify`, `method`, `compare` (all `python3 -m kk2.telegram.<name>`).
Files: `kevin_trades.json` (one row per distinct trade), `verify.json`, `method.json`, `compare.json`, plus the five scripts.

**About the sample.** When a post is made relative to the trade (before the entry, during it, or after the result) is a neutral statistical property of the sample, and it is reported here for that reason only. 140 of the 308 distinct trades were first shown as result recaps and 93 as live entries. In both cases the outcome, or part of it, was already known when the post was made, so their stated outcomes cannot be used to estimate performance. Only the 75 pre-trade posts are out-of-sample with respect to their own outcome. Of these, only 21 carry a full entry, stop and target, because most pre-trade posts are bias charts with an entry line and a target arrow.

## 1. Distinct trades (build.py, kevin_trades.json)

| | n |
|---|---|
| post records | 439 (85 pre-trade, 138 live, 192 recap, 21 bias markup, 3 not-a-trade) |
| dropped: crypto / indices (no FX or XAU pair) | 53; 2 had no numbers and 2 had no direction |
| position rows (stacked and multi-pair posts expanded) | 430 |
| **distinct trades after dedupe** | **308** (pre-trade 75, live 93, recap 140); 81 seen in more than one post; 32 XAUUSD |
| with entry + stop + target | 218 (pre-trade 21, live 85, recap 112) |
| marked missed / hypothetical by him | 14 |
| level conflicts between posts of the same trade | 16 (resolved by a fixed rule, listed per trade) |

How the readings were normalised:
- Free-text prices were parsed with a regex. Every number had to be plausible for its pair (inside that pair's 30-day H1 range ±3%), which also assigns numbers to pairs in multi-pair posts.
- The k-th entry was paired with the k-th stop and target.
- A stop on the wrong side of the entry was dropped.
- Dedupe rule: same pair and direction, entry within max(3 pips, 0.05%), and within 5 days of the cluster's last post.
- Canonical levels come from the most complete reading, then the highest confidence, then exact rather than "~" readings.

No photo was opened: conflicts were resolved by the rule, and the 16 cases are flagged in `conflicts`.

## 2. Uniform H1 re-verification (verify.py)

Rules:
- **Pre-trade:** a limit order at entry, from the first H1 bar starting after the post. If the target trades first, the trade does not count; there is a 14-day fill limit.
- **Live / recap:** the first H1 touch of the entry inside the chart window.
- **Exit:** stop versus target on H1. If both fall in the same bar the result is ambiguous and is booked stop-first (target-first is also reported).
- On the fill bar, a stop touch counts as a definite loss when price reached the entry from the limit's side, because the path is continuous. 30-day hold limit, no costs.

| first post | trades | filled | win rate (95% CI) | mean R stop-first (95% bootstrap CI) | target-first mean R | ambiguous | marginal (≤2 pips) |
|---|---|---|---|---|---|---|---|
| **pre-trade** (cleanest) | 75 | **17** (54 lack a stop, 4 hit target before the fill) | **58.8%** (36-78) | **+3.39** (+1.44 to +5.40) | +3.39 | 0 | 5 |
| live | 93 | 82 | 8.5% (4-17) | −0.14 (−0.69 to +0.52) | +0.01 | 22 | 17 |
| recap | 140 | 108 | 11.1% (7-18) | +0.08 (−0.48 to +0.70) | +0.08 | 49 | 21 |
| all | 308 | 207 | 14.0% (10-19) | +0.27 (−0.16 to +0.72) | +0.33 | 71 | 43 |

- **Pre-trade:** 10 targets and 7 stops. Planned RR averaged 7.1. Without the 3 flagged or conflicting trades: n=14, +2.87R (CI +0.94 to +5.00). With so few trades the CI is wide; 15 of the 17 are from before Dec 2025.
- **Live and recap depend heavily on the fill rule.** The first touch in the chart window is often hours or days before his actual entry. With 5-15 pip stops it then gets stopped before his real fill, which is why the win rates are low. Using the last touch before the post instead gives a win rate of 49% (live) and 70% (recap), with mean R of +4.7 and +8.1. That rule is optimistic, because it conditions on a trade that was still open or already won at posting time. For tight-stop trades shown after the fact, H1 data cannot settle the outcome; the true value lies between these two bounds.
- **Pre-trade posts with no stop drawn** (n=30 filled), tested with an assumed 10-pip stop at his drawn line: 0 wins. The line on a 4H/1D bias chart is an area, not the order price. He refines the entry on a lower TF.
- **Broker and H1 limits:**
  - 33 of 107 stop-outs breached the stop by ≤2 pips (XAU ≤$1), and 10 of 29 targets were reached by ≤2 pips. A 1-3 pip feed difference between his FOREX.com/MT5 feed and ours can flip these.
  - 71 trades are ambiguous inside one H1 bar.
  - Entry TFs of 5m-30m cannot be resolved with H1 data.
  - XAU is checked on cTrader data, which can differ by $1-3.

## 3. His method as shown in the posts (method.py)

**TF.** Chart TFs named across trades: 1H 104, 15m 92, 4H 66, 30m 66, 2H 41, 45m 27, 1D 13, 5-10m 22.
- Lowest chart TF (entry): 15m 29%, 1H 21%, 4H 14%, 30m 12%, 2H 8%, 45m 5%, ≤10m 9%. **About 55% enter below H1.**
- Highest TF named (signal): 4H 21%, 1H 17%, 1D 14%, 1W 10%. Only about 25% name D/W/M at all.

**Stops** (median, p25-p75):

| class | median | p25-p75 |
|---|---|---|
| USD majors | 7.0 pips | 5.6-10.9 |
| crosses | 8.4 pips | 5.8-10.4 |
| JPY | 10.9 pips | 8.2-13.4 |
| XAU | $6.6 | $5.0-9.0 |

FX overall: median 8.9 pips; 60% ≤10 pips, 88% ≤15 pips, 5% >20 pips.

**Planned RR:** median 8.5 (p25 6.3, p75 10.9). 90% are ≥5, 33% are ≥10, and only 4% are below 3.5. Median FX target distance is 76 pips (52-111).

**Direction vs HTF trend** (as of the first post):
- Engine MRB direction agrees with his direction on M 57%, W 61%, D 67%, 4H 62% (n=276).
- All three of W, D and 4H agree in only **74/276 (27%)**; W and D agree in 124 (45%).
- Model-free check: the 20-day D change agrees 68%, the 10-week W change 66%.
- He trades mostly with the daily swing, but a third of trades run against the D or W leg. In 60 trades the D leg is against him while 4H is with him (pullback entries on the 4H turn).

**Level and concept vocabulary** (share of trades mentioning): key level / "level" 78%, prior swing high/low as target or level 55%, daily/HTF level or POI 31%, BOS/breakout 30%, retest/pullback/re-entry 22%, sweep/liquidity 17%, range top/bottom 10%, IDM 6%, engulfing 3%, session high/low 3%, OC 1%. Stacked re-entries (ET1/ET2/ET3 on the same target) are common: 81 trades appear in several posts, and many posts show 2-4 positions.

**Timing:**
- First posts: London 38%, London/NY overlap 30%, NY late 21%, Asia 11%. Tuesday is the busiest day (25%); there are almost no weekend posts.
- Fill times under the first-touch rule lean to Asia (42%), but that is an artifact of chart windows starting at 00:00.

**"TP1 then reversal".** Of the 107 verified stop-outs, MFE before the stop was ≥1R in 62 (58%), ≥2R in 48 (45%), ≥3R in 35 (33%) and ≥5R in 19 (18%). Pre-trade only: 4 of 7 losers reached ≥2R first. The live/recap MFE is inflated by early first-touch fills.

Fixed-exit counterfactual (resolved trades only):

| | 1R | 2R | 3R | 5R | as planned |
|---|---|---|---|---|---|
| pre-trade | +0.65 | +1.47 | +2.01 | +2.86 | **+3.39** |
| all resolved | +0.34 | +0.70 | +0.88 | +1.07 | +0.93 |

His far targets beat banking early on the clean sample.

## 4. Engine comparison as of first_post_time (compare.py)

Scope: 243 FX trades with an entry (186 verified). XAU is excluded because the engine's `pip_size` has no gold class.

Every read is of state stamped at or before the first post:
- storyline machines and tradable bias in [A−3d, A];
- engine orders created in [A−5d, A];
- a match means the engine's entry is within max(his stop, 5 pips) of his.

TRAIN/TEST split at the median post time, 2025-12-02: 121 / 122 trades.

| class (first that applies) | DEFAULT (WD4) | + CT ladder (`gate_mode=counter_trend`) |
|---|---|---|
| **HAD_IT** (order in his direction at his price) | **8** (3%) | **22** (9%) |
| ORDER_ELSEWHERE (same-direction order at another price) | 37 | 60 |
| STORY_NO_ORDER (tradable bias in his direction, no order) | 48 | 69 |
| STORY_GATED (confirmed storyline in his direction, alignment gate failed) | 86 | 28 |
| PENDING_NO_BREAKOUT (storyline in his direction waiting for the lower-TF breakout) | 48 | 48 |
| OPPOSITE_STORY_ONLY | 4 | 4 |
| NOTHING (no M/W/D rejection storyline) | 12 | 12 |

**Controls** (the same tests with his direction flipped):
- **HAD_IT in the opposite direction: DEFAULT 10/243, CT 14/243.** DEFAULT's 8 matches are at chance level; CT's 22 against 14 is only modestly above it.
- Confirmed storyline in his direction 175 vs opposite 139. Tradable CT bias in his direction 146 vs opposite 85, which is a real but modest directional agreement.
- **A key level within his stop distance of his entry carries no information.** A 4H level is there for 242/243 entries and for 239/243 random prices 3-8 stops away; for D/W/M levels it is 219 vs 209. The level books are dense enough to sit next to any price.

**What blocked the engine** (CT config, 243 trades):

| reason | trades |
|---|---|
| min_rr | 39 |
| D storyline waiting for the 4H breakout | 24 (all PENDING: 48) |
| stop_cap | 17 |
| no D/W/M storyline at all | 12 |
| gate (W and D against) | 10 (all gated: 28) |
| zone_used | 5 |
| entry-TF CM never fired | 5 |

Under DEFAULT the gate dominates: STORY_GATED fails on W 59 times, D 47 and 4H 32. On the 22 CT matches, the engine's stop was 6.3 pips against his 8.6, its RR 6.1 against 7.3, and its entry 4.6 pips from his. The engine target was 48 pips away, while his targets in general are 76 pips. Only 8 of the 22 matched engine orders filled (9 were cancelled because the target traded first). Pre-trade only: the engine had the order by his fill time in 3 of 16 cases.

**Agreement does not predict his outcome.** His verified R barely differs by engine class: CT HAD_IT +0.24 (n=18), STORY_NO_ORDER +0.08, STORY_GATED +0.48, PENDING +0.29.

**Engine variants** (existing switches only). Each row shows coverage (HAD_IT on TRAIN and TEST), the opposite-direction control, the engine's orders over his active period, and the mean R of all the engine's own trades in that period:

| variant | TRAIN | TEST | control | orders | engine mean R |
|---|---|---|---|---|---|
| default | 2/121 | 6/122 | 10 | 2,400 | 0.00 |
| ct | 8 | 14 | 14 | 4,902 | −0.01 |
| gate 2of3 | 8 | 16 | – | 6,333 | −0.08 |
| gate none | 9 | 21 | – | 7,893 | −0.01 |
| allow_h4_origin + 2H | 8 | 18 | – | 7,373 | +0.01 |
| ct + 2H + engulf_bias + retest_bos + engulf model | 19 | 31 | 29 | 14,190 | −0.05 |
| **ct + min_rr 2 + stop caps 40/60** (chosen on TRAIN: coverage gain per order) | **19** | **22/122 (TEST, once)** | 18 | 8,449 | −0.05 |

Loosening the filters raises coverage, but the opposite-direction control rises almost as fast, and none of the variants makes the engine's own trades profitable.

**Engine candidates he took vs did not take** (CT orders in the 62 ISO weeks in which he posted an FX trade):
- 2,678 candidates, of which 21 were taken.
- Take rates by feature: fresh 19/2184 vs not fresh 2/494; A+ 3/206, A 7/929, B 11/1543; 4H entry 5/479 vs 1H 16/2199; D storyline 13/1436, M 4/196, W 4/1046; London or Asia creation 18/1702 vs NY 3/976.
- Median RR is 6.6 for taken vs 6.5 for not taken; median engine stop 6.1 vs 8.0 pips.
- The engine's own R was −0.30 on the 8 filled taken orders vs +0.09 on the 970 others.
- Best single TRAIN rule: `sweep_before_break == False`, lift 1.91 (4/351). **TEST, run once: lift 1.30 (5/396).** No engine feature separates the candidates he posts.

## 5. Recommendations (ranked by evidence)

1. **Entry refinement below H1 is the main gap.**
   - 55% of his trades are entered on 5m-30m, with an FX median stop of 8.9 pips (88% ≤15).
   - The engine can only build zones on 1H/4H, so it hits `stop_cap` (17), lands at another price (ORDER_ELSEWHERE 60) or fills on a different bar.
   - Spec 04 s2.3 (lower-TF breakout entry) is D and s2.6 is P because there is no sub-H1 data.
   - Action: add M15 data and implement 2.3/2.6 (15m/30m CM inside the HTF zone). Until then the engine cannot reproduce his entries, whatever the gating.
2. **Targets: use the farther liquidity target, not the nearest B-TF level, and keep RR high.**
   - `min_rr` is the largest single blocker (39 under CT).
   - His RR median is 8.5 and only 4% are below 3.5, so lowering `min_rr` is the wrong fix: the rr2cap variant raises coverage (TEST 22 vs 6) but its own trades average −0.05R, and the control rises 10→18.
   - Matched engine targets (48 pips) sit closer than his (76 pips median). He targets the prior swing high/low or untouched liquidity (55% mention it), often the storyline's final target.
   - Action: make T1 the storyline target (spec 03 s7 T2/T3) or the next un-swept swing on the B TF, and re-test with min_rr unchanged.
3. **Alignment gate: turn WD4 from a filter into a grade.**
   - Only 27% of his trades have W, D and 4H all with him, and in 60 trades D is against while 4H is with him.
   - Under DEFAULT, 86/243 are STORY_GATED (W fails 59 times).
   - The CT ladder lifts HAD_IT from 8 to 22 against a control of 10→14, and his outcomes do not depend on gate status (STORY_GATED trades +0.48R).
   - Action: make `counter_trend` (or D-led bias with W as a grade) the default, so that the gate filters less and grades more. Expect modest gains only.
4. **Lower-TF breakout confirmation.**
   - 48 trades sit on a D storyline that is still waiting for the 4H breakout; he enters on the 1H/15m break and retest (BOS/breakout 30%, retest 22%).
   - `allow_h4_origin + use_2h` removes PENDING (48→1) but moves them to STORY_GATED.
   - Action: allow a 1H/2H break to confirm a D storyline when the entry is inside the D rejection range, combined with recommendation 3.
5. **Level significance.**
   - "A level within the stop" matches a random price just as often (4H 242 vs 239, HTF 219 vs 209). Level presence cannot be used as evidence of agreement, nor as a strong engine filter.
   - Action: rank levels (fresh, recent, origin of a BOS, D/W only), retire stale M/W levels, and re-measure against this random-offset baseline.
6. **Exits (low priority, mixed evidence).**
   - 58% of stop-outs first reached ≥1R and 33% reached ≥3R, which is the TP1-then-reversal pattern he describes.
   - Fixed early exits lose to his far targets on the clean pre-trade sample (+2.86R at 5R vs +3.39R planned).
   - Action: if spec S5 (break-even / partials) is implemented, test a break-even move at ≥3R rather than banking at 1-2R.
7. **XAU.** 32 of 308 trades (10%) are gold with $5-9 stops. Add a pip class for XAUUSD (0.1) and caps of about $10-20 if the engine should cover gold.
8. **Do not tune grade weights on this sample.** No engine feature separates the candidates he took (TRAIN lift 1.9 → TEST 1.3, 21 taken out of 2,678), and his outcome is the same whether or not the engine agreed.

Limits: H1 data only; his broker feed differs by 1-3 pips; readings of low-resolution photos are approximate ("~" values flagged `approx`); the pre-trade sample with full levels is n=17, 15 of them from TRAIN.
