# 04 - ENTRY and RISK (Kevin King SLK method)

Scope: everything after bias/storyline/breakout is established (those are other sections): entry models, entry TF selection, timing, stop, target, RR, trade/day limits, sizing. Evidence base: the 24 study notes in `kk2/study/*.md`, spot-checked against transcripts and H1 prices. Settled corrections applied: breaks are judged on CLOSES (line-chart logic); next-day breakout is a GRADE not a filter; single-candle liquidity targets are optional.

Confidence tags: H = stated clearly and consistent; M = stated but ASR-noisy or inferred from frames; L = inferred / single source. `[note]` = study-note file (asm-*), `[tr]` = raw transcript checked.

Data note for the caller: `prices/` now holds 26 pairs (incl. CADCHF, EURUSD, GBPCAD, EURJPY, AUDJPY, AUDUSD, CADJPY). Several study notes say these are missing; they are present, so the replay checks in section 6 were possible.

---

## 1. Inputs this section assumes (produced elsewhere)

```
setup = {
  dir: LONG|SHORT,
  htf_zone: price zone of the HTF key level that was tapped+rejected (D, or W),
  tf_b: TF that produced the breakout (usually 4H; 1H/30m for lower-grade stories; D for weekly stories),
  breakout_level: last A/V-shape before the tap (close-confirmed),
  breakout_time, grade (A+/A/B incl. next-day grade),
  targets: ordered list of un-swept liquidity / next KL beyond the entry
}
```
Rule E0 (H): no breakout = no entry search ("no breakout, no storyline"; "no breakout means price is not ready to move") [asm-building-a-bias, asm-all-in-1 r18]. A bias is not a trade; no entry within the day = skip ("I don't wait and wait", "leave it alone") [asm-day-4 r10, asm-structuring r7].

---

## 2. Entry models (algorithmic definitions)

All models are TF-agnostic; "TF_e" is the entry timeframe. A break = candle CLOSE beyond the level (body close; "even a small full-body close" counts) [asm-building-a-bias r7, H].

### 2.1 Continuation model entry ("CM", ASR: "QM are / QMR / QMRO / QMR1", "continuation", "entry mode") - PRIMARY MODEL
Evidence this is his main entry: "I trade basically continuations", "continuations on 1H/2H/30m", "90% my entries 4H or 2H" (second-hand) [tr asm-building-a-bias 786, 2148; asm-day-4 r5; asm-things-to-note r11-13; asm-things-to-note-2 r4-5; asm-weekly-recap r8].

Geometry (M, assembled; no single video gives candle-level geometry):
1. A close-confirmed break on TF_e in trade direction (the "breakout"/BOS that follows the HTF reaction; either a sweep of a minor extreme/inducement followed by a break = "QMR", or a plain break without sweep) [asm-storyline r12, asm-building-a-bias r6, H].
2. The origin of that break is the entry zone: the rejection candle(s) that produced the swing from which the breaking leg started (the "OB"/"origin"; day-6: "a trade that triggered off an OB... when price creates another block or a continuation from the reaction of another block it hardly fails" [tr asm-day-6 1513]). "One, two, the third candle rejection, price broke below it, price went back to take it" [tr asm-price-intention 859-866] suggests: two candles into the zone, a third candle rejects, a close beyond the rejection candle = the break; price then RETURNS to the rejection candle's zone = entry.
3. Entry order = limit at the zone when price returns after the break (retest entry). Aggressive variant: limit before any confirmation; confirmation variant: after the first tap/reaction wait for another continuation on the same TF/one lower and enter that one [asm-day-4 r8,r9; asm-weekly-recap r9; asm-things-to-note r13; asm-things-to-note-2 r5 - all H].
4. Zone eligibility (all must hold):
   - not already used: if price tapped/traded the zone BEFORE the breakout that created the setup, skip it, take the next one [asm-day-4 r6, H].
   - not yet mitigated since creation (fresh); for TF >= 1H, if a newer qualifying zone forms before the older is tapped, use the NEWEST ("price always deals with the most recent"; not for 15/30m) [asm-things-to-note r12, H].
   - zone lies inside/at the HTF key-level zone (entry "inside this zone") [asm-weekly-recap-2 r8, M].
   - clean: no accumulation/messy structure; otherwise skip ("not valid? it's not clean as I want... leave it alone") [asm-day-4 r11, H].
5. Triggered only if price returns before the target/first-target is tagged; if price runs to target without retest "conditions for that trade are done" [asm-building-a-bias r16, H]; a CM that triggers during market close and doesn't come back is not usable [asm-day-4, M].

Pseudocode:
```
on closed bar of TF_e after setup.breakout_time:
  if break_in_direction_closed(TF_e) and not zone_used_before_breakout:
      zone = origin_candle_range(break_leg)      # body vs wick undetermined, see 7
      pending = limit(zone.near_edge)            # default near edge
  on price touching pending:
      fill; stop = zone.far_edge +/- buffer      # see 4
      if stop_distance > cap(pair_class): refine (2.6) else skip
```
QM/QMR/QMRO interpretation and evidence: section 3.

### 2.2 Third-candle rejection (continuation micro-pattern) (M-L)
Only source: "one, two, the third candle rejection; price broke below it" and "that three candle thing that we actually look [for]" [tr asm-price-intention 860; tr asm-things-to-note 1763]. Treated as the candle-level description of 2.1 step 2: candle1/candle2 move into the level, candle3 prints the rejection (wick into zone, close back), later close beyond candle3's extreme confirms. No pip/ratio rules given. UNDETERMINED: whether candle3 must be the zone candle or any candle.

### 2.3 Breakout entry (lower TF, "1H breakout" / "30m breakout") (M)
Used when the bias TF is 4H/1H and the entry TF is 1H/30m/15m: wait for the breakout of the last V/A-shape created before the tap (remove the candle that tapped the key level first; if none on TF_e drop one TF) and enter on the breakout candle close / on the retest [asm-trade-review-session-part-1 r6,r7 H/M; asm-trade-review r10,r11; asm-trade-review-session-part-2 r6]. Condition: enter "only if price closes above the level"; inducement preferred ("waiting for the 1H guy to give me inducement"), but with no inducement created before the breakout he still calls it valid. Aggressive limit entry is allowed only at the LAST key level ("the only time I use aggressive entry where there are series of entries... the last point") [asm-price-intention r8, M-H].

### 2.4 Fully bullish/bearish engulfing (M)
Definition (H on words, M on frames): bearish candle then bullish candle whose BODY fully covers the previous candle's body ("no space left") AND whose range takes out the prior candle's wick/low (sweep) i.e. "sweep and break on the lower TF". Engulf without taking the wick = NOT "fully" = weaker [asm-trade-review/asm-top-down r6-9]. Mirror for bearish.
Use: (a) at a 4H level inside a daily KL it is a bias confirmation ("sellers were in control, buyers stepping in"); (b) on 1H/30m inside the HTF zone after inducement it is the entry confirmation, stop below/above the engulf extreme or inducement [asm-things-to-note-2 r6, asm-day-5 r8]. He calls engulfing/AMS "just confidence ... same thought process, different entry mode" [asm-day-5 r7].
```
fully_bull_engulf(c1,c2): c1 bearish, c2 bullish, c2.open<=c1.close, c2.close>=c1.open, c2.low<c1.low (sweep of the wick)
entry = market/limit at c2 close or on next-structure break; stop = c2.low - buffer
```

### 2.5 Retest limit (generic) (M-H)
Any model reduces to: after the break, price retraces (premium/discount) into the origin zone; he refuses to chase the first move ("do not chase the first breakout move... continuation entries with a smaller stop") [asm-building-a-bias r15]. Confirmation retest: wait for a tap and a second break from the zone ("wait for price to come and flip bearish again") [asm-things-to-note-2 r5].

### 2.6 Entry refinement (stack alignment) (H)
Given a TF_b/4H zone, drop to 2H -> 1H -> 30m (15m rarely) and prefer the zone that exists on multiple TFs at the same price ("I like my entries to overlap different time frames"; "the key level on H4 that aligns with multiple time frames is the one you pick") [asm-day-3 r11, asm-day-4 r8, asm-day-5 r6]. Purpose: smaller stop, higher RR (4H entry through "big structure" gives poor ratio) [asm-day-5 r5]. Worked refinement: CADCHF 4H 7.9-pip stop RR 3.91 -> 1H 5.3 pips RR 6.55 on the same level.
Then check next-higher-TF alignment: entry on 4H must sit on a daily KL; entry on 1H on a 4H KL [asm-how-to-find-good-setup r8, H]. Inducement/FVG/overlap raise grade but are not hard gates (his model "does not require inducement"; with it "plus of plus") [asm-weekly-recap-2 r12, H].

---

## 3. QM / QMR / QMRO / QMR1 - interpretation with evidence

ASR spellings across videos: "QM are", "QMR", "QMRO", "QMRK", "QMR1", "qm level", "quasi model". Candidate readings and evidence:

| claim | evidence | conf |
|---|---|---|
| QMR = Quasimodo-type pattern = sweep of liquidity + break of structure (vs. plain break-up/"breakout" without sweep) | tr storyline 1401-1425 "sweep of liquidity and then break out structure to the downside, which is called the Quasi-model pattern QMR"; tr building-a-bias 1410-1503 "a sweep and break-up structure, people know it as QMR... or a break-up" | H |
| "QM level" = a reversal level; rejection from it on daily is the "daily reject" | tr how-to-find 422-446 "we got a rejection from this level, this QM level, and as you know QM levels are reversal levels" | M |
| QMR/QMRO is also his ENTRY level: price taps the HTF zone, then the 4H "QMRO setup" appears, entry at retest of the 4H origin; first target = low, then weekly KL | tr weekly-recap 1156-1210 "when price taps into this key level price gave me my QMRO setup... my first target would be this low before I target the weekly key level"; frames 1148-1316 | M |
| QMR(O) == the continuation model (same family) | day-4: "QM are" used interchangeably with "continuation"/"our continuation model", "there is more than one QM are... 4H QM inside it a 2H QM inside, 1H QM"; wr-2 "4H entry mode... even the QMR mode" | M |
| QMRO is a PENDING level that can be "completed/not completed" or "triggered"; if price never completes it you wait for the next, most recent breakout | tr day-6 1232-1260 "wait for this QMRO... price did not complete this QMRO, so we miss; look for the most recent breakout, it gives our entry model" | M |
| "O" = origin / order-block of the sweep+break | day-6 "trade that triggered off an OB"; weekly-recap frames "retest of the 4H origin"; no explicit statement | L |
| "1" in QMR1 = first/primary such level (or "with history") | only day-3 "clean QMR1 entry with inducements" / "QMR1 with history" | L |

Working definition for implementation: QMR(O) = the entry zone (origin/OB candle range) of a close-confirmed sweep-and-break (or break) leg on TF_e, located inside/at the HTF key-level reaction; entered by limit on return. One component set serves reversal-from-KL (counter-move) and continuation-after-breakout cases; his term "continuation" refers to being in the direction of the newly confirmed bias.

---

## 4. Stop placement

Rule S1 (H): stop at the invalidation point = beyond the structure that caused the rejection/break: "the candle that caused the rejection (the one that formed/created the break) is the stop"; above the inducement high / engulf extreme / 2H structure high; "even if there is news" [asm-things-to-note r14, asm-weekly-recap r12, asm-day-5 Definitions, asm-things-to-note-2 r6].
Rule S2 (H): minimum buffer: 2-3 pips "will always be swept"; use 4-5 pips beyond the swing on 15m/1H entries (AUDUSD 15m 5.1 pips; CADCHF 1H "3 pips too small, keep 5") [asm-trade-review-session-part-2 r4, asm-day-3 r10].
Rule S3 (H): stop cap; wider than the cap means "I don't have a better entry" -> refine to a lower TF or skip: "15 to 20 pips max", "I did not use more than 15", "if I have a better entry my stops are not more than 20" [asm-weekly-recap r11]. Day-4: "our regular 15 pips". Day-5: "regular 10 to 15 pips... not a USD pair so 15; 10 no problem". Cross-ref (old raw via notes, L): "10-15 pips on regular USD pairs, 15-20 on JPY pairs, most entries 5-10; avoids setups > 15 pips" [asm-consistency-rule cross-ref].
Rule S4 (M): with an exact level he stops tight ("3 pips... I won't move it to 5" when exact) [asm-weekly-recap 1628]; so stop = zone far edge + small buffer, not a fixed number.
Rule S5 (H): if he realises he is on the wrong side (HTF structure/draw-on-liquidity opposes) he closes manually before the stop [asm-things-to-note r5].
Rule S6: no trailing/BE rule found anywhere (UNDETERMINED); "first target then optional run" only.

Observed stop distances (from tool boxes, table in 6):
| class | n | values (pips) | median | max seen |
|---|---|---|---|---|
| non-JPY FX | 14 | 5.1, 5.3, 6.6, 7.3, 7.9, 11, 11.3, 14.6, 15.0, 15.2, 16.9, 18.6, 22.1 (E3 GBPUSD H4), 33 (AM-2 GBPUSD H4, low-conf) | ~13 | 18.6 core / 22.1 outlier |
| JPY crosses | 9 | 8.3, 11, 12, 14.2, 16.4, 23.5, 28.7 (intermediate box), 29.8, 30.0, 49.4 (EURJPY 1H, 0.494) | ~16 | 30 core / 49.4 outlier |
| XAUUSD | 3 | 9.27, 6.62, 31.24 (points) | - | 31 |
| GER40 | 1 | 34.2 points | - | - |

Defaults (see 7): hard cap non-JPY FX 20 pips; JPY 30 pips; XAUUSD 10 pts for 1H/30m entries, up to 32 for 4H; GER40 35 pts. Rejections above cap -> refine or skip.

---

## 5. Targets, RR, risk, limits

### 5.1 Target selection (H unless noted)
- T1 = nearest visible un-swept liquidity in trade direction: the last low/high of the leg before the reaction, or the next HTF key level, whichever the story names. Best setups have "a very visible target" (an un-swept low for a sell at/after the breakout) [asm-how-to-find-good-setup r7]. Liquidity already tapped by a key level no longer counts as a target ("price already tapped, so we cannot consider this as liquidity") [asm-trade-review r9, M].
- T2 = next low/key level; advanced only if price CLOSES beyond T1 on the relevant TF ("if we don't close 4H below this tip we will not be looking for a continuation to shoot it to the next level"); "I'm not a swinger" -> takes T1 [asm-day-5 r4, M].
- Overlap exception: if the weekly/daily KL equals a lower-TF KL (not "aligned"), take profit at the 4H breakout level/nearby KL, do NOT hold for the HTF swing [asm-all-in-1 r13, asm-how-to-find-good-setup r12, M].
- Weekly-story trades: T1 = prior low, final = any weekly KL [asm-weekly-recap r7]; USDCAD example: weekly KL 1.39172 [asm-day-4].
- Do not set a target on a "reacting candle" extreme if the swing low before it is the true liquidity (CADCHF frames put TP at 0.57198 low, not the reacting candle) [asm-day-3, M].
- Single-candle liquidity targets: OPTIONAL (settled).
- Same-direction trades "will at least reach this place (first low)" (L).
- No partial-exit/scale-out rule exists (UNDETERMINED); trades are drawn as single-target boxes.

### 5.2 RR statistics from shown trades (table 6; 26 distinct trades with RR read from his position tool or spoken)
RR: min 3.81, p25 4.9, median 6.7, mean 7.1, p75 8.5, max 11.9. Spoken expectation: "at least 1:5, 1:6, 1:7 from daily/4H setups"; "1:5 minimum, 1:10 possible" (cross-ref); "your trades are usually 1:4" in the consistency talk [asm-how-to-find-good-setup r13, asm-consistency-rule r14].
Selection bias warning: every drawn trade is a winner/clean example; RR is MAXIMUM-reward of the drawn box, not realised expectancy. 4H-direct entries sit at 3.8-4.9; refined 1H/30m/15m entries at 5-12. Do not infer a win rate; the only frequency statement: "you only need one trade to hit TP in a week" [asm-structuring r12]; "10-20 examples" homework.
Minimum RR gate (L): never stated explicitly beyond the ~1:4 floor implied by the shown trades; default 4.0.

### 5.3 Risk and sizing (H)
- Per-trade risk fixed, example 0.5% ($250 on $50k); RR 1:4 -> 2%; two winners a week -> ~4% ("phase-1 target 8% on $50k = $4,000") [asm-structuring r14]. Tool boxes elsewhere show "amount 750" per trade (account not stated; 0.5% of $150k or 0.75% of $100k) [asm-day-3, asm-weekly-recap].
- Daily loss cap = one trade's risk ($250): "no business losing more than $250 in a day; once you lose that, go away from the chart" [asm-structuring r15].
- One trade per setup/day: "he takes one trade a day" (day-3 r13); "one setup per day Mon-Thu, all hit TP"; after a winner "I will relax" (no further trades) [asm-structuring r13]. Re-entry on a second CM in the same setup is shown (USDCAD two 4H entries; CHFJPY two entries; EURGBP re-entry), so "one trade per setup" is better read as one position per zone, a second only after a new continuation; UNDETERMINED whether the cap of one trade/day is hard.
- Risk is independent of consistency rule: "you can risk 1%, 2% - it is your target that matters". Hard rule from consistency talk: daily profit cap = consistency% (20/30/40) x payout/target; if a trade would pay more than the cap close it at the cap and stop for the day; size = cap / RR (e.g. $4,000 target, 20% -> $800/day, risk $200 at 1:4 or $400 at 1:2; 20K acct $1,000 target -> $200/day, risk $50 at 1:4) [asm-consistency-rule r6-9,14, H]. Not compulsory to reach the cap.
- Lot scaling only from track record (L-M).
- No correlation filter ("if buy USDCHF and sell USDCAD I'll take both") [asm-weekly-recap-2 r16]; rollover: spread widens ~"11 o'clock" broker time, have trade in profit before close or (large equity) remove SL; no session/time-of-day filter anywhere [asm-weekly-recap-2 r17, M].

### 5.4 Timing / "wait for HTF close"
- Daily reject must finish before it counts: "when we get daily reject daily we need that day to end before we confirm" [asm-how-to-find-good-setup r3, H]; also "wait for the daily to close before switching to H4" [asm-building-a-bias r12, H]. Counter-evidence: 14 Feb 2025 live class "I don't even need the daily to close" (rejection read live) [asm-live-session r4, L-M, ASR]. Default: daily must have closed.
- 4H breakout is judged on the 4H close; a 4H break can print before the daily close and then be invalidated by the daily close [asm-building-a-bias r12]. A break already present before the bar closes is "the breakout" only after close (L).
- Next-day = GRADE (settled): best = breakout on the day after the daily rejection (or within the next two days); same-day 4H breakout allowed but lower grade (often stopped at EOD) [asm-how-to-find-good-setup r5-6, H]. No filter.
- Valid 4H breakout excludes the case where the same candle formed the V-shape and tapped the HTF level; that break is only a CHoCH; move to the next break [asm-how-to-find-good-setup r10-11, H].
- Entry TF choice: "the timeframe that gave us the breakout is the first timeframe we look at for entry" [asm-day-4 r3, H]; he does NOT enter at the breakout itself ("breakout only means direction confirmed") but at the zone that the breakout leaves behind [asm-day-5 r3, asm-all-in-1 r16-17].
- Cadence: daily-start analysis; check pairs around London open ("after nine", "around ten") (L); no session filter.

### 5.5 Which entry TF given the breakout TF
| tf_b (breakout) | entry TF candidates (his shown practice) | refine / notes |
|---|---|---|
| D (weekly story) | 4H first; then 2H/1H | USDCAD price-intention: W reject, D break -> 4H/1H/30m breakout entries |
| 4H (daily story) - most common | 4H CM first; refine 2H -> 1H -> 30m; 15m rare | 4H stop > cap -> go lower; CADCHF 4H->2H->1H; GBPCAD 2H/1H/30m/15m; EURAUD/CHFJPY/AUDCHF/EURUSD stayed on 4H |
| 4H bias, entries 1H | 1H, 30m, 15m ("below 30 minutes is final" = 15m is the floor; 15m needs an inducement) | CADJPY, AUDUSD, GBPUSD, EURJPY examples |
| 1H | 1H/30m/15m | "if 1H gives something you then do it" (day with 4H bias fresh, daily not) |
| 15m / 5m / 3m | scalp class; not core (3m only mentioned) | "much lower TFs: use first untouched zone, not newest" |
Rule: entry TF must be <= tf_b; zone must exist on the next higher TF as KL (alignment, 2.6).

### 5.6 Grades (H on factors, thresholds UNDETERMINED)
A+ = W/D/(3D)/4H alignment (most recent break same direction) + daily reject + 4H break (next day best) + entry zone overlaps D KL + inducement + visible target + overlap of KL across TFs; Examples: EURUSD ("complete A+", 8.4R), XAU 3 Nov. "Higher the TF the stronger" [asm-building-a-bias r13]. Lower grades (same-day breakout, no inducement, counter-trend such as GBPCAD sell) are still taken with same stop/target logic (day-5).

---

## 6. All shown trades (calibration table)

Entry/stop/target as read from his TradingView position-tool labels (frames) unless noted. Pips for 5-digit FX = price units x 10,000 (x100 JPY); XAU/GER40 in points. "Replay" = my H1 check (UTC) against the supplied data; "n/a" = not checked. Times are chart-time (UTC+1) unless "UTC".

| # | pair | dir | setup / TF_e (TF_b) | date | entry | stop | stop pips | target | RR | outcome |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | CADCHF | S | 4H QMR1 (4H) | Tue 24 Mar 2026 ~14:00 | 0.57507 | 0.57586 | 7.9 | 0.57198 | 3.91 | TP; replay: filled 13:00 UTC, TP 21:00 UTC same day |
| 2 | CADCHF | S | 1H QMR1 refined | same | 0.57541 | 0.57594 | 5.3 | 0.57194 | 6.55 | TP; replay confirms (22:00 UTC) |
| 3 | USDCAD | L | 2H CM (4H) | 24 Mar 2026 06:00 | 1.37395 | 1.37243 | 15.2 | ~1.3856 | 7.68 | TP; replay: filled 07:00 UTC, TP 26 Mar 15:00 UTC, MAE 13.8 pips |
| 4 | USDCAD | L | 4H CM at 1.3725 open-close level (4H) / 1H view | 24 Mar | 1.37263 | 1.37150 | 11.3 | 1.38580 | 11.65 | box = hypothetical full run; he said ~1:7 at the time; price 1.3859 by 26 Mar, weekly TP 1.39172 hit 2 Apr |
| 5 | USDCAD | L | 2nd 4H CM after continuation | 25-26 Mar | n/r | n/r | - | - | - | "two entries in 4H" (prices not shown) |
| 6 | USDCHF | L | 4H CM box | 27 Mar | 0.79187 | 0.79124 | 6.3 | - | - | NOT TRIGGERED ("price did not come back to trigger it"); no trade |
| 7 | USDJPY (student) | L | 2H CM after accumulation | 24-30 Mar | 159.406 | 159.291 | 11.5 | - | - | Kevin: "not clean", skipped himself |
| 8 | GBPCAD | S | 2H inducement + bearish engulf (4H) | Thu 26 Mar 2026 14:00 | 1.8497 | 1.8512 | 15.0 | 1.84162 | 4.37 (said 1:5) | TP; replay: filled 14:00 UTC, TP 27 Mar 11:00 UTC, MAE 4.1 pips |
| 9 | GBPCAD | S | 15m CM/QMR after engulf, same idea | Thu 26 Mar 21:00 | 1.84872 | 1.85018 | 14.6 | 1.84162 | 4.86 (said 1:4) | TP; replay: filled 20:00 UTC, TP 27 Mar 11:00 UTC |
| 10 | EURUSD | S | 4H KL + inducement + continuation (4H) "A+" | 26-30 Mar | 1.15579 | 1.15645 | 6.6 | 1.15027 | 8.36 (said 1:6-1:7) | TP; replay: filled 26 Mar 20:00 UTC, TP 27 Mar 12:00 UTC, MAE 1 pip |
| 11 | EURAUD | S | 4H QMRO at daily zone 1.68 (4H) | Wed 18 Feb 2026 03:00 | 1.67481 | 1.67650 | 16.9 | 1.66217 | 7.48 | TP area; replay: entry bar 03:00 UTC, TP 22 Feb 22:00 UTC |
| 12 | GBPAUD | S | 2H model at 4H level 1.9146 | Fri 20 Feb 09:00 | 1.91249 | 1.91435 | 18.6 | 1.90274 | 5.24 | TP; replay: TP 20 Feb 21:00 UTC (same day) |
| 13 | GER40 | L | 1H continuation (4H demand) | Fri 20 Feb afternoon | 25026.6 | 24992.4 | 34.2 pts | 25316.6 | ~8.5 | winning (price 25241 at record) |
| 14 | CHFJPY | L | 4H QMR at 3D/1D overlap (+ inducement) | Sun 22 Feb 23:00 | 199.434 | 199.134 | 30.0 | 202.796 | 11.21 | TP (replay: filled 23 Feb 13:00 UTC, TP 25 Feb 22:00 UTC) |
| 15 | CHFJPY | L | 2nd 4H continuation | 24-27 Feb | 201.472 | 201.174 | 29.8 | 203.289 | ~6.1 | win (said "1:6") |
| 16 | AUDCHF | L | 4H, daily zone seen 13 Feb | triggered ~24-26 Feb | 0.54641 | 0.54568 | 7.3 | 0.55179 | ~7.4 | TP stated 27 Feb; replay: after ~24 Feb entry zone, high 0.55177 on 26 Feb (0.2 pip short), no stop hit before; weekend gap 27 Feb low 0.5379 afterwards |
| 17 | XAUUSD | S | 4H continuation (D KL 4006 rejection) | Tue 4 Nov 2025 | 4004.55 | 4035.79 | 31.24 pts | 3885.55 | 3.81 | not reached at record |
| 18 | XAUUSD | S | 30m continuation + fully bearish engulfing in 4H KL | 4 Nov 2025 | 3991.3 | 3998 | 6.6 pts | 3912.74 | 11.87 | not reached at record |
| 19 | EURJPY | S | 1H continuation (M/W bearish) | 4 Nov 2025 | 177.519 | 178.013 | 49.4 | 177.025 (1R drawn; "TP1/TP2" garbled) | 1.0 drawn | price to 176.13; replay of exact bar not matched (H1 on 4 Nov 12:00+ UTC already ~176.3) |
| 20 | EURGBP | L | 4H/1H loss post-mortem | 3-4 Nov 2025 | n/r | n/r | - | - | - | LOSS, closed manually before stop (wrong HTF side) |
| 21 | XAUUSD | S | 1H inducement + key-level sweep (4H open-close KL 3364.58) | Thu 8 May 2025 14:00 | 3364.6 | 3373.9 | 9.27 pts | 3320.19 | 4.79 | TP ("Closed P&L 44.44"), later 3275 |
| 22 | AUDJPY | L | 1H breakout after 4H fully bullish engulf @ 92.400 | Wed 7 May 19:00 2025 | 92.342 | 92.107 | 23.5 | 93.358 | 4.32 | up |
| 23 | AUDJPY | L | 30m (a) | Wed 7 May eve | 92.271 | 92.107 | 16.4 | 93.358 | ~6.6 | not stated |
| 24 | AUDJPY | L | 30m (c) | Thu 8 May 12:00 | 92.750 | 92.608 | 14.2 | 93.342 | 4.17 | TP ("Closed P&L 0.592"); replay-compatible |
| 25 | AUDJPY | L | 30m refined (top-down video) | Thu 8 May 12:30 | ~92.52 | ~92.44 | 8.3 | ~93.38 | 10.31 | up to ~93.3 (replay: entry price not matched on H1 data; ASR/frame reading) |
| 26 | CADJPY | S | 15m key level (4H fresh KL ~105.41) | Fri 28 Mar 2025 ~15:15 UTC | ~105.22 | ~105.33 | ~11 | ~104.53 | ~6.3 | TP; replay: TP 28 Mar 20:00 UTC (low 104.524), MAE 5.6 pips |
| 27 | GBPUSD | L | 1H key level (sweep then break) | Thu 27 Mar 2025 ~06:00 UTC | ~1.2909 | ~1.2898 | ~11 | ~1.2984 | 6.8 (said 7.6) | up (box) |
| 28 | AUDUSD | S | 15m key level + inducement, 4H bias | Wed 26 Mar 2025 15:45 | 0.63167 | 0.63218 | 5.1 | 0.62783 | 7.53 | price fell ~35 pips; replay: filled 15:00 UTC, no stop hit, MAE 1.7 pips |
| 29 | EURJPY | L | 1H breakout (needs close above) | Thu 27 Mar 2025 | ~161.92 | ~161.80 | ~12 | ~163.0 | ~9 | up (pixel estimate) |
| 30 | GBPUSD | S | 4H key level 1.2372 (key-levels class) | ~8 Jan 2025 | 1.23723 | 1.23944 | 22.1 | 1.21556 | 9.8 (note says ~8) | price 1.2156 by ~13 Jan |
| 31 | GBPUSD | L | 4H sweep+BOS+inducement (adv. MS) | 11-14 Feb 2025 | ~1.2344 | ~1.2311 | ~33 | ~1.2556 | ~6.4 | up (low-conf) |
| 32 | NZDUSD/USDCAD | S | 4H/1H/30m breakouts (price-intention) | 30 Apr 2026 | ~1.3675, ~1.3645 | n/r | - | lower weekly/monthly ~1.3600 | "over R10" (ASR) | price ~1.3591 |

Calibration summary (rows 1-3, 8-16, 21-31 with numbers): median stop non-JPY ~13 pips, JPY ~16, RR median 6.7; entry on 4H directly: RR 3.8-8.4; entry refined to 1H/30m/15m: 4.2-10.3.
Replay conclusion: all ~12 checkable entries (rows 1-3, 8-12, 14, 16, 26, 28) filled in the supplied H1 data and none hit its stop before TP or near-TP (AUDCHF within 0.2 pip; AUDUSD 15m fell ~35 pips without tagging the 38.4-pip target within the window), consistent with a curated sample; typical MAE was < 50% of the stop (CADCHF 6, GBPCAD 4/9, EURUSD 1, AUDUSD 1.7 pips). So his stops sit just outside noise, i.e. ~entry-zone far edge + buffer.

---

## 7. UNDETERMINED parameters with defaults

| param | evidence | default |
|---|---|---|
| zone geometry of the CM/QMRO origin (body vs wick; one candle vs cluster) | never stated; frames show boxes, e.g. USDCAD 4H zone = open/close of three candles at 1.3724-1.3726 | zone = body range (open..close) of the origin/rejection candle cluster; near edge for limit; far edge incl. wick for stop |
| limit price inside the zone | frames: entry at top/near edge | near edge (price-side edge) |
| stop buffer | 3 "too small", 5 pips; 2 too small | max(5 pips, 0.5 x zone height) beyond far edge for FX; JPY 5-8; XAU 1.0-1.5 pts on 30m |
| stop cap non-JPY FX / JPY / XAU / GER40 | 15-20 cap; 15 regular | 20 / 30 / 32 pts / 35 pts; if exceeded refine TF else skip |
| min RR to take | median 6.7, floor 3.8 shown | 4.0 (reject below) |
| T1 definition | last low/high before reaction or next KL | nearest un-swept swing (close-confirmed) beyond entry; if HTF overlap, TP at the overlapping KL |
| T2 advance rule | close beyond T1 on 4H | enable; default single target T1 |
| exits (BE, trail, partials) | none | none; hold to T1 or stop |
| one trade per day | stated once, practice shows 2 entries on one setup | max 1 new setup/day, max 2 entries per setup; no new entry after a daily win |
| daily loss cap | = one trade's risk | 1R/day; stop after loss |
| risk per trade | 0.5% example; "can risk 1-2%" | 0.5% (config); prop: risk = daily_cap / RR |
| consistency cap | 20/30/40% x target | config; default 20%; close at cap |
| entry TF floor | 15m final; 15m needs inducement | 30m default floor; 15m only with inducement |
| most-recent-zone rule | >=1H newest; <=30m first | as stated |
| engulfing sweep tolerance | wick must be taken | c2.low < c1.low strictly |
| daily-close wait | yes (H) vs live read (L) | require closed D bar |
| session/time filter | none | none; avoid holding over rollover/weekend unless in profit |
| inducement requirement | not required; grade only | grade bonus |
| third-candle pattern geometry | 3 phrases | not coded as hard gate; modelled as 2.1 |

---

## 8. Open questions (for implementer / user)

1. Exact zone of "QMRO": body, wick, or whole candle range; is "O" origin/OB? (section 3, L).
2. Does a CM need the preceding sweep (QMR) or does a plain break suffice for a valid entry (both described; plain-break variant = "breakout")?
3. Which of several simultaneous entries (4H CM vs 2H/1H/30m/15m versions of the same level) is taken: he shows 3 for the same GBPCAD idea; rule only "the one aligned on multiple TFs" and RR/stop gating.
4. Hard cap of one trade a day vs two entries per setup (USDCAD, CHFJPY, EURGBP).
5. Is a 4H-direct entry with stop above ~15-20 pips ever taken (CHFJPY 30, EURJPY 49, GBPUSD 22-33)? Appears pair-scaled rather than fixed.
6. Whether the daily must be closed before entry (strict) given live-read remark.
7. Realised results: no trade log; win rate/expectancy unknowable. All RR here are drawn boxes of curated winners.
8. Counter-trend trades (GBPCAD sell vs bullish daily trend, USDCAD sell vs monthly bull): same stop/RR but treated as "less clean"; no size reduction rule found.
9. 3-day TF and line-chart structure reading affect bias only; no entry impact found.
10. Several study notes' dates conflict with replay: CADCHF TP at Tue 24 Mar 21:00 UTC (not Wed 25 Mar); EURJPY 4 Nov box not reproducible on H1; AUDJPY 8.3-pip box prices not reproducible (frame-reading error likely).
