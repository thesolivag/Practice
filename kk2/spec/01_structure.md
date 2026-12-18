# 01 - Market Structure (SLK / Kevin King)

Source tags: `[note-slug §rule]` (study notes in kk2/study, prefix `asm-` dropped). Confidence H/M/L.
Settled (user ground truth, override any note): (S1) breaks are judged on the LINE chart (closes) only, never wick-vs-body; (S2) next-day external breakout = probability GRADE (flag, never drop); (S3) single-candle liquidity targets optional.
Where notes say "full-body close" [building-a-bias §7, trade-review], implement as CLOSE beyond level (S1); "small close is fine" is consistent.

## 0. Data model
```
Bar{t,o,h,l,c}           # per timeframe TF in {M,W,3D,D,4H,1H,30m,15m}; only CLOSED bars used for structure
LineSeries(TF) = [(t, c)]  # close series; ALL swing/break logic runs on this
Level{price, side, t_formed, tf}
```
Wicks (h,l) used ONLY for: sweep detection (sec 5), tap detection (touch of HTF key level), inducement/sweep marks. [S1; memory feedback; all-in-1 §8 H]
A bar still forming is never a break (monthly "must close first") [video1162557611 §2 H; how-to-find §3 H].

## 1. Swing points on the line chart
Rule SW1 (H-M) [advanced-ms def; key-levels §6; all-in-1 §3,§5]: swing high = local peak of the close line ("A" shape), swing low = local trough ("V" shape).
```
def pivots(closes, k=K_PIVOT):            # K_PIVOT default 1
    for i in range(k, n-k):
        if all(c[i] > c[i-j] and c[i] >= c[i+j] for j in 1..k): high(i)   # tie: equal closes -> earliest bar is the pivot
        if all(c[i] < c[i-j] and c[i] <= c[i+j] for j in 1..k): low(i)
    # pivot is CONFIRMED only after k later closes (no lookahead: repaint-free)
```
Rule SW2 (alternation, H on idea / M wording) [all-in-1 §5]: pivots must alternate high/low. If two highs in a row, keep the higher; two lows, keep the lower (zigzag collapse). A low becomes a **HL only if it produced a subsequent high that exceeds the previous high (HH)**; a low that did not produce a new high is "skipped" (not a structural low).
Rule SW3: Swing price = the CLOSE of the pivot bar (S1). (Kevin's drawn lines sit at wick extremes on candles for HH/HL [all-in-1 defs, M] and at body junction for A/V KLs [key-levels defs] - both are within wick/body noise of the close line; closes govern breaks. Drawn-line price is a display option only.)
Labels: HH/HL/LH/LL by comparing each confirmed pivot with the previous pivot of same type.
Trend state (basic MS): UP if last two confirmed highs/lows are HH+HL; DOWN if LH+LL; else RANGE-transition. Use only the LAST reversal; do not read far-left history [all-in-1 §3 H].

## 2. Range
Rule RG1 (H) [all-in-1 §6]: range = [HL, HH] (bull) or [LH, LL] (bear) = the last confirmed protected-low and the last extreme high after it. Everything outside is ignored; advanced structure is analysed only inside it.
```
Range{lo=HL.price, hi=HH.price, t0, t1}   # bull; bear mirrored (hi=LH, lo=LL)
```
Rule RG2 (M) [all-in-1 §7,§10]: bull structure is lost only on a CLOSE below the HL on the bias TF (weekly: weekly close). Wick below = sweep, not invalidation [price-intention §9 H].
Rule RG3: a "trading range" inside a counter-aligned higher TF (M bull, W/D/4H bear): sell the range, TP limited to range low, not the monthly KL [video1162557611 §7 M].

## 3. BOS, BMS, CHOCH, breakout (naming resolved)
Notes use BOS/BMS/breakout/CHoCH loosely. Canonical mapping for code (confidence per row):

| Term | Definition (close-based) | Source |
|---|---|---|
| BOS (continuation) | close beyond the last same-direction swing (bull: close > last confirmed swing high) | advanced-ms §2 M; all-in-1 [BOS label] M |
| BMS (basic market structure shift / reversal) | in bear structure: close ABOVE the last A-shape (last confirmed swing high = LH). Mirror for bull: close below last V (last HL). Wick above that closes back below = NOT a BMS ("still bearish") | day-6 §7 H |
| Breakout (HTF-tap qualified) | see sec 4 | building-a-bias §7, how-to-find §10 H |
| CHoCH | break of the swing created by the SAME bar that tapped the HTF KL: 50-50, NOT a breakout; confirmation is the next break | how-to-find §11 H |
| External break (EXB) vs internal break | EXB = break of the swing that bounds the range/last tap-origin swing; internal = break of a minor swing inside the leg (visible on line chart). Roles: one gives direction, one gives entry continuation | all-in-1 §17 M-L |

```
def classify_close(i, state):
    if state.trend==UP   and c[i] > state.last_high: return BOS_UP
    if state.trend==UP   and c[i] < state.last_HL:   return BMS_DOWN   # protected low closed through
    mirror for DOWN
```
Tie-break: close exactly equal to level = NOT a break (strict inequality). Min-distance filter: none ("even a small close" counts) [building-a-bias §7 H] -> `BREAK_EPS=0` default.
Break event record: `Break{tf, dir, level, t_close, kind in {BOS,BMS,BREAKOUT,CHOCH}, ext: bool}`.

## 4. HTF-tap-qualified breakout (the SLK confirmation)
Used by the storyline module; structure module must expose it. [storyline §11-13; building-a-bias §5-8; how-to-find §10-11; day-6 §10]
```
def breakout_level(tf_lower, tap_time, direction):          # direction of the TRADE
    # direction=BUY (HTF rejection of a V level): last swing HIGH (A) formed BEFORE the tap
    # direction=SELL: last swing LOW (V) formed BEFORE the tap
    pivots = confirmed pivots on tf_lower line series with t < tap_bar.t_start
    if tap bar itself created the candidate pivot:            # same-candle rule
        candidate = that pivot -> mark as CHOCH_LEVEL; breakout_level = NEXT earlier pivot of same type [how-to-find §11 H]
    return candidate                                          # nearest, NOT the larger older one [building-a-bias defs, M]
def breakout_confirmed(level, direction): first lower-TF CLOSE beyond level after tap, on a closed bar.
```
- Lower TF map: M->W, W->D, D->4H, 4H->1H (->30m->15m only if no pivot on 30m: "remove tapping candle") [storyline §11 H; trade-review-1 §6-7 H/M].
- Sweep+break (QMR/"Quasimodo") and plain break both qualify; sweep optional [storyline §12 H].
- Wait for HTF candle close before calling the breakout valid ("daily must end") [building-a-bias §12 H].
- Breakout also valid when it only occurs after price reaches a later HTF level; still "last swing before the tap" [building-a-bias §11 M].
- Next-day GRADE (S2) [how-to-find §5-6 H]: let `d_rej` = date of HTF-rejection candle close, `d_brk` = date of breakout close. `grade = A` if d_brk > d_rej (next day or within ~2 days: "even next two days"), `grade = B` if d_brk == d_rej. Never filter. Same-day risk reason: HTF candle still rejecting.
- Nested confirmation: 4H breakout confirms D direction, D confirms W, W confirms M [building-a-bias §9 M].
- No breakout => no storyline, regardless of how many rejections [storyline §13,§15 H].

## 5. Sweep, liquidity, inducement
Sweep (H-M) [advanced-ms §5,§14; price-intention §9; video1162557611 §10]: price trades beyond a level (wick allowed) and the CLOSE returns inside. 
```
sweep_high(level): bar.h > level and bar.c <= level   # (candle chart wick; same bar) 
sweep_high_multi: h>level then close back <= level within N_SWEEP_BARS (default 1)
structural_break instead: close beyond level and stays (=> section 3 break)
```
Resolution is lagged: a taken level is "liquidity" if close returns inside, "structural" if closes beyond and continues [advanced-ms §5 M]. Code must classify after the fact (event, then resolve within N_SWEEP_BARS).
Take external liquidity -> expect retracement; take internal liquidity -> expect expansion [advanced-ms §3-4 M; external/internal naming partly garbled].
- External liquidity = range-bounding swing highs/lows (HH / HL protected); internal = pullback pivots inside the leg (C-type).
- Liquidity already tapped by a key level no longer counts as target [trade-review §9 M].
Inducement (IDM) (M) [day-5 defs; day-6 §6,§17; weekly-recap-2 defs; advanced-ms §6]: the most recent minor pivot (internal liquidity) on the trade side of the range, nearest the entry key level, formed before/at the move; it must be swept (taken) before the entry zone is valid. For sells, IDM high candidate prefers a bullish candle; for buys a bearish candle [day-6 §17 M]. IDM must not take out the single-candle (prior week/day) extreme [day-6 §17 M - S3: optional].
```
def inducement(range, direction): last confirmed minor pivot of opposite type between last BOS and current price, nearest the KL.
inducement_taken = wick (h>=idm.price for sell side) after idm.t  # wick-based taken (S1: sweeps use wicks)
```
Engineered liquidity (L-M) [advanced-ms §8]: small sweep+break near a KL before expansion; treat as IDM instance, optional.
Missing IDM at entry level = skip/risky [building-a-bias nodrade M]; "no inducement on 30m -> may use 15m" [trade-review-1].

## 6. Advanced structure sequence (AMS) and ABC
Sequence inside one HTF leg on LTF [advanced-ms §6-10 H; day-5 §7 M]:
`SWEEP(A) -> BOS(B) -> pullback to C (internal liquidity/IDM) -> C taken -> tap nearest KL below C -> EXPANSION -> new A = low made at C, new B...` (bear: mirror).
```
state machine (bull): S0 wait sweep of strong low A
 S1 A swept (wick below, close back) -> S2 BOS: close > last swing high = B
 S3 pullback: C = nearest pullback low to A (internal liq); S4 C taken (wick) -> S5 tap KL below C -> S6 expansion (next BOS above B)
 on S5/S6: A:=low at C; B:=new high; loop. Fail: close below A on bias TF => structural, bias flips (RG2)
```
- Reversal variant: sweep a high, break a low (close), take IDM of that low, tap protected KL, continue [advanced-ms §15 M].
- Fractal: one 4H leg = ABC cycles on 30m [advanced-ms §13 H].
- Needs liquidity: "price has to sweep something ... before we see a break" [advanced-ms §14 H].

## 7. "Most recent break only" and alignment
Rule MR1 (H) [video1162557611 §2,§4; day-6 §2]: the structure state of a TF = direction of its MOST RECENT confirmed close-through of a key swing. No need to maintain HH/HL labels for bias.
```
def tf_direction(tf):   # on line series, closed bars
    last = most recent Break(kind in {BOS,BMS,BREAKOUT}) -> .dir  (UP/DOWN)
    # trading below level without a close is NOT a break (M must close)
```
Retests/ later "reversal" moves counter to it are noise until an opposite close-break occurs [video §5 H].
Alignment (H) [video1162557611 §1,§3,§6; weekly-recap-2 §1; day-6 §2]: TF stack order M, W, 3D, D, 4H (3D optional: "if you don't have 3D use 1D" [weekly-recap-2 §9]).
```
aligned(dir) = all(tf_direction(tf)==dir for tf in STACK)   # A+ requires W,3D,D,4H [+M]
levels: ALIGN3 = M,W,D ; ALIGN4 = +4H ; minimum tradable = W+D (or M+W) same side + 4H storyline [video §1 H]
disagree (e.g. M up, W down, D up, 4H down) -> NO TRADE [video §6 H]
D agrees with 4H but opposes W/M -> NOT a trade; wait for D to align [video §9 H]
M disagrees with W,D,4H (all same) -> trade only a trading range, target short of M level [RG3 M]
```
Score = count of agreeing TFs (more = better). Counter-direction: only reversals, ignore. Weekly bias from a rejection also needs weekly close; "build bias from highest TF where a fresh level reacts" [trade-review-1 §5 H].
Most-recent-ZONE rule (M) [things-to-note §12; things-to-note-2 §5; day-5 §9]: when multiple continuation/KL zones exist at 1H and above, use the newest unmet one; skip a CM/KL already used before the breakout [day-4 §6 H].
Re-entry: do not take first reaction at 4H KL; wait for another break in direction ("most recent break") [things-to-note-2 §5 M].

## 8. Outputs of this module
`structure(tf) -> {trend, last_swings, range, tf_direction, breaks[], ams_state, inducement, sweeps[]}`; `breakout(tf_lower, tap, dir) -> {level, confirmed_t, grade, choch_flag}`; `alignment(stack) -> {dir|None, score, a_plus}`.

## 9. UNDETERMINED parameters (default / calibration)
| Param | Default | Calibrate |
|---|---|---|
| K_PIVOT (closes each side) | 1 on all TFs | match Kevin's frames: replay frames in study (GBPUSD 4H AM-2, USDJPY H4, EURGBP W/D/4H, EURUSD 3D) and maximise pivot agreement |
| Min swing amplitude (zigzag) | 0 (rely on alternation SW2) | add ATR(14)*0.5 filter if noisy on 1H and below |
| BREAK_EPS | 0 | fixed at 0; test 1 pip only if repaint disputes |
| N_SWEEP_BARS (close-back window) | 1 | 1-3 |
| Breakout "next-day" window | d_brk>d_rej => A; <=2 days still A | per how-to-find "next two days" |
| Max lookback for "last swing before tap" | 60 bars of lower TF | all-in-1 says "two weeks far, not confirmed" |
| Same-bar CHOCH rule on 15m fallback | enabled | when no 30m pivot |
| IDM pick when several minor pivots | the one nearest the KL on trade side | compare to AM-2/D5 frames |
| 3D bar construction | TV 3-day (anchor = broker session) | verify vs frames day-6 |
| Which bar-close time anchors D/W | broker 17:00 NY | verify vs data |

## 10. Open questions
1. Does swing price = close or wick for drawn lines? Notes show wick-extreme lines on candles [all-in-1] vs body junction for A/V KLs [key-levels]; settled rule S1 says closes - confirm no setup flips.
2. External vs internal: which swings are "external" is garbled (advanced-ms; all-in-1 §17 uses EXB/internal, both called BMS). Is EXB direction-giver and internal break the entry trigger, or reverse?
3. Is the breakout swing the nearest A/V before the tap or can it be an older larger swing (E2 USDJPY chose nearest)? Large vs small-swing criterion undefined.
4. "Structural vs liquidity" is decided only after the fact; no numeric bars-to-resolve defined.
5. Is a sweep on the line chart a close-beyond-then-back, or wick-only (candles)? [all-in-1 §8: "not seen on line charts, use candles"].
6. Is the tapping candle removed ("remove the candle that tapped") then re-search pivots, or is only the CHOCH exception applied? [trade-review-1 §6 vs how-to-find §11]
7. 15m fallback condition when no 30m V-shape: exact rule unstated.
8. A/B/C: can a mid-expansion leg become C? ambiguous [advanced-ms §11].
9. Monthly bullish / weekly bearish tolerated simultaneously [price-intention]; which governs the bias score?
10. Fresh-level contradiction ([storyline §4]) affects which pivot is "last fresh" for the tap but belongs to key-level section.
