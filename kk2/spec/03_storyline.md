# 03 - STORYLINE and BIAS (Kevin King SLK method)

Scope: how a directional bias ("storyline") is built from a higher-timeframe (HTF) key level, how it is graded, aligned, invalidated and turned into take-profit targets. Key-level geometry (open-close / V / A levels, freshness) is defined in the key-level section; here it is consumed through the interface in 0.2.

Source tags: `[SL]` asm-storyline, `[BB]` asm-building-a-bias, `[HG]` asm-how-to-find-good-setup, `[A1]` asm-all-in-1, `[PI]` asm-price-intention, `[AL]` asm-video1162557611 (alignment), `[WR]` asm-weekly-recap, `[D4]`/`[D5]`/`[D6]` asm-day-4/5/6, `[TN]` asm-things-to-note, `[TR]` asm-trade-review, `[TD]` asm-top-down.
Confidence: H = stated clearly and repeated or confirmed in frames, M = stated once or partly ASR-garbled, L = inferred or reconstructed from frames.
All study notes are ASR-based; no raw transcript or price data was re-checked for this section except where noted.

Settled user corrections (override anything the notes say):
- C1. Breaks are judged on the LINE chart, i.e. on closes only. Wicks never break anything.
- C2. The next-period external breakout is a probability GRADE. Next period = higher grade; same period = still valid, lower grade. Flag and grade, never drop.
- C3. Single-candle liquidity targets are optional (never gating).

---------------------------------------------------------------------
## 0. Conventions and data interface

### 0.1 Timeframes and ladders
TF order: M > W > D > H4 > H1 (3D, 2H, 30m, 15m exist in the lessons but are not part of the storyline ladder).

| Build (origin) TF `B` | Breakout TF `L(B)` | Source / conf |
|---|---|---|
| M | W | [SL] 1353-1381, H |
| W | D | [SL], [PI], H |
| D | H4 | [SL], [BB], [HG], H |
| H4 | H1 | [BB] 2273-2286 "can build from H4 or H1" ; H4->H1 is inferred, M |

- "One TF below means the very next, not two" [SL 1198-1400, BB 1326-1352] H. If the daily rejects, there is no reason to look at H1 [BB 2609-2616] H.
- Build from M, W, D ("majorly three") [SL, BB]; H4 and H1 are possible but weaker "the higher the time frame, the stronger" [BB 2273-2286] H. Default: `BUILD_TFS = {M, W, D}`, H4 optional flag `allow_h4_origin` (default false).
- Cadence (heuristic, not a gate): new month -> start at M, new week -> W, new day -> D [SL 486-560, A1 78-116, TN 912-919] H. In a state machine just run all `B` in parallel; cadence only sets which `B` the human looks at first.

### 0.2 Inputs (all causal, bar-close driven)
- Closed OHLC bars per TF (M, W, D, H4, H1). A bar is "closed" only when its period has ended. The current M/W/D candle can never confirm a rejection or a break [SL 774-785, AL 462-484, BB 2205-2256] H.
- Line-chart series per TF = the sequence of closes.
- Key level list from the key-level section: `K = {id, price, type in {OC, V, A}, origin_tf, side_hint, created_bar, fresh(bool)}`. `K.price` is the horizontal line price. Whether an OC level sits at the body edge and a V/A at the wick or body is owned by the key-level section (the notes disagree: [SL] body edge, [A1] wick). Storyline only needs `K.price`.
- Pair pip size and ATR(14) per TF (for tolerances).
- Candle boundaries (UNDETERMINED but evidenced): FX daily roll at 17:00 America/New_York, so 4H bars start 21:00/22:00 UTC and every 4 h after; weekly opens Sunday 17:00 NY (frames show 4H bars labelled 02:00/06:00/10:00/14:00/18:00/22:00 in UTC+1 in May, which matches a 17:00 NY anchor) M.

### 0.3 Definitions
- **Tap(K, bar)**: for a resistance level, `bar.high >= K.price`; for a support level, `bar.low <= K.price`. Wick counts as a tap (a tap is a touch, not a break).
- **Origin side** of K: the side price came from. `origin_side = ABOVE` (K acts as support) if the previous B close was above K, else `BELOW`. A close back on the origin side is a rejection.
- **Line vertex (swing) on TF X**, `n = SWING_N`: close `c_i` is a swing high if `c_i > c_j` for all `j` in `[i-n, i+n]`, `j != i`; swing low mirrored. It is only usable once `n` further closes exist (causal). The "A-shape" = swing high vertex, "V-shape" = swing low vertex. [BB] H on the idea, M on exact vertex rule (he switched to a line chart to find the last A, BB 2032-2060).
- **Break (of price P, direction up)**: a TF-X bar close `> P` (strictly). Down mirrored. Wick-only excursions and "trading beyond" are not breaks [AL 307-343 "it has to be a close first", BB 1595-1601, C1] H.
- **Most recent breakout (MRB) of TF X**: direction of the latest close-through of the then-last opposite swing (see 5.2) [AL, WR, D6] H.

---------------------------------------------------------------------
## 1. Storyline definition

A storyline on origin TF `B` is created only by BOTH conditions, in order:
1. **Rejection** on `B`: a `B` candle taps K and CLOSES back on K's origin side ("tap, reject, close") [SL 583-622, 1635-1643; BB 1253-1265; HG 867-890] H.
2. **Breakout** on `L(B)`: a close beyond reference `R` (section 3) [SL 1198-1542; BB 1517-1675] H.

"Where there is no breakout there is no storyline" / "no break-out, no storyline" [SL 1229-1239; BB 1679-1711] H. A rejection with no breakout is only a CANDIDATE; the pair is left alone, however long it takes [SL 1984-2112; A1 2125-2145 "no breakout = price not ready to move"] H.

Bias direction = away from K: rejection of a support K -> bullish; rejection of a resistance K -> bearish [BB 984-1018] H.

Nested confirmation: L-TF breakout confirms the B-TF direction (H4 break confirms D, D break confirms W, W break confirms M) [BB 1827-1843] M.

Bias is not a trade: a storyline only authorises looking for entries (entry models are out of scope here) [HG 40-62, 104-165] H. Price must still "show intention" [PI 01:19-01:44] H.

---------------------------------------------------------------------
## 2. State machine (per pair, per origin TF `B`, per key level K)

Machines are independent per (B, K); a pair may have several concurrently (e.g. monthly bullish + weekly bearish, tolerated [PI 13:27-13:58, 20:55] M-H). Merge in section 5.

### 2.1 States
| State | Meaning |
|---|---|
| `IDLE` | no active tap on any tracked K |
| `TAPPING` | current (unclosed) `B` candle has tapped K; nothing decided |
| `REJECTED_PENDING_BO` | a closed `B` candle satisfied the rejection; waiting for an `L(B)` breakout. Records `R`, `tap_bar`, `rej_bar_index` |
| `CHOCH_ONLY` | price closed beyond `R` but `R` fails the same-candle test (3.3). Not confirmed; waiting for `R2` |
| `CONFIRMED` | storyline active; carries `direction`, `grade`, flags, `K`, `R`, targets |
| `INVALIDATED` | terminal: a `B` close (or monthly rule 6) killed it |
| `DONE` | terminal: target tagged / superseded by new episode |

### 2.2 Transitions and the data needed (evaluated at each bar close, in this order, no lookahead)

**T1 IDLE -> TAPPING** (on every `L(B)` bar close, or intrabar on live data): some tracked K is tapped by the current `B` candle's range so far. Record `first_tap_L_bar` = first `L(B)` bar of this episode whose range touches K. Needs: K list, running OHLC of the open `B` candle, closed `L(B)` bars.

**T2 TAPPING -> REJECTED_PENDING_BO / INVALIDATED / IDLE** (only on `B` candle CLOSE):
- Valid rejection iff the `B` candle tapped K AND `close` is strictly on the origin side of K. A wick through K is allowed if the close is back on the origin side [SL 857-891] H.
- If `close` is at/inside/beyond K (past it on the far side): NOT a rejection [SL 857-878] H. State -> `IDLE`; if it closed beyond K, K is flagged `broken_by_B_close` (it is now "just a breakout" [BB 1192-1250]) and any earlier `CONFIRMED` machine on this K goes `INVALIDATED` (T7).
- Monday-tap-then-Tue/Wed-rejection means nothing until the weekly close; trades are sought the following week [SL 736-785] H. (Daily: tap at 03:00, rejection by 17:00 NY roll, nothing counts before the D close.)
- On success compute `R` (section 3) using only `L(B)` bars strictly before `first_tap_L_bar`. Record `rej_bar_index = index of this B candle`.
- Credit level: if several fresh levels sit inside the wicked zone, the credited K is the LAST fresh level price traded into before the reversal, not older/farther ones [SL 897-1049] M. If none is fresh, the only (non-fresh) level in the zone is used and `flag.not_fresh = true` (fresh is preferred not mandatory [SL 206-419] M-H).
- Same-candle rule for the rejection itself: tap and close must be the same `B` candle (a tap on one B bar and a close back on the next B bar is a new episode starting at that next bar) H.

**T3 REJECTED_PENDING_BO -> CONFIRMED** (on each `L(B)` bar close after the rejection candle's own close, plus the pre-close buffer below):
- Condition: an `L(B)` close breaks `R` in the storyline direction (bullish: close > R.price; bearish: close < R.price), AND `R` passes the same-candle test (3.3).
- Do not confirm from an `L` bar that closes while the `B` candle is still open; instead BUFFER it: `early_break = true` (the "same-day" breakout). When the `B` candle then closes with a valid rejection, an `early_break` converts to `CONFIRMED` with the lowest grade (3.5, C2). Reason: the `B` close can still turn the break into a plain breakout [BB 2205-2256] H and same-day breaks get stopped out by the still-rejecting candle [HG 306-343] H.
- Grade computed per 3.5; flags per 3.6.

**T4 REJECTED_PENDING_BO -> CHOCH_ONLY**: an `L(B)` close breaks `R` but `R` fails 3.3. Set `R2` (3.3). Flag `choch_seen`. Not a storyline [HG 1366-1420, 1699-1707] H.

**T5 CHOCH_ONLY -> CONFIRMED**: an `L(B)` close beyond `R2`. Grade per 3.5 (periods counted from `rej_bar_index`). Storyline confirmed with `flag.choch_first = true`. M (the notes say the "actual confirmation is the next break"; the nature of `R2` is reconstructed, L-M).

**T6 REJECTED_PENDING_BO / CHOCH_ONLY -> IDLE (abandon)**: any of
- a `B` close beyond K (T7 conditions);
- price has already reached the intended first target level before any breakout (target tagged => "conditions are done" [BB 2822-2862], [TR 1766-1779]);
- a newer fresher K gets a valid rejection on the same side (supersede; the older machine -> `DONE`).
There is deliberately NO time-based expiry (he waits "even after many days" [SL 2084-2112]); optional `PENDING_MAX_B_BARS` (default none).

**T7 CONFIRMED -> INVALIDATED** on the first closed bar of the invalidation TF with a close beyond the invalidation price (section 6). Also: opposite storyline confirmed on the same `B` with a larger grade -> old one `INVALIDATED` ("start a fresh storyline on the side with alignment" [PI 11:44-12:00] H).

**T8 CONFIRMED -> DONE**: final target tagged (section 7) or `B` TF re-enters rejection logic for a new K.

### 2.3 Overlap case (same price on two TFs) - modifies T2/T3
If a K on `B` coincides in price with a key level on `L(B)` (|price diff| <= `OVERLAP_TOL`), the sequence collapses: the effective origin becomes `L(B)` ("weekly KL is also a daily KL -> daily rejects daily") [A1 1401-1428, 1507-1575] H, i.e. run the machine with `B' = L(B)`, `L' = L(L(B))`.
- Take profit at the overlapping key level / nearest level, NOT the original (B-TF) swing [A1 1599-1613] H.
- Q&A "daily level overlaps a 4H level, can we use a 1H breakout": allowed, but you do NOT have a daily/4H breakout yet; take profit at the 4H breakout level and do not hold for the daily target "because the four hours has not aligned with the daily" [HG 1917-1991] M. Implement as: breakout on a TF two below `B'` is accepted but sets `flag.skipped_tf`, caps TP at the `L(B')`-breakout level, and sets the confirmed TF to the TF that actually broke.
- Conflicting statement [BB 2944-3125]: when D and W levels are exactly the same "you don't even need to look for breakouts". Conflicts with [A1] (still requires a 4H breakout). Default: breakout still required; optional param `OVERLAP_NO_BO` (default false) lets the overlap alone produce a CONFIRMED with grade `LOW` and flag `overlap_no_breakout`. M-L (he failed to find a live example).

---------------------------------------------------------------------
## 3. The breakout reference R

### 3.1 Definition (H)
For a BULLISH storyline (rejection of support K), `R` = the last swing HIGH ("A-shape") that price created on `L(B)` BEFORE it first tapped K. For BEARISH, `R` = the last swing LOW ("V-shape") before the tap. [BB 1517-1652; HG 1346-1354; SL] H. (Transcript letters A/V are confused; frames resolve it: buy -> last high, sell -> last low [BB f_02036] M-H.)

- "Last" = nearest in time, i.e. the final minor swing of the leg that runs into K, not the older bigger swing (USDJPY E2: A ~150.5 chosen, B ~151.2 rejected) [BB 2032-2060] H.
- Located on the `L(B)` LINE chart (C1): `R.price` = the close of the vertex bar. The notes' frames drew the line at the candle high/wick on the candlestick H4 chart (BB f_02064); C1 overrides: use the close of the vertex bar. Candle high/low are used only in the same-candle test.
- `R` is anchored at the FIRST tap of the episode (`first_tap_L_bar`); only vertices confirmed by bars strictly before that bar qualify (for `n = 1` the vertex index <= `first_tap_L_bar - 2`). This keeps it causal. M (the notes say "last A/V created before price tapped"; re-tap behaviour [BB 1855-1890] is not fully settled, see section 9).
- If the breakout only happens after price has gone to a later level, `R` is still the one before the original tap [BB 1855-1890] M.
- Break needs a close beyond even if "small": "even if it's a small close ... as long as we close above it with a full body" [BB 1595-1601] H. (C1: any close beyond `R.price` counts; no extra body-size test.)

### 3.2 Two accepted forms (H)
(a) sweep of liquidity then break of structure; (b) a plain break of structure with no sweep [SL 1401-1430; BB 1410-1440]. Both confirm. Record `flag.sweep_before_break` (a swept swing / wick beyond a prior extreme before the break) for grading only (non-gating). The sweep is only visible on candles (not on the line chart) [A1 1107-1138].

### 3.3 Same-candle exception (H)
Let `Rbar` be the `L(B)` bar whose close is the vertex `R`.
Test: does the `L(B)` candle `Rbar` (or, equivalently, any candle whose range forms the extreme at `R`) itself tap K, i.e. `Rbar.high >= K.price` (resistance K) or `Rbar.low <= K.price` (support K)? Equivalent phrasing: the same candle that formed the V/A also tapped the HTF level, "even if this one is one long wick and that wick is what formed it and also touched the higher timeframe" [HG 1366-1420, 1872-1897] H.
- If YES: breaking `R` is only a change of character (CHoCH, "50-50"); it is NOT a breakout [HG 1425-1511, 1660-1707] H. Set `R2` = the previous swing vertex of the same type, one swing earlier than `R` (further from K) - "move your breakout to the next one" [HG] M on the geometry of "next" (reconstructed: sketch f_1296-1408 shows breaking the first V = CHoCH; the next break is the real one) L-M.
- If NO: `R` is the breakout level.
- Consequence note from the lesson: price often moves slightly your way after the CHoCH and then reverses to the stop [HG 1897-1909] H. Hence CHOCH_ONLY is non-tradable.
- If `R2` also fails the test (it cannot, being earlier, unless the leg is a single long candle), step back one more vertex.

### 3.4 Wait for the B close (H)
Do not switch to the lower TF to confirm before the `B` candle has closed; otherwise `L` can show a break that the `B` close then invalidates [BB 2205-2256; HG 221-245] H.

### 3.5 Grade (C2)
`periods_after = (index of the B period in which the confirming L close occurs) - rej_bar_index`.

| periods_after | Grade | Note | Source / conf |
|---|---|---|---|
| 0 (same B period as the tap/rejection, or `early_break` buffered) | `LOW` | valid, flagged `same_period`; "not a great kind of setup" | [HG 306-364, 890-900, 1095-1115] H |
| 1 | `HIGH` | "best setup: very next day gives the 4H breakout" | [HG 260-295, 704-719] H |
| 2 | `HIGH` (slightly lower) | "or even if the next two days" | [HG 890-911] H |
| >= 3 | `MEDIUM` | still valid; no cut-off stated (A1: tap 16 Jan, break 18 Jan; BB E3: "at first we could not breakout, then finally") | [A1 1902-1916; BB 3796-3808] M |

Weekly->daily and monthly->weekly analogues of "next period" are an extension (the lesson is about daily->4H) L; default `GRADE_NEXT_PERIOD_BARS = {D:1-2, W:1-2, M:1-2}` of the `B` TF. Numeric score proposal: HIGH=3, MEDIUM=2, LOW=1; flags add or subtract (3.6). Never used to drop a storyline.

### 3.6 Flags (all non-gating, carried to the entry section)
`same_period`, `not_fresh` [SL 206-419], `choch_first`, `sweep_before_break`, `overlap`, `skipped_tf`, `counter_monthly` (5.4), `target_visible` (7: un-swept visible target present; its presence raises probability [HG 926-971] H), `multi_tf_entry_alignment` (computed in the entry section; here only reserved [HG 1011-1079] H), `internal_range_liquidity_present` [D6 1526-1548] M.

---------------------------------------------------------------------
## 4. Per-TF ladders (concrete)

| Storyline | Rejection on | Breakout on | Target |
|---|---|---|---|
| Monthly (M) | monthly candle close back off K (monthly KL tapped; M candle must close) | W close beyond R_W (last W swing before tap) | next monthly level; [PI 05:46] "monthly has not been confirmed" until a breakout |
| Weekly (W) | W close off K (Friday close) | D close beyond R_D | next weekly level / last weekly [SL 1548-1570, PI 16:20-16:40] |
| Daily (D) | D close off K | H4 close beyond R_H4 | next daily level; weekly target if aligned [D4] |
| H4 (optional) | H4 close off K | H1 close beyond R_H1 | next H4 level (weak) |

Notes:
- W->D: example GBPJPY weekly rejection (week of 7 Apr 2025, low 184.4, close 187.7 above level ~185.0), breakout when daily broke ~190.28 weeks later [SL E2] M. Run the same algorithm.
- D->H4: USDJPY 17 Oct 2025 tap 149.38 close 150.62, break above A (~150.5) on 19-20 Oct [BB E2] M.
- M->W: USDCAD: monthly bullish; weekly rejection; daily broke down so the weekly storyline flipped bearish [PI] M; monthly confirmation rule is symmetrical.
- A Monday tap on a weekly K with weekly rejection printed Tue/Wed does not start W until the Friday close; "start looking for trades the following week" [SL 736-785] H. So a weekly storyline only becomes `REJECTED_PENDING_BO` at the weekly close; its D breakout can only be counted from that point (plus early_break buffer).
- Allowed: trade on a rejecting-not-yet-closed daily with lower win rate [BB 1192-1250] H; implement as a flag `pre_close_attempt` (never a gate bypass; the machine stays `TAPPING`).

---------------------------------------------------------------------
## 5. Bias aggregation, alignment gate, no-trade rules

### 5.1 Outputs
`Bias(pair, t) = {dir in {BULL, BEAR, NONE}, driving_tf, grade, flags[], aligned_tfs, targets[], invalidation_price, counter_trend(bool)}`. Priority: the CONFIRMED storyline on the highest `B` whose direction passes the gate; ties -> higher grade -> more recent `rej_bar_index`.

### 5.2 MRB per TF (alignment state), causal
For X in {M, W, D, H4}: maintain `dir_X in {UP, DOWN, NONE}` and confirmed line-chart vertices `H_last` (last swing high), `L_last` (last swing low) with `n = MRB_SWING_N`.
- On each closed X bar: if `close > H_last.price` -> `dir_X = UP` (a "bullish BMS/breakout"); if `close < L_last.price` -> `dir_X = DOWN`. Otherwise unchanged.
- In a down-leg, flip to UP needs a close above the last A-shape; a test that closes back below keeps it DOWN [D6 888-1048] H. Current (unclosed) M/W/D bar never flips [AL 462-484] H.
- Direction = the latest of the two events; "only the most recent structure matters, ignore the rest" [WR 867-881] H. Structure is read on the LINE chart [WR 421-424, D6 687-711] H (matches C1).
- `MRB_SWING_N` default 2 (UNDETERMINED); the storyline `R` uses `SWING_N = 1` ("last minor high"). The notes never give a vertex size; see section 8.

### 5.3 Alignment gate (H)
Trade direction `d` is permitted only if ALL hold:
1. A CONFIRMED storyline in direction `d` exists (driving TF per 5.1).
2. `dir_W == dir_D == dir_H4 == d` ("weekly, daily and 4H must break the same way; if not, no trade") [WR 177-207, 260-269; D6 633-672; AL 1006-1058] H.
3. `dir_M` is `d` or does not contradict (else 5.4).
Variants stated in the lessons:
- With the monthly in view only W and D need agree [D6 591-633] M (ambiguous; two alignment statements are not reconciled). Default: require W+D+H4; if M is aligned and strong, H4 is advisory only (`GATE_H4_REQUIRED` default true).
- Two TFs (W+D or M+W) is minimum alignment; "the more multi-TF alignment the better" [AL 61-115] H. Use `aligned_count` as a quality score.
- 3D is an extra confirming TF (D6) M; optional.
- A daily bar against the HTF (daily bullish while M/W bearish) = wait, not buy: "daily is bullish does not mean we start buying" [AL 1700-1722] H. A bias in this state is `NONE` until D realigns.
- LTC example: M bull, W bear, D bull, 4H bear -> "no proper alignment, no reason to trade" [AL 1006-1058] H.
- Weekly says no clear direction / daily says nothing -> "no business with me" [WR 2104-2138] H. If only the daily gives a structure: wait until daily matches weekly, even if it takes days [WR 2140-2170] M.
- Partly overrides the "old daily/4H breakout" shortcut: complaints that D+4H "no longer works" were blamed on ignoring the weekly [WR 0-17, 227] H. So the D->H4 storyline alone is not tradable unless W (and M non-contradicting) agree.

### 5.4 Monthly opposition and counter-trend mode
- HTF (M/W) key-level reaction or draw on liquidity opposing the LTF setup => no trade, "however many TFs share the KL"; a monthly reaction overrides H4/H1/H2 signals ("a waste of time") [TN 38-39, 1114-1121] M-H.
- If M is bullish, W bearish: wait until D also goes bearish, then H4 MRB bearish; then W, D, H4 bearish "even if monthly is bullish" is tradable as a range sell, but TP must NOT be placed at the monthly key level (limited target) [AL 1076-1167] M. Set `counter_trend=true`, `flag.counter_monthly`, grade -1 step.
- Both storylines coexist (monthly bullish pending, weekly bearish active); not reconciled in speech [PI] M. Implementation: monthly storyline stays `CONFIRMED`/`CANDIDATE` and is reported, but the actionable bias is the lowest TF passing 5.3.
- Buy is re-enabled only when D gives a breakout back up (D close beyond its last swing/level) or the weekly closes above the key level: "if price closes above here on daily, strong indication price is ready to buy" [PI 23:15-24:15] M.

### 5.5 Explicit no-trade rules (checked every bar close)
| # | Rule | Source | Conf |
|---|---|---|---|
| N1 | No B-close-confirmed rejection (tap only, or close inside/beyond K) | [SL 765, 857-878; BB 1253-1265] | H |
| N2 | Rejection but no L-breakout (no breakout, no storyline) | [SL 1229-1239; BB 1679-1711] | H |
| N3 | Only CHoCH of the same-candle V/A | [HG 1366-1511] | H |
| N4 | W/D/H4 alignment missing | [WR; AL; D6] | H |
| N5 | HTF (M/W) opposes (draw on liquidity, KL reaction) | [TN] | M-H |
| N6 | Target already tagged / price ran straight to target with no retest ("conditions are done") | [BB 2822-2862; TR 1766-1779] | H |
| N7 | Unclear/messy chart ("even if you are waking up from coma you can easily spot it") - subjective; implement as score threshold only | [BB 2745-2811; HG 2; D6 1872-1880] | H (not codable exactly) |
| N8 | No visible target - treated as a grade penalty, not a hard gate | [HG 926-971] | M |
| N9 | Unclosed M/W/D candle used as confirmation | [AL; SL] | H |
| N10 | Breakout then opposite breakout (trap) - re-evaluate; the old storyline is invalidated by T7 | [BB 2520-2540] | M |
| N11 | "If you see no trade this week, check weekly and monthly" (do not flip to the opposite direction without them) | [TN 728-749] | H |
Also: bias != trade; "you do not have to be in a trade all the time" [HG 40-62] H. One trade per week is "good already" [A1 831-838]; this is a cadence, not a gate.

---------------------------------------------------------------------
## 6. Invalidation

| Storyline / bias | Invalidated by (checked on closed bars only) | Source / conf |
|---|---|---|
| Any storyline on `B` | a `B` close beyond K on the far side ("daily close above the zone flips it and invalidates the sell"; weekly close beyond the body flips the weekly) | [D5 470-547; A1 1249-1290] H |
| Monthly bullish bias (from monthly low) | a WEEKLY close below the monthly low. A wick below the monthly low is a sweep / possible fake-out, NOT invalidation | [PI 19:50-21:00] H |
| Monthly bearish bias | mirror: weekly close above the monthly high | symmetric, M |
| Weekly bias from KL | weekly close beyond "that body" (the K body edge, `K.price`) ; dips without a weekly close keep it | [A1 1249-1290] M-H |
| Daily storyline | daily close beyond K | [D5] H |
| Trade-level | stop = invalidation point of the entry model (other section); not a bias rule | [WR 1640-1652] H |
- Monthly low reference: use the extreme (wick) low of the monthly rejection candle as the invalidation PRICE; the test bar is a weekly close (consistent with C1: wick = sweep). Alternative (UNDETERMINED): the line-chart low vertex close. Default wick-low. M.
- "Admit the mistake": if a storyline is invalidated while in a trade, exit manually instead of waiting for the stop [TN 617-670] H (trade-management note for another section).
- A storyline that is `INVALIDATED` can restart at T2 on a new rejection.

---------------------------------------------------------------------
## 7. Take-profit selection (storyline-level targets)

Targets are produced when the machine enters `CONFIRMED`; entry sections use them for RR. All target logic ignores single-candle liquidity (C3: optional flag `use_single_candle_liq`, default false; if enabled, the un-swept internal range of a lone candle is one extra candidate [D6 786-824] M).

Candidate list (direction = storyline direction), each only if "untapped":
1. **T1 = the breakout level `R` itself** (the first broken A/V): "the first breakout level will be the target one, breakouts clear the internal-range liquidity" [BB 1776-1814] M.
2. **T2 = nearest un-swept swing extreme in the direction (visible target)** on `B` or `L(B)` that has not been tagged since it formed: "a very visible target ... in most cases price goes and takes it out" [HG 926-971; D6 1408-1450] H. For a sell this is the un-swept low; a level whose liquidity price already tapped is not a target [TD 1766-1776; TR 1766-1779] M-H.
3. **T3 = the next key level of the storyline's B TF** in the direction (weekly storyline -> next weekly level; daily -> next daily; monthly -> next monthly) [SL 1548-1570; BB 1776-1814; A1] H. "Use the closest level to the liquidity" [TD 1717-1823] M.
- After a daily rejection the first reaction point is the weekly level; if no weekly level is nearby, price "will pick a weekly around this place" [WR 840-865] M.
- Both high and low of a candle that sat in the key level are target liquidity (try both sides) [TR 835-865] M. Optional.
- Target advancement: advance from target i to i+1 only if a close (4H/B-TF close) beyond target i occurs: "if price gives a close below this guy I will not be targeting this one" [D5 1166-1174] H. Without such a close, TP stays at target i.
- Overlap case: TP at the overlapping/nearest key level, not the original swing (2.3) H.
- Counter-monthly: never target the monthly key level (5.4) M.
- Tap target before the breakout => storyline `DONE` (N6).
- Alignment-with-higher-TF check on the ENTRY level (does the 4H entry sit in a daily KL) is a grade flag, owned by the entry section [HG 1011-1079] H.
- Reward expectation (informational): daily/4H setups should offer at least 1:5 to 1:7 [HG 1997-2034] M.
- Order of targets by distance; if the nearest candidate gives RR below `MIN_RR` the machine still stays `CONFIRMED` (the trade is skipped in the entry section). `MIN_RR` UNDETERMINED (no number stated; study shows 1:4 to 1:11 realised).

---------------------------------------------------------------------
## 8. UNDETERMINED parameters and proposed defaults

| Param | Default | Why undetermined |
|---|---|---|
| `SWING_N` for `R` (line vertex size) | 1 | "last minor A/V" visually; no numeric rule |
| `MRB_SWING_N` | 2 | no numeric rule; n=1 is too noisy on H4 |
| `OVERLAP_TOL` | 0.05 x ATR14(B) (exact line match preferred) | notes say "same price" with no measure [D5 80, A1] |
| Candle roll | 17:00 America/New_York | inferred from 4H label times, M |
| `GRADE_NEXT_PERIOD_BARS` | 1-2 (HIGH), >=3 MEDIUM, 0 LOW | lesson only gives "next day or next two days" |
| `PENDING_MAX_B_BARS` | none | he waits indefinitely |
| `allow_h4_origin` | false | H4 build weak, ladder H4->H1 inferred |
| `GATE_H4_REQUIRED` | true | D6 says "monthly view needs only W+D" |
| `OVERLAP_NO_BO` | false | [BB] vs [A1] conflict |
| `R` source price | close of the vertex bar (line chart) | frames used wick high; C1 overrides |
| Monthly invalidation price | wick low of monthly rejection candle | C1 vs "low" wording |
| `MIN_RR` | 3 (advisory) | no stated floor; observed 4.3-11 |
| Re-tap anchor | `R` stays anchored at first tap of episode | see ambiguity A2 |
| Equal-close ("close exactly at K") | not a rejection (strict) | unspecified |
| Fresh flag | consumed from key-level section | notes self-contradict [SL 239 vs 356-361] |

---------------------------------------------------------------------
## 9. Open questions / ambiguities (ranked)

1. **Re-tap and anchor of `R`.** If K is re-tapped after a failed attempt (or after a pullback), is `R` still the last swing before the FIRST tap, or re-anchored to before the last tap? [BB 1855-1890] says "created before price tapped the HTF level" without defining which tap. Default: first tap of the unbroken episode. Impacts breakout timing.
2. **Same-candle exception geometry.** What exactly is "the next one" (`R2`)? We take the previous same-type vertex one swing earlier. Also how "same candle" is evaluated when the V-vertex is a line-chart close but the tapping is in a wick (we use candle high/low of `Rbar`). [HG 1366-1511, 1872-1897] only a sketch.
3. **Vertex size / what counts as the "last A/V".** The notes only show visual picking on a line chart (USDJPY). `SWING_N` and `MRB_SWING_N` are guesses; a micro-bounce just before the tap would make `R` trivially close to the tap.
4. **Overlap case behaviour.** Two incompatible statements: [A1] collapse to "L rejects L" and still need a breakout one TF lower; [BB] "no breakout needed" when D and W levels coincide; [HG] allows a 1H breakout but caps TP at the 4H level. Also the numeric tolerance for "same price".
5. **Alignment gate scope.** [D6] says with monthly in view only W+D are needed; [WR]/[AL] want W, D, 4H; [PI] tolerates monthly-bull + weekly-bear (counter-trend sell, TP capped below monthly). Whether 4H MRB is a hard gate, and whether monthly can veto, is unsettled.
6. Same-period breakout grade: whether an `early_break` (break inside the rejecting candle) must still stand at the `B` close (we only require rejection validity at close, not that price still sits beyond `R`).
7. Weekly->daily and monthly->weekly "next period" grade mapping is extrapolated from the D->H4 lesson.
8. Which level gets credit when K is not fresh and several levels sit in the wicked zone [SL 897-1049]; the notes' fresh definition contradicts itself.
9. Daily-close-before-confirm vs "you can trade while the daily is still rejecting" [BB 1192-1250]: kept as a non-gating `pre_close_attempt` flag; the exact entry rule belongs to the entry section.
10. Concurrent contradicting storylines (monthly bull vs weekly bear): precedence rule here is a proposal, not stated.
11. H4->H1 ladder is inferred; no worked example.
12. Candle timezone anchoring (17:00 NY) is inferred from frame labels, not stated.

---------------------------------------------------------------------
## 10. Pseudocode (reference implementation sketch)

```
on_bar_close(pair, tf, bar):                         # called for every closed bar, all TFs, in time order
  update_line_vertices(tf, bar.close)                # causal; vertex confirmed after n closes
  update_MRB(tf, bar)                                # 5.2
  for B in BUILD_TFS where tf == B:
     for m in machines[pair][B]: step_B_close(m, bar)    # T2, T7
  for B in BUILD_TFS where tf == L(B):
     for m in machines[pair][B]: step_L_close(m, bar)    # T1 (taps), T3/T4/T5/T6 (breaks)
  refresh_bias(pair)                                 # 5.1 - 5.5

step_B_close(m, bar):
  if m.state == TAPPING:
      if tapped(m.K, m.B_candle_so_far) and closes_on_origin_side(bar, m.K):
           m.rej_idx = bar.index; m.state = REJECTED_PENDING_BO
           if m.early_break: confirm(m, grade=LOW, flag=same_period)                  # buffered same-period break
      else if closes_beyond(bar, m.K): m.state = IDLE; invalidate_confirmed_on(m.K)
  if m.state == CONFIRMED and closes_beyond_invalidation(bar, m): m.state = INVALIDATED  # section 6

step_L_close(m, bar):
  if m.state == IDLE and tapped(m.K, current_B_candle):
      m.state = TAPPING; m.first_tap_L_bar = bar.index                                 # T1
      m.R = last_vertex_before(L(B), m.first_tap_L_bar, type=opposite_of_dir)           # fixed at first tap, causal
      m.same_candle = candle_of(m.R).range_touches(m.K); m.R2 = previous_vertex(m.R) if m.same_candle else None
  if m.state == TAPPING and broke(bar.close, m.R) and not m.same_candle: m.early_break = True   # buffered, same-period
  if m.state == REJECTED_PENDING_BO:
      if broke(bar.close, m.R):
          if m.same_candle: m.state = CHOCH_ONLY                                        # T4
          else: confirm(m, grade_from(periods_after(m.rej_idx, bar)))                   # T3
  elif m.state == CHOCH_ONLY and broke(bar.close, m.R2):
      confirm(m, grade_from(periods_after(m.rej_idx, bar)), flag=choch_first)           # T5
  if m.state in (REJECTED_PENDING_BO, CHOCH_ONLY) and target_tagged_before_breakout(m): m.state = IDLE   # T6
(Bias is read only from `CONFIRMED` machines; `TAPPING`/`early_break` never produce a bias.)
