# Bias and target: the old live bot (slk/) vs kk2

Script: `python3 -m kk2.compare.bias_target kk2|bot|report` (its docstring has the full protocol).
Outputs: `bias_target.json`, `bias_target_tables.md` (all tables, incl. the trade-through variants).
It reuses `side_by_side.py` for data, bot import/config, cached entries, the M15 exit walk, costs and CIs.

## Verdict

| question | winner | by how much | how sure |
|---|---|---|---|
| Bias: agrees with Kevin's own direction (his 308 trades) | **kk2** (graded trade bias, and its D bias) | Trade bias: 72% vs 67% agreement, and kk2 has a direction more often (66% vs 48%). Paired score (+1 agree, −1 against, 0 none): kk2 graded +0.29 vs bot +0.16. On TEST: +0.46 vs +0.23, diff −0.23 [−0.41, −0.02]. D bias: 66% vs 60%, paired diff −0.22 [−0.35, −0.10] | Moderate. TEST (once) and ALL CIs exclude 0. TRAIN alone does not (−0.05 [−0.19, +0.09]). kk2 primary's trade bias ties the bot (diff 0.00), but it has a direction on only 25% of his trades. |
| Bias: agrees with his course and Telegram bias calls | kk2, nominally | Course: kk2 D 15/17 vs bot D 6/8 (bot has no D bias on half). Markup: kk2 on his TF 14/16 vs bot 8/13 | Weak: n = 17 and 16. |
| Bias: predicts the next 1-5 days of price | **nobody** | Every TF of both engines: 5-day hit rate 48-50%, mean move −0.05 to +0.02 ATR, all CIs include 0. Bot − kk2 per TF ≈ 0 (e.g. trade −0.01 [−0.09, +0.07]) | Sure that neither bias has forward edge at 1-5 days. |
| Target: best rule on identical entries | **the bot's fixed 3R**, not kk2's story target | On every entry set, 3R beats the story target net. Bot entries: +0.29R [+0.09, +0.48]. kk2 primary: +0.12 [−0.01, +0.25]. kk2 graded: +0.03 ALL, +0.12 LATE [−0.01, +0.24]. Chosen on the early half: bot → native 3R, kk2 primary → 2R, kk2 graded → nearest KL. The story target was never chosen. | Clear on bot entries. On kk2 entries the story target is worst or near worst, but each CI touches 0. |
| Target: does any target make either engine profitable (later half, once) | no | Bot native: −0.07R [−0.55, +0.54] (n = 211). kk2 primary 2R: −0.22 [−0.29, −0.14]. kk2 graded nearest: −0.19 [−0.28, −0.08]. Bot − kk2: +0.15 [−0.34, +0.76] and +0.12 [−0.40, +0.73] | Not significant between engines. kk2 is clearly negative; the bot's CI is wide. |
| Target: which rule puts the target where Kevin does | **kk2's rule** | His median target is 8.5R (all 218 full-level trades) and 5.5R (17 pre-trade setups). kk2's rule (story if it pays 3.5R, else the next level that does) is nearer his target than 3R on 154 of 213 trades (p < 0.001). It is within 25% of his target on 22% vs 6% for 3R. On the 17 setups: 11 vs 6 (p = 0.33). | Sure on all trades. Not shown on the 17. |

Plain answer:
- **Bias: kk2 is closer to Kevin.** Its graded trade bias and its D bias agree with the direction he actually trades more often than the bot's, and the gap holds on TEST. Neither engine's bias predicts price over the next 1-5 days, so being closer to Kevin's bias is not, on its own, a trading edge.
- **Target: the bot's 3R pays better and kk2's story target pays worst.** That holds on kk2's own entries too: swapping kk2 to 2R/3R/nearest adds about +0.1R per trade. It is still negative after costs. kk2's target rule, though, is the one that resembles Kevin's targets. So kk2's targets look like his and lose more; the bot's look less like his and lose less.
- Nothing here makes either engine profitable after costs.

## What was compared

- **Data and execution.** Same as SIDE_BY_SIDE:
  - cTrader bid M15, 27 symbols, 2022-12-01..2026-12-04.
  - Limit fills on touch, with a 1-pip trade-through variant in the tables.
  - Stop-first on a shared M15 bar. A stop that gaps fills at the open.
  - Spread table, plus 0.5 pip slippage on stop exits.
  - Month-cluster bootstrap CIs.
- **Old bot.**
  - Clean worktree of `origin/claude-kevin-king` @ a3c167f, imported read-only.
  - The engine files (story/entry/kk_paper/live/settings/levels/structure/candles/terms) are unchanged from 8ae1cd0, which SIDE_BY_SIDE used, so its cached entries apply.
  - No DB, no Telegram, no broker.
  - The worktree was removed afterwards.

## Part 1: bias

How bias is read:
- **When.** At every daily close (17:00 New York) with closed bars only.
- **Bot.** `slk.live.pair_state` runs on H1 cut at that close, with the live 3-year history window. It produces the rows the live run stores.
  - M/W/D bias is `slk.standing.standing(rows, tf, tf_trend, close_at_target)`, which is what the live run shows.
  - 4H bias is `tf_trend(H4)`, the structure trend. The bot has no live H4 story.
  - Trade bias is the side of the most recently confirmed story that is still CONFIRMED and tradable.
- **kk2.**
  - M/W/D/4H bias is the MRB structure direction (the alignment input).
  - Trade bias is `StoryEngine.bias()`. Primary uses the W+D+4H gate; graded needs 2 of M/W/D/4H.
- **Kevin's side.**
  - His trades are read at `first_post_time` and his Telegram bias posts at the post time.
  - Course bias records are read at their window end, as in `run_replay`.
  - The engine value used is the one at the last daily close before that time.
  - TRAIN/TEST is the compare.py cut (2025-12-02 09:20 UTC). The course uses split.json.

Agreement with Kevin. Each cell is agree / records where the engine has a direction (chance 50%), [95% CI], and the share of records with a direction.

| source | bias | bot | kk2 primary | kk2 graded |
|---|---|---|---|---|
| his trades, ALL (308) | trade | 98/147 = 67% [60, 73], cov 48% | 63/76 = 83% [74, 91], cov 25% | 145/202 = 72% [64, 79], cov 66% |
| his trades, TRAIN | trade | 49/80 = 61% | 26/33 = 79% | 65/104 = 62% |
| his trades, TEST (once) | trade | 49/67 = 73% [62, 84] | 37/43 = 86% [75, 95] | 80/98 = 82% [71, 90] |
| his trades, ALL | D | 97/163 = 60%, cov 53% | 204/308 = 66% [60, 72], cov 100% | (same as primary) |
| his trades, ALL | 4H | 177/291 = 61% | 191/308 = 62% | |
| his trades, ALL | W | 92/147 = 63% | 189/308 = 61% | |
| his trades, ALL | M | 122/217 = 56% | 181/308 = 59% | |
| course bias records (17) | his TF | 5/7 = 71% | 14/17 = 82% | |
| Telegram bias posts (16) | his TF | 8/13 = 62% | 14/16 = 88% | |

- **The bot often has no bias.** It has none on 30-52% of Kevin's trades at M/W/D, and on 52% for its trade bias. Part of the reason is that the live bot ends a story at its target (`close_at_target`), which leaves the bias empty.
- **kk2 per TF almost always has a direction.** kk2 primary's trade bias is the most accurate when it has one (83%), but it rarely has one.
- **The two engines often disagree.** Where both have a direction, they agree on 74-79% of days per TF and on 84% (primary) / 75% (graded) for the trade bias.
- **Neither bias has forward edge.** Measured as the move in the bias direction after the close, in ATR14(D) units:
  - The best 5-day mean is kk2 W at −0.007 [−0.06, +0.05].
  - The bot's trade bias is −0.04 [−0.10, +0.02].
  - All 1-, 3- and 5-day hit rates are 48-51%.

## Part 2: target

Identical entries, only the target changes. Rules:
- **Bot targets.**
  - Native: 3R + 60 entry-TF bars.
  - Story = tp2.
  - 2R.
  - Partial: 50% at 2R, stop to break-even, rest to the story target.
- **kk2 targets.**
  - Story: the native order target. A re-walk matches the engine's own exit on 99% of trades.
  - 3R and 2R.
  - Nearest: `next_target()` at the order's creation.
  - The same partial scheme as the bot.
- **R basis.** R multiples are of the limit risk.
- **Selection.** The target for each entry set was chosen on entries before 2024-12-01 by net mean R. The later half was then reported once.

| entries | target | trades | win | gross R [CI] | net R [CI] | max DD R | EARLY net | LATE net [CI] |
|---|---|---|---|---|---|---|---|---|
| bot | **3R native (chosen)** | 498 | 27.7% | +0.31 [+0.03, +0.61] | −0.05 [−0.33, +0.28] | 96 | −0.03 | −0.07 [−0.55, +0.54] |
| bot | 2R | 498 | 36.5% | +0.27 | −0.08 | 99 | −0.05 | −0.12 |
| bot | story | 498 | 16.3% | +0.02 | −0.35 [−0.66, 0.00] | 207 | −0.34 | −0.36 |
| bot | partial | 498 | 36.7% | +0.15 | −0.20 | 150 | −0.17 | −0.24 |
| kk2 primary | story (native) | 1801 | 11.6% | −0.07 | −0.31 [−0.46, −0.16] | 590 | −0.28 | −0.33 |
| kk2 primary | 3R | 1801 | 25.3% | +0.05 | −0.19 [−0.27, −0.11] | 344 | −0.16 | −0.21 |
| kk2 primary | **2R (chosen)** | 1801 | 34.4% | +0.08 [+0.01, +0.15] | −0.15 [−0.22, −0.08] | 289 | −0.07 | −0.22 [−0.29, −0.14] |
| kk2 primary | nearest | 1801 | 31.5% | +0.03 | −0.20 | 386 | −0.16 | −0.24 |
| kk2 primary | partial | 1801 | 34.3% | +0.00 | −0.24 | 454 | −0.20 | −0.27 |
| kk2 graded | story (native) | 4402 | 12.9% | +0.07 | −0.17 [−0.28, −0.04] | 912 | −0.04 | −0.29 |
| kk2 graded | 3R | 4402 | 25.3% | +0.09 [+0.04, +0.14] | −0.15 | 676 | −0.12 | −0.17 |
| kk2 graded | 2R | 4402 | 33.8% | +0.09 | −0.14 | 637 | −0.09 | −0.19 |
| kk2 graded | **nearest (chosen)** | 4402 | 34.1% | +0.12 [+0.03, +0.23] | −0.12 [−0.21, 0.00] | 598 | −0.04 | −0.19 [−0.28, −0.08] |
| kk2 graded | partial | 4402 | 33.7% | +0.07 | −0.17 | 803 | −0.08 | −0.25 |

- **With 1-pip trade-through fills**, the LATE net of the chosen targets is:
  - Bot: −0.11.
  - kk2 primary: −0.30.
  - kk2 graded: −0.27.
- **On every entry set, the story target has the worst or second-worst net and the deepest drawdown.** The partial scheme does not rescue it.

Kevin's targets, measured in R of his own stop:
- **Rules compared.** 3R, 2R, and each engine's story target at his post time in his direction. Also kk2's nearest key level, and kk2's full rule (story if it pays min_rr 3.5, else the nearest level that does).
- **His targets are far.** The median is 8.5R over 218 trades with entry, stop and target, and 5.5R on the 17 pre-trade setups.
- **Fixed 3R undershoots.** Its median error is −5.5R; it is within 25% of his target on 6% of trades (pre-17: 18%).
- **Story targets overshoot.** The bot's has a median error of +5.2R and kk2's +4.9R. Each matches 12-15%.
- **kk2's nearest level is far too close.** Its median is 1.0R.
- **kk2's full rule matches best.** Median error −1.3R, 22% matched (pre-17: 24%). It is nearer his target than 3R on 154/213 trades.

## Limits

- **Course and Telegram bias samples are tiny** (17 and 16), so they cannot separate the engines. The trade-direction test carries the bias verdict.
- **His trade direction is only an implied bias.** Most of his entries are on 15m-2H charts, and here every sub-4H chart is mapped to 4H.
- **The bot has almost no M bias.** The data starts 2022-12, so the history is short for M stories.
- **Bot bias is computed the live way, once per daily close, so it is slow** (about 40 minutes on 4 cores). It is causal by construction: bars after the close are cut before each call.
- **The 25% match tolerance and the partial-scheme details are choices of this report, made before looking at the results:**
  - Break-even applies from the bar after the partial.
  - If the story target is inside 2R, the whole position goes to the story target.
