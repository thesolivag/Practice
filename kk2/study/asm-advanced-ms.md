# asm-advanced-ms

## Topic & one-line summary
Recap of basic structure (external vs internal liquidity) then "advanced market structure": one HTF leg (e.g. 4H) is built from LTF (e.g. 30m) sweep -> break (BOS) -> inducement/internal-liquidity -> key-level tap -> expansion cycles, labelled A / B / C; ends with GBPUSD 4H real-chart examples on candles and on a line chart. (Hand-drawn zigzag schematics on GBPUSD 4H TradingView, clock 20:40-21:14 UTC. ASR: "eye/I"=high, "lake"=leg, "sparsion"=expansion, "engineer liquidity"=engineered liquidity/inducement, "IRF/IR timeframe"=higher timeframe, "strong eye"=strong high, "week"=wick.)

## Rules taught
1. Basic structure = rotation of highs and lows: price keeps breaking a high and the lows rotate [24-53]. H
2. BOS: price must CLOSE beyond a level: "Price ... close above a particular level. Then we have something to call a BOS, meaning that price is about to change direction" [63-78]. M (ASR muddled; "close" is explicit again at [147-152])
3. External liquidity = the swing highs (uptrend) / swing lows (downtrend) that are the structural/protected extremes; internal liquidity = the pullback points inside the leg. "Whenever a price takes out an external liquidity, it's always a retracement"; "when we take out an internal liquidity ... expansion" [97-133, 254-273]. M (which points are "external" vs "internal" is partly garbled, see Contradictions)
4. Take out external high -> expect reversal/retracement; take out internal low -> expect expansion [128-147]. M
5. Internal levels can act as liquidity OR as a structural level: "Price do treat them as either a liquidity or a structural level" [165-180]. If price takes the low and CLOSES back above it -> it was treated as liquidity -> expect expansion [184-199]. If price closes beyond it and keeps going -> structural (protected level broken) -> reversal signal [1218-1237: "former protected low ... when price takes it out ... most likely price wants to change the direction"]. M
6. Advanced structure = sweep + break (BOS) + inducement. Sequence on LTF inside one HTF leg: sweep of liquidity, BOS, internal liquidity (inducement) retraced to, break again, taps key level, expansion [319-385, 451-535]. H
7. After an external structure is taken out there is "always a retracement down to take out ... the internal structure", then a tap of the nearest key level/imbalance, then expansion to next high [479-515, 678-735]. H
8. "Engineer liquidity": price engineers liquidity (small sweep+break) close to a key level before expanding; it does not have to return to the original leg [588-616, 596-668]. M
9. A / B / C labelling: A = the swept (strong) low from which the leg starts (sweep + break), B = expansion high that breaks structure, C = the pullback low nearest to A (internal liquidity). "Price always come back to take out the C ... and then tap into a key level below the C ... and then expansion" [1031-1096]. H
10. Next cycle: once C is taken, the low made becomes the next strong low = new A; the new B = next high; a new C forms below it [1110-1195]. M
11. A leg can print its own mini engineered liquidity (a "great expansion"; then comes back for C again and a second expansion) [1286-1310]. L
12. Bearish version is mirror image: "the recent high closest to the strong high where the sweep occurred is always the point of liquidity, the internal liquidity to be taken out" [1410-1431]. H
13. Fractal: one 4H leg shows as ABC, ABC, ... on 30m; "if this is 4 hours, then this will be the 30 minutes inside the 4 hours" [895-985, 1325-1337]. H
14. Advanced structure always includes liquidity: "price has to sweep something, take out liquidity and trade close to a protected level before we see a break down" [1497-1516]. H
15. To turn bearish after a bullish run: sweep a high (liquidity), then break a low, take the inducement of that low, tap the protected-level key level, continue down [1604-1650]. M
16. Line chart is valid and "very, very important" for analysing a leg: asked "would it be advisable to do the analysis ... with the line chart", answer "You can do it on line chart ... line chart is very, very important" [1717-1751]. H. (Old lesson, kevin-advance-market-sturcture-pt3 [~650-675]: "easiest thing to do is to look for them on the line chart ... master it on the line chart, then on the candle chart"; pt2 [1144]: wicks/"weak" "don't appear on line chart" so inducement/sweep read differs.)
17. Key levels can be "open-close key levels" (body-based) [1876], to be taught later. M

## Definitions (exact geometry)
- Leg of price: one stretch top-to-bottom or bottom-to-top, e.g. "from this top to this place, one stretch" [392-410]; drawn as a parallelogram channel (frames 460-1020, right side) containing the same zigzag.
- Swing high/low in the schematics: apex of each zigzag; a short horizontal line drawn right of the apex marks that swing level (solid for a "strong/protected" swing, DOTTED for liquidity/internal lows in frames 692-916, 1036-1304).
- BOS: close beyond the last swing level (not wick) [147-152, 63-78]; sweep = price trades beyond a level then returns (wick-type) [535-540, 1758-1764]; whether a sweep is wick or body-close is not stated in this video.
- Strong/protected low or high = the extreme that created the BOS ("it's a protected low that took out A" [1228]).
- ABC: see rule 9-10 (frames 1140-1528: A at the sweep low ~1.1615, B at the expansion high ~1.1787, C at the first pullback low ~1.1657; later, second A/B/C set further right at 1.1646 / 1.1885 / 1.1681 labelled on lines).
- Price numbers in schematic frames are meaningless (drawn in empty space right of real candles).

## Procedure (as taught)
1. HTF (4H): read leg = sweep + BOS. 2. Drop to LTF (30m): inside the leg find sweep, BOS, inducement. 3. Identify A (swept low), B (expansion high), C (nearest pullback low = internal liquidity). 4. Expect price back to take C, tap a key level below C, then expand. 5. After C taken, new strong low = new A; repeat. 6. For reversals: needs liquidity sweep + break of the protected level + inducement taken + tap key level.

## No-trade / invalidation rules
- None stated as trading rules. Structural invalidation: protected level broken (closed beyond) means direction change; a level closed back through = liquidity only.

## Numbers
none given (no pips, RR, candle counts, sessions). Timeframes only: 4H leg ~ 30m inside; frames show toolbar TFs 45m/1h/2h/4h/D/15m.

## Worked examples
| id | pair | TF | window | drawn | decision | outcome |
|---|---|---|---|---|---|---|
| AM-1 | none (schematic) | n/a (4H leg / 30m inner) | drawn on blank area of GBPUSD 4H chart (Feb-Apr 2025 axis, irrelevant) | zigzags with swing lines, ABC labels, parallelogram leg | teaching only | n/a |
| AM-2 | GBPUSD | 4H candles then line chart | candles Dec 2024 - ~14 Feb 2025 (last price 1.2559-1.2560; axis labels Jan 13/15/20/22/27/29, Feb 5/10/12) | A, B, C drawn on candles; blue line chart overlay; 3 long boxes: ~Jan 20 2025, ~Feb 3 2025 (low ~1.2230 swept, entry ~1.2277, TP ~1.2545), ~Feb 11-14 2025 (entry ~1.2344, stop ~1.2311, TP ~1.2556) | "sweep -> BOS -> inducement -> take out inducement -> tap key level -> buy" [1753-1980] | long boxes shown reaching top; he states "we can see the buy again" [1940]; prices read from label stacks (L-M) |
AM-2 detail: [1758-1790] "sweep here ... A, B, C ... C is taking out the first, steps into the nearest key level, creates a new high"; second repeat "sweep again ... engineer liquidity ... key level ... open-close key level ... buy" [1854-1900]; third "same thing happened here" [1902-1945]. On line chart: "sweep, breakout, then inducements. Boom. Price came back, take out the inducements, tap into the key level and then we buy" [1955-1971]. GBPUSD is not in the supplied candle files, so AM-2 cannot be verified.

## Frame observations
- 16: GBPUSD 4H, replay-looking chart ending ~14 Feb 2025 at ~1.2559 high; crosshair Thu 30 Jan '25 14:00; TV toolbar 45m/1h/2h/4h/D/15m (4h active), bar style candles.
- 56-104: first schematic: bullish zigzag from low (~1.196) up with HH/HL, small horizontal lines on each HL/HH, final down arrow after breaking the last HL (BOS example).
- 196: second schematic: sweep above prior high, drop back to HL line, up (basic structure/ internal low closes).
- 292: bearish zigzag mirror (lower highs/lows with horizontal marks), downward arrow.
- 348: long multi-swing zigzag with blue circles = "one leg" sequence; ends Feb 27 2025 axis label.
- 460/540: bullish ladder + blue parallelogram at right = leg as channel with same zigzag inside (HTF leg vs LTF structure). 648: Lines menu open (trend line/horizontal ray), selected horizontal on a swing high.
- 784/916/1036: extended ladders; solid lines on highs, DOTTED lines on lows; green/black horizontals at 1.2054, 1.1992, 1.2149.
- 1140-1304: labels A (swept low), B (high), C (pullback low) typed with text tool; horizontals mark A (1.1646) and C (1.1681).
- 1388-1528: bearish mirror drawn (left) and a second ABC bearish-to-bullish pattern; circles show a messy range after C (1.1700-1.1850) at 1388.
- 1732-1752: zoomed-out candles; schematics under price. 1812/1848/1880/1904/1960/1980: real GBPUSD 4H candles with long position boxes; 1880/1960/1980 show blue line chart over candles; black zigzag + arrows drawn over the line chart peaks/troughs (1848 shows the structure re-drawn on the line).
- Frames sampled (viewed): 16,56,104,196,292,348,460,540,648,784,916,1036,1140,1304,1388,1420,1528,1648,1732,1752,1812,1848,1880,1904,1960,1980 (26).

## Contradictions / open questions
- External vs internal naming is inconsistent in ASR: [97-107] says "these highs are called the external liquidity ... why these lows are called the external?"; at [279-289] the protected points differ in uptrend vs downtrend. Needs the old pt1/pt2 raw transcripts to settle which swings are "external".
- "Close" is cited for BOS, yet sweep/inducement "take out" is not specified as wick vs close. Line-chart usage (closes only) implies sweeps appear as close-beyond on line chart, but old pt2 says wicks don't show on a line chart so "a valid sweep" there is read on candles. Unresolved.
- A/B/C definition: first set uses C as the pullback low after B; second paragraph [1286-1295] suggests a leg can become C when price "engineers liquidity" mid-expansion. Ambiguous.
- Real-chart long boxes are shown without verbal entry/stop/TP numbers; reading prices off the stacked axis labels is approximate.
- Statement that both highs and lows can be "liquidity or structural" removes any purely mechanical test: structural vs liquidity is decided by what happens AFTER the take-out (close back inside vs continuation). Code must handle that lag.
