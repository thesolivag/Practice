# asm-consistency-rule

## Topic & one-line summary
Not a chart lesson. Zoom talk on the prop-firm **"consistency rule"** (max share of total profit allowed from one day) and how to plan around it: choose a withdrawal/profit target first, divide by the consistency % to get a daily profit cap, size risk and RR so one winning trade never exceeds the cap. Contains almost all the numeric risk/sizing statements in my three videos, but they are prop-firm planning arithmetic, not the SLK entry method. Duration ~2214 s. All 82 frames are speaker/participant tiles (webcam, name cards such as "Kelvin", "Joshua Abel"); there is NO chart or whiteboard visible, so everything comes from the ASR (Whisper small, noisy, `$100` often means `$100K`). Independent study; no earlier implementation/analysis used. (Frames sampled: 164, 228, 288, 528, 604, 860, 1316, 2108 - all identical webcam; index diffs only reflect tile switches.)

## Rules taught
1. **Understand it before trading it.** "something that you really do not understand... very difficult to succeed" [21-41]; "accounts with consistency rule is not really difficult to pass... when you do not understand it, it becomes very difficult and sometimes impossible" [79-98]. H.
2. **Analogy (20 biscuits)**: eating all 20 in one day leaves none; eating 4/day lasts 5 days; the 5-day eater has the better method [103-224]. Consistency = spread profit, don't take it all in one day/trade. H.
3. **Purpose**: protects the firm (removes "gambling" / "betting kind of behavior", e.g. the $25,000 made on a USDJPY short from a $25K account) and protects the trader from over-risking so the account lasts longer [235-300, 1281-1355]. H.
4. **Downside**: you cannot pass in one day / one trade; it also caps the profit you can show in a day [245-336, 1904-1912]. H.
5. **Percentages vary by firm: 20%, 30%, 40% mentioned** [375-385, 497-507]; "all firms have a different percentage" [499-507]. H.
6. **Daily cap = consistency % x the total profit you target to withdraw.** "In a single day do not make more than this $400... you can make $350, $300 but do not make more than $400" [616-650]. H.
7. **Plan from the start**: first decide the withdrawal target, then the cap, then size [838-866, 2052-2062, 2092-2103]. "It forces you to become disciplined by all means... as you are planning your trade you are also planning your account size and what you are going to take" [872-890]. H.
8. **When a trade would pay more than the cap, close it at the cap and stop for the day**: "this setup can give you $2,000 if you go to TP... at $400 you have to exit the trade and you are done for that day; next day take again; close at $400 or $350 or $200 or $100, it does not matter" [747-793]. H.
9. **Consistency limits the PROFIT, not the risk**: "You can even risk 1%, you can risk 2%... it is your target that matters, not the risk" [1873-1883]; a trader could risk $800 on a 100K and hit 1:1 and be done for the day [1893-1900]; "it just limits the profit cap for the day... is not like it's limiting your risk" [1904-1916]. H. (He adds "that is not the kind of trading we do" [1931-1933].)
10. **Not compulsory to reach the cap**: "No, it's not compulsory. Don't go above that amount. Just stay below it" [2029-2040]. H.
11. **Breaching it on one day spoils it**: example of days 1-2 within the cap and day 3 "way above": the ratio is broken; his fix wording is unclear ("I go increase the consistent zero" / "unless now what you have to do...") [2063-2093]. L (likely: you'd need more total profit to dilute the ratio).
12. **Evaluation vs funded**: in the example firm ("Marvin"/"Mavin" 100K, ASR) the evaluation phase has no consistency rule and no minimum trading days (can pass with one trade); the funded account has a 20% consistency rule [452-482]. A follower's $2,600 funded profit was paid only $462 because of the rule [514-531]. M.
13. **Psychology**: "it will help you control your emotion, psychology... fight against revenge trading" [1805-1823, 2183-2198]; helps beginners "keep your emotion intact, help you with planning your trades, planning your account" [2183-2200]. Remedy if you keep over-risking: take a firm without consistency or fund from capital/previous profit [1753-1765]. H.
14. **Higher-RR trading makes it easy**: "your trades are usually 1:4" so risk need only be $200 per trade on 100K to chase the $4,000 target; "why should you blow your account when you are risking $200 on a 100K" [1719-1742]. H.

## Definitions
- Consistency rule (as he uses it): no single day's profit may exceed X% (20/30/40) of the total profit used for the payout/target. Cap per day = X% x target. He frames it with the *target you set* (e.g. the withdrawal), not the account balance [1370-1380, 1509-1527].
- Evaluation phase targets quoted: phase 1 = 8%, phase 2 = 4% [1383-1392]. M.

## Procedure (his planning flow)
1. Choose total profit target (withdrawal or phase target).
2. Cap/day = consistency% x target.
3. Min trading days = target / cap (e.g. 4000/800 = 5).
4. Choose per-trade risk and RR so that one winning trade <= cap (e.g. $200 risk at 1:4 = $800; $400 risk at 1:2 = $800).
5. If TP would exceed cap, close early at cap and stop for the day; do not exceed.
6. Repeat daily until target met.

## No-trade / invalidation rules
- Stop trading for the day once cap hit ("you are done for that day") [767-771, 1581-1583, 1899-1904].
- Do not exceed the cap on any day [650-668, 782-794].
- Don't trade a consistency account without planning/understanding it [79-98, 1663-1666].

## Numbers (all of them)
| context | numbers |
|---|---|
| Firm percentages | 20%, 30%, 40% exist [375-385]; example firm funded = 20% [481]. |
| Example A (20K account) | target withdrawal $2,000; 20% = $400 daily cap [550-650]; stay below $400 (350/300 fine). (Later a 20K example uses $1,000 target -> $200/day [1497-1560].) |
| Example B (100K, funded, 20%) | target 4% = $4,000; cap 20% = **$800/day**; $4,000/800 = **5 trading days** minimum [897-985]. Risk $200 (0.2%) with RR 1:4 -> $800 [1029-1042, 1719-1733]; risk $400 ("not involved to 0.5%" ASR; = 0.4%) with RR **1:2** -> $800 [1105-1122, 1150-1167]. Also "1:4... throughout the week only 1:2..." [1130-1160] (garbled). 5 such days "inside the 30 days" [1171-1176]. |
| Daily drawdown (100K) | said "$400" [1215-1222]; with $200 risk "20 trades" to blow [1243-1251] => implies real limit $4,000 (4%); ASR/slip of tongue, flag. "almost impossible" to lose 20 in a row [1254-1260]. |
| Phase-1 100K, 20% | target 8% = $8,000; cap $1,600/day [1397-1424]; taking profit at $1,500 still passes [1459-1476]. |
| 20K account, $1,000 target, 20% | cap $200/day; risk **$50 at 1:4 = $200**, or risk **$100 at 1:2 = $200**, then done for the day [1527-1593]. Five days x $200 = $1,000 [1618-1635]. |
| 30% rule, 100K, target $4,000 | cap = 30% of $4,000 (= $1,200, not said aloud) [1666-1690]. |
| Risk % | can risk 1% or 2% regardless of consistency [1873-1883]; examples of $200/$400 on 100K = 0.2%/0.4%. "Respect trade will always be less than 0.5%? No" [1865-1880]. |
| Alternative target | someone could target 10% ($10,000 on 100K) -> cap $2,000/day at 20% [1971-1985]; "$50,000" with 20% rule is possible if you calculate [1993-2003]. |
| Over-cap example | $2,600 made, $462 paid [514-531]. |
| RR habit | "your trades are usually 1:4" [1723-1728]. |
| Trade/time limits | none (no number of trades per day stated; psychology/RR only). Session/time-of-day rules: none. |
| Stop sizes | none stated in this video. |

### Cross-reference only (OLD raw transcripts, not my assigned video; context)
- `kevin-qns-pt1`: stop loss by default 10-15 pips on regular USD pairs, 15-20 on JPY pairs, most entries 5-10 pips; he avoids setups needing > 15 pips; RR "at least 1:5", 1:10 possible; "risking 500 on a 50k and getting 1:5". `kevin-weekly-recap`: "my stop loss are not more than 20 pips". `kevin-structuring`: example risk $250 on a 50K/100K-type account (0.5%), 1:4 = $1,000, needs $4,000 to pass; "90 percent of my entry are from four hours or two hours" (`kevin-entry3`). These are consistent with the planning maths here (low risk, high RR).

## Worked examples
No chart trades. The "worked examples" are the arithmetic cases above (A: 20K/$2,000/$400; B: 100K/$4,000/$800; C: 100K phase-1 $8,000/$1,600; D: 20K/$1,000/$200; E: 30% rule). No pair/timeframe/outcome.

## Frame observations
All frames: webcam of "Kelvin" (blue cap) or a black card with a participant name ("Joshua Abel"); no TradingView, no whiteboard, no paper visible (he says "let me get a paper" [107] but it is not shown). Index diffs spike (31-72) only at tile switches (e.g. t=112,164,228,564,860,1316,2108).

## Contradictions / open questions
- "$400 daily drawdown" vs "20 trades x $200" => $4,000; ASR-dropped zero (or misspoken). Confirm 4% daily loss.
- "Risk 0.5% (ASR) $400 on 100K" is 0.4%; the 0.5% figure may be a limit he mentions earlier in other lessons.
- Statement "you can risk 1-2%" sits uneasily with his usual small risk (0.2-0.5%) elsewhere; he distinguishes consistency (profit cap) from risk.
- ASR confuses "$100 account" with "$100K"; reconstruct by context (100K).
- How a breach is repaired is unclear (rule 11).
- This video does not state per-trade risk % for the SLK method, trade count limits, or time-of-day rules.
