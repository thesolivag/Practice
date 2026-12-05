# asm-trade-review (study notes, independent)

Source: transcript (very noisy Nigerian-English ASR, last ~4 min is garbage) + ~35 frames viewed. Kevin's screen is TradingView, clock UTC+1, chart watermark "9/5/2025" (=9 May 2025, dd/m/yyyy; session ~10:29-10:55 UTC+1). "Yesterday" = Thu 8 May 2025. Chart axis times are UTC+1. NONE of the pairs shown (XAUUSD, AUDJPY, BTCUSDT) are in the local candle data, so prices below are pixel/label readings only.

## Topic & one-line summary
Class opens with a risk/patience/psychology talk, then Kevin reviews "yesterday's" clean setups (XAUUSD short, AUDJPY long) and teaches "fully bullish engulfing" on a 4H key level as a bias confirmation, followed by 1H break of structure/breakout entry.

## Rules taught
1. Not every trade wins; no 100% win rate; managing risk matters more than TA ("not all your trade go well ... managing risk is very very important") [~160-216 s] H.
2. Wait for the setup; do not force a trade, forcing creates "unnecessary losses" [49-120 s] H.
3. If the usual setup isn't there, use another way to the same bias: "10+10=20, 16+4=20, 19+1=20" (different models, same outcome) [356-436 s] M.
4. Both the high and the low of a candle that "sat into" a key level are targeted liquidity; "try to target both side" [835-865 s] M. Price swept the high into the key level then went straight to the low.
5. Sweep-into-key-level then straight down is a "clean, simple" setup (1H: inducement, key level, sweep into key level, straight down) [897-917 s] H.
6. Fully bullish engulfing = bearish candle followed by bullish candle whose BODY fully covers the bearish candle with no space left, AND it takes out the wick (sweep) of the bearish candle; i.e. "sweep and break in lower time frame" [960-1180, 1480-1550 s] M/H. Mirror for bearish engulfing.
7. Bullish engulfing at a (daily/4H) key level means "last night sellers were in control, now buyers are stepping in" [1380-1425 s] H. A plain engulf that does NOT take the wick is weaker ("price engulfs but will not take out this wick") [1520-1530 s] M.
8. After a 1H sweep+break, price returns to the order block (first move = "break of structure", then return, then "breakout" = continuation entry). He now calls the first one BOS and the later one the breakout [1555-1690 s] M.
9. Liquidity definition for TP: liquidity already tapped by a key level no longer counts; use the untapped one: "price already tap, so we cannot consider this as the liquidity, so we use this guy" [1760-1790 s] M. Take profit at the closest level to liquidity: "we use the closest level to liquidity, where is the next level" [1800-1825 s] M.
10. Execution ladder: daily bias -> 4H key level reacts -> look for fully bullish engulfing on 4H -> go 1H for breakout -> enter on the breakout candle, TP at the next key level/liquidity [1830-1945, 2050-2080 s] M.
11. Quote: "Entry on the constable ... I call that breakout, I have to my entry" -> entry is the 1H breakout (ASR garbled) [1899-1912 s] L.

## Definitions (as seen)
- 4H "open/close key level": horizontal line at the open/close (body edge) of a 4H candle. XAUUSD level 3364.58 sits at the body low of a red 4H candle on ~7 May (frame 704/760). H on geometry, M on which exact edge.
- AUDJPY daily key level 92.434: line begins at the 3 Apr 2025 daily red candle body edge (frame 1276). M.
- AUDJPY 4H key level 92.400 (frame 1344/1360): the bullish engulf sits on it. M.
- Engulf geometry drawn with rectangles + wick lines in frames 1004-1100 (green = bullish engulfing body fully covers prior body; wick shown separately).
- "Break closes body above/below" : a break = candle BODY close beyond the level (he repeats "full body ... closed below this key level") [795-802 s] H.

## Procedure
Daily first ("let me see if there was something on daily") -> 4H key level and what price did to it (close above/below) -> mark highs/lows as liquidity -> 1H for inducement + sweep + straight move -> engulfing check on 4H -> 1H BOS/return/breakout entry -> target next key level/liquidity.

## No-trade / invalidation
- No setup at the moment: wait ("patience") [42-120 s].
- A key level whose liquidity has already been tapped is not a target [1766-1779 s].
- Engulf without the wick sweep is not "fully" engulfing (lower quality) [1520-1530 s].

## Numbers
- Position-tool RRs displayed: gold 4.79; AUDJPY 4.32 and 4.17 (and ~6.6 on first box); he calls one RR "very sweet one ratio" [1914-1922 s].
- "13 minutes" mentioned about a 13-minute move giving the entry reason [1890-1900 s] (ASR, L).
- No explicit pip stop rule in this video (stops read from boxes below).

## Worked examples
| id | pair | TF | date/time (UTC+1 axis) | what he drew | entry / stop / target | result | Kevin's verdict |
|----|------|----|-----|------|------|------|------|
| A1 | XAUUSD | 4H->1H | Thu 8 May 2025; short box starts Thu 08 May 14:00 (1H, frame 932). Date certain (axis), start-time H | 4H level 3364.58 (body low of red candle ~7 May); price swept high (4H wick ~3414) into the key level then closed full body below it; 1H inducement -> key level sweep -> down. Lows marked 3308.34 and 3275.45 | entry ~3364.6, stop ~3373.9 (+9.27), target 3320.19 (-44.44), RR 4.79 (tool labels, frame 932). Price later reached 3275.45 low | Tool shows "Closed P&L 44.44" = target hit; price went on to 3275 | "very very clean, simple, straightforward, one of the cleanest and most simple setups of yesterday"; he had pre-marked the level the day before ("I was waiting for price to react there") [897-935 s]. Unclear if he personally traded it (L). |
| A2 | AUDJPY | D->4H->1H->30m | Bias: 4H bullish engulfing at Tue 6 May 2025 ~18:00 on level 92.400 (wick swept ~92.12-92.17). Entries Wed 7 - Fri 9 May | Daily key level 92.434; 4H fully bullish engulf; 1H BOS then return to order block; 30m breakout entries | Frame 1888 (1H box from Wed 07 May 19:00 to Thu 08 May 10:00): entry ~92.342, stop 92.107 (-0.235), target ~93.358 (+1.016), RR 4.32. Frame 2020 (30m): three boxes: (a) entry 92.271 stop 92.107 target 93.358 around Wed 7 May evening; (b) entry 92.505 stop 92.422 around Thu 8 May ~10:00; (c) entry 92.750 stop 92.608 target 93.342, RR 4.17, Thu 8 May 12:00 -> Fri 9 May 00:00 | Box (c) "Closed P&L 0.592" = target hit (high ~93.33 on 9 May). (a),(b) dashed paths head up too; outcome of (a),(b) not stated (L) | "Very clear one", "easy, very easy, straight forward"; the 4H engulf + 1H breakout is exactly what he explained "finish" [1940-2040 s]. |
| A3 | AUDJPY | 4H | engulf candle Tue 6 May ~18:00-22:00 | W-shaped dotted drawing under the candles showing sweep-then-break pattern (frames 1512-1800) | - | teaching drawing | illustrates "fully bullish engulfing" |
| A4 | BTCUSDT | 4H/1H | Fri 9 May 2025 ~00:00-10:00 | levels 94,269.2 and 93,457.8 (4H, frame 2120); 1H level 102,373.4 (frames 2264, 2312) | none | no trade shown; shown as example of key-level reaction (low wick tapped 102,373.4 around 10:00 on 9 May) | not discussed audibly (transcript garbage after ~2130 s) |

## Frame observations (second -> content)
- 760/796: XAUUSD 4H, axis "Tue 06 May 03:00 AM", "Wed 07 May 03:00 PM", "Thu 08 May 07:00 AM"; red lines 3364.58 (level), ~3308.34, top ~3415 line. Candle at 8 May ~03:00 has wick to ~3414 and body closing ~3355.
- 864: XAUUSD 4H zoom; line 3275.45 bottom = low; 3364.58 top; 3308.34 mid.
- 908/932: 1H; short position tool (stop 9.27, target 44.44, RR 4.79) from "Thu 08 May 02:00 PM".
- 972-1032: AUDJPY 4H on 9 May; empty future area used to draw demo candles (grey/green) for the engulfing explanation.
- 1276: AUDJPY Daily, line 92.434 from the 3 Apr candle; 1344: AUDJPY 4H line 92.400; 1360: engulf shown with crosshair on Tue 06 May 06:00 PM.
- 1512/1728/1800/1888: AUDJPY 4H with dotted "W" arrow drawn under the engulfing candle; 1888 1H long box (RR 4.32).
- 1936/1992/2020: 30m, three long boxes (see A2).
- 2120-2312: BTCUSDT 4H/1H; levels 94,269.2, 93,457.8, 102,373.4. No box.

## Contradictions / open questions
- Whether gold/AUDJPY boxes are Kevin's real trades or retrospective illustrations is unclear; he frames them as "setups of yesterday".
- Frame 2020 box (a): entry label 92.271 vs 1H box entry 92.342; both stop at 92.107. Likely two different TF entries on the same structure.
- "Fully bullish engulfing" definition includes wick sweep; but frames show 4H engulf candle where the engulfing candle also closes above a bearish body only partly (can't confirm "no space").
- First 700 s are generic psychology; no extractable numbers (ASR unreliable, e.g. "SN3PC", "iPhone" lines).
