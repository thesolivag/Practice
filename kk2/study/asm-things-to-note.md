# asm-things-to-note  (EURGBP loss post-mortem + EURJPY/GBPJPY top-down, 4 Nov 2025)

Source: transcript (clean-ish English, ~2090 s), ~45 frames viewed (replay mode on EURGBP; live on GBPJPY/EURJPY). Clock on screen 08:20-08:53 PM UTC+1 (= ~19:20-19:53 UTC) on Tue 4 Nov 2025 ("today is just on the fourth" [883]). H1 candle data confirms prices (EURGBP ~0.8819 at 19:00 UTC).

## Topic & one-line summary
Kevin corrects "little mistakes": he took a self-described A+ lower-TF buy on EURGBP (stacked key levels D/4H/8H/3H/2H/1H + BoS + inducement) and lost because he did not check HTF structure/draw-on-liquidity first. Then re-does the day with the correct top-down (month -> week -> day) on GBPJPY and EURJPY to show what he should have traded.

## Rules taught
1. **Structure first, entry last.** "Whenever we trade, before anything, structure comes first. If you are placing structure as the second thing, you're already wrong." [389-409]. "structure, we always [put] before anything else" [473]. A stack of key levels across TFs (his "A+") does NOT override wrong-side structure. H.
2. **Top-down starts at the period boundary:** new month -> start analysis on Monthly; new week -> start on Weekly; then Daily, then 4H and below. "at the start of a new week, we start with our analysis from the weekly... at the start of a new month, monthly" [912-919, 1726-1734]. Starting from 4H "you only focus on the buy" [944]. H.
3. **Draw on liquidity after a full-body close.** "whenever we have a full body close above a wick like this, as long as it's in a trending market, the next draw on liquidity is this high. This body/wick that gave us the close will be the next draw on liquidity" [553-584]. EURGBP: last week closed (full body) above a prior wick -> target = take out that high; any sell below it is "a waste of time" [708-716]. H on rule, M on exact geometry (see Definitions).
4. **Market shows you what you want to see.** Biased on a sell you see sells; biased on a buy you see buys [521-528, 600-616]. Corollary: confirm HTF direction before looking at LTF. H.
5. **Admit the mistake immediately; close the trade, don't wait for the stop** [617-670]. If you realise you are on the wrong side: "just generally close the trade, even if you will not necessarily need to wait for it to eat your stop loss", do not hope for a retracement to exit at breakeven. He did this: "Before I got invalidated, I realized my mistake and then I closed the trades on loss" [345-353]. H.
6. **Losses are normal;** limit losses, let wins outweigh [132-191]. (Philosophy, no number.)
7. **Monthly key-level reaction overrides lower-TF signals.** GBPJPY: price reacted from a monthly key level and last month closed back below ("tap into it and reject and close below" = the two things wanted "before we move to the next timeframe" [1114-1121]). Hence "whatever bear we are seeing on H4, H1, H2 is just a waste of time" is said about the wrong-direction signals when the HTF bias is the opposite; here he says on GBPJPY no buys at all ("no way we'll be looking for buys on this pair because of last month's close") [1138-1151]; weekly has NOT yet confirmed bearish (needs weekly close below the key level / "breakout to the downside on weekly") [1161-1177] so sells are allowed only with a lower-TF reason and he found none on H4/H1/H2, therefore "no trade, protect capital" [1227-1237]. H on logic, M on ASR wording ("bear/safe" = sell).
8. **Two things before dropping to the next TF:** price taps the level AND rejects/closes away from it [1114-1121]. M-H.
9. **Never buy randomly - a buy must be "within a key level"** [806-811]. Price not reacting from any key level => he concluded price would go lower and come back before buying [825-839]. H.
10. **Single-candle / all-time-high candle logic (EURJPY monthly):** a lone candle standing out (possibly ATH) with nothing above/around: "it does not mean that when we wake up we'll just buy. We want price to drop into a reasonable zone: at least half of this candle first, or drop into the key level, before we start looking for buys. If there were key levels around, we'd look at those; since there is none, we wait for price to drop into at least 60% [sic, ASR; likely 50-60%] of that zone" [1359-1393]. M (number uncertain: "half"/"60%").
11. **CRT-style weekly reversal needs a continuation entry.** Weekly candle shows a CRT (candle range theory) -> "they use two timeframes below... find entries on four hours, skip daily" [1404-1430]; but he still needs "a continuation" (his model) on the lower TF before entering; "if weekly doesn't give us a CRT, then you confirm this continuation model" [1473-1503] [ASR garbled; meaning: continuation model is the entry trigger, CRT/weekly reversal is context]. M.
12. **Use the MOST RECENT breakout/continuation zone** (for 1H and above): if 1H forms a continuation, price doesn't touch it, then forms a newer one, use the newest; "as long as you are not dealing with 15/5/10/30 min... price always deal with the most recent" [1781-1860]. Reason given: price is still in premium/discount, hasn't reached target. Answer to a student whose first marked entry was never tapped: yes, forget the first, follow the new one. H.
13. **Wait for the continuation after a key-level tap, not just the reaction.** "Even if I want to sell from this place... I'm not going to sell just because price is reacting from here. I also want price now to come into this place and then give me that sell setup I'm looking for again" [2020-2064]. If lower-TF and daily are "not in line" he keeps waiting; "I preach patience" [1925-1931]. H.
14. **Stop loss on the entry model:** the candle that caused the rejection (the one that formed/created the break) is the stop; options "either here or this particular one", but one candidate stop was huge so he did not use it [1529-1576]. Stop shown ~49 pips (see example E4). M.
15. **Alternative reading on higher-TF entry:** Do I think it's reasonable to wait for a daily key level after a break? "If you believe it is reasonable to wait, then you have your answer" [1913-1925] (non-answer; defers to student's patience). L (no rule).

## Definitions (geometry)
- "Draw on liquidity" after full-body close: line he drew on EURGBP at **0.87937-0.87939**. On weekly (f_00564) the line starts at the prior weekly candle region and sits near the top of the body/lower wick area of the 20 Oct 2025 weekly candle; on D (f_00288) it touches the top of a daily body below a long upper wick; on 8H (f_00316) it sits at the top of a bullish body that gave the close above. He says "this body that gave us the close, this wick..." - I read the level as the **body (close) of the candle that was closed above** being the line to be taken out, not the extreme wick. LOW-MEDIUM confidence; replay needed. Price in fact rallied through it (4 Nov 09:00 UTC high 0.88099) and kept rising (data).
- Key level "KL" lines he draws are horizontal rays at a candle body/wick edge (e.g. GBPJPY monthly 202.573 on W/4H, 202.076 on M; EURJPY monthly 172.442 and 178.839).
- "Continuation model": three-candle thing ("that three candle thing", [1763-1769]) - structure break then pullback into a key level then another break (the entry). Exact geometry not given here.
- "Inducement" mentioned as overlapping series of key levels + BoS [409-423].

## Procedure (his stated correct order)
1. New month: Monthly chart (is price reacting from a monthly KL? last month's close?). New week: Weekly (last week's close vs prior wick/body -> draw on liquidity).
2. Daily: structure, KL, reaction; 4H.
3. Only then 2H/1H for the continuation/entry model; 4H break -> entry via 1H/2H.
4. Entry = continuation model; stop at the rejection candle; TP1 / TP2 by R multiples.
5. If wrong side: close immediately.

## No-trade / invalidation
- HTF (monthly/weekly) draw on liquidity or KL reaction opposes the LTF setup -> no trade, however many TFs share the KL.
- Price taps a HTF level but has no lower-TF confirmation (no continuation model) -> do not trade the first reaction.
- Weekly not yet broken (no weekly close below the KL) -> only sells with LTF reason; none existed on GBPJPY => no trade.
- Lone/ATH candle: no buys until price retraces >= ~50-60% of it or reaches a KL.
- "Don't catch a falling knife / don't take lower-TF noise": lines 2038-2084.

## Numbers
- Stop ~49.4 pips on EURJPY sell (position tool: stop 0.494 = 49.4 pips [f_01672]); TP1/TP2 said "one ratio eight" / "one ratio 20" [1676-1692] - ASR; probably 1:1.8? and 1:2.0, tool drawn as 1:1 in f_01672; UNCERTAIN.
- "at least half / 60%" of the ATH candle.
- No time-of-day rule. No pip filters besides the above.

## Worked examples
| id | pair | TF | date | drawn | decision | outcome |
|---|---|---|---|---|---|---|
| E1 | EURGBP | 4H/D/W replay | 4 Nov 2025 (and the day before) | stacked KL at one zone (D, 4H, 8H, 3H, 2H, 1H); BoS + inducement; weekly full-body close above a wick; D/W trend up; ascending trend line on D/W (0.87416, 0.87315 lines) | took big-risk sell/buy ASR-ambiguous ("I actually had a buy entry around this key level" [210-218], then "I had my sell continuation" [267]) - read as SELL from the KL (lower TF) against the bullish D/W. Closed at a loss before invalidation | LOSS (his): price kept rising through 0.87937 (data: 4 Nov 09:00 UTC high 0.8810, close 0.8820). Correct plan: look for entries that take out the 0.87937 high. |
| E2 | GBPJPY | M, W, D, 4H | 4 Nov 2025 | monthly KL (price rejected; ~202.07-202.57), W line 202.573, 4H line 198.732; D lines 201.498, 200.647, 200.306 | No trade (bearish bias but no entry on H4/H1/H2; "protect capital") | Price fell 202.55 -> 199.87 same day (data) i.e. missed move he chose not to chase. |
| E3 | EURJPY | M, W, 2H, 1H | 4 Nov 2025 | monthly lines 178.839, 172.442; W line; 2H/1H lines 178.024, 177.853, 177.737, 177.576, 177.512/519, 176.990, 176.634 | SELL after continuation on 1H; position tool in f_01672: entry ~177.519, stop 178.013 (49.4 pips), target 177.025 (~49.4 = 1R shown), actual "TP1 1:?8, TP2 1:?20" | Price went to ~176.1 (frame 1716-1748: low 176.134-176.159). Hit target. He had missed the first 1H continuation ("this one missed"), took a later one. |
| E4 | EURJPY | D | 4 Nov | D line 177.185 (body low of 29 Oct candle) | "price may trade into this level tomorrow", reaction sell expected (f_01892 drawn retrace to 177.185 then down arrow to ~175.0) | not shown |

## Frame observations (frame sec -> content)
- 208 EURGBP 4H replay, KL ray 0.87937 through a bullish 4H body; last candle ~0.8819. Date 4 Nov 25.
- 288 D chart: ray 0.87937 and 0.87416; arrow drawn down from the top of the bullish daily wick to ~0.875.
- 316 8H: same 0.87937 line, small arrow from a tap down.
- 348/428/460 2H: ray 0.87939 + inner 0.8790 box; hand-drawn zigzag "reaction then drop" (a short-lived retest of 0.87939 followed by a down arrow).
- 512 D wide: ascending trendline from ~Jun; 0.87416 and 0.87939 rays.
- 564/680 W: weekly candles Oct 20 'Mon 20 Oct 25', rays 0.87939, 0.87315; trend line.
- 744 M: monthly EURGBP ray 0.88190 and 0.87315.
- 980 GBPJPY M: rays 205.371 (red arrow at the wick top), 202.076, 200.219, 199.078; circle on 2024 May-Jul double top candles.
- 1068 GBPJPY D: rays 201.498 / 200.647 / 200.306; last candle 199.945.
- 1136 GBPJPY W: ray 202.573 at old top; this week's bearish candle to 199.93.
- 1204 GBPJPY 4H: ray 202.573, 198.732; price breaking down.
- 1276 EURJPY 2H; 1368 M: rays 178.839 and 172.442; ATH candle upper wick ~178.8; 1404 W: ray ~178.73; 1476 2H: rays 178.024/177.853/177.737/177.576; 1544 2H: more rays down to 176.634/175.245.
- 1640 1H: rays 178.024, 177.853, 177.737, 177.584, 177.510.
- 1672 1H: short position tool (stop 178.013 / entry 177.519 / target 177.025).
- 1716/1808 1H with 176.990 and 178.839; 1892 D EURJPY ray 177.185; 1992 EURGBP 4H (back to the loss, 0.88158 live); 2056 EURJPY 2H with diagonal retest to 177.185 and arrow down to ~175.0.

## Contradictions / open questions
- ASR flips "buy"/"sell" ("save", "says", "bear"): E1 direction of the losing trade is inferred; transcript 210-228 says "buy entry" yet he calls the loss "on the wrong side... trending upward" (-> the losing trade was a SELL against an uptrend; "my share continuation" = my sell continuation).
- "Closing on loss before invalidation" vs "stop loss will be the rejection candle": no conflict, but no stop-adjust rule given.
- Rule 7: "weekly has no confirmation" yet he says "no way we'll be looking for buys" - HTF monthly rejection blocks buys but does not authorise sells until LTF continuation exists. Not fully stated.
- Exact line geometry for the "draw on liquidity" (body vs wick) unresolved.
- Numeric TP multiples garbled.
