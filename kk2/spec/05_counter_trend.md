# 05 - COUNTER-TREND LADDER, 2H ENTRIES, ENGULF-BIAS PATH, RETEST-OF-BOS LIFECYCLE

Scope: what Kevin trades when W + D + 4H most-recent-break (MRB) are NOT aligned with the trade ("key-level-reaction trades"), plus two separate default-off modules
(engulf bias; retest of BOS) and the 2H entry TF. Written from the course evidence BEFORE any engine code for these rules (kk2/engine). Core machinery (key levels,
tap/reject/close, 4H breakout reference, CM entry, stops) is unchanged and lives in 01-04; this file only says what differs.

Evidence keys: transcripts `knowledge-base/videos/asm-*/transcript.txt` (`[s]` = seconds), study notes `kk2/study/*.md`, frames `kk_frames/<slug>/f_<sec>.jpg`.
Frames viewed for this section: asm-day-5 f_00660 (GBPCAD 4H: consolidation under the 1.8500 daily open-close level, breakdown through 1.8468) and f_00704 (GBPCAD D: line at the
12 Feb body, candle chart); asm-weekly-recap f_01056 (GBPAUD 4H after the daily BOS, level 1.91456); asm-trade-review f_01360 (AUDJPY 4H, bullish engulf on the red 92.400 line,
Tue 06 May 25 18:00). Confidence: H = said clearly or repeated and visible in a frame; M = said once / ASR-noisy; L = inferred.
Transcript quotes below are the ASR text (noisy); where the ASR is garbled the reading is in the study note and marked M.

--------------------------------------------------------------------------------------------------------------
## A. COUNTER-TREND (key-level-reaction) LADDER

### A0. What it is
A trade is "counter" when the storyline ladder (a higher-TF key level tapped and rejected, then a lower-TF breakout) is complete in the trade direction, but the W / D / 4H MRB stack
is still pointing the other way (or not all agree). Kevin himself calls the day-5 GBPCAD sell "more like a counter trade ... but if you have a reason to take it then there is no problem"
[asm-day-5 397-407] (H) and "the reason I call it a counter trend was that at this point now we are still very much bullish" [494-502] (H).
It is NOT a separate method: it is the same D-reject -> 4H-breakout -> entry-model sequence of 03/04 with the alignment gate (03 5.3) removed and replaced by the filters below.

### A1. The ladder (what taps / rejects, what breaks)
| step | rule | evidence | conf |
|---|---|---|---|
| CT1 | Origin TF `B` in {D, W}: a FRESH key level (open-close or A/V) is tapped by the B candle and the B candle CLOSES back on the near side ("tap, reject, close"). "daily reject daily" | day-5 [588-612] "this is a fresh open close key level that this very one rejected from ... when we get daily reject daily like this ... we look after four hours break out"; how-to-find [867-890] "we just need only one condition on the daily: tap, reject and close"; [221-245] the day must end before it counts | H |
| CT2 | The D (and 4H) MRB may still oppose the trade at this point. A daily rejection of resistance occurs by construction while D MRB is still up. Kevin: "It is not like the trend is actually a bullish trend. When it becomes bullish is when we flip this very zone" [day-5 466-476]; "our latest rejection was from a bullish daily key level ... price is delivered from daily to daily, from weekly to weekly" [480-494] | day-5 (H); frame day-5 f_00704 (daily candles 25-26 Mar wick above 1.8500 line, closes below) | H |
| CT3 | The story needs a LOWER-TF breakout: 4H breakout of the last V (A) shape before the tap (existing 03 machine, R reference, same-candle CHoCH rule). "Did we get the four hours breakout? Yes ... it was this very level that gave us the four hours breakout" [619-638]; "breakout only means the direction has been created/confirmed" [644-662]. For a W origin the breakout is a DAILY breakout, then 4H/1H entries (USDCAD: weekly reject -> daily break down -> "4H breakout -> entry") | day-5 [619-662] (H); price-intention [10:00-10:30, 12:40-15:30] (H) | H |
| CT4 | No daily reject -> do not look at 4H; no 4H breakout -> "not interested" | day-5 [604-640]; live-session [1293-1400, 2281-2303] "daily rule not met -> do not drop to 4H" | H |
| CT5 | Which breakout ends the story. The B-level story is "built" (CONFIRMED) at the lower-TF (4H for D, D for W) breakout. It is killed by (a) a B CLOSE beyond K on the far side ("when we flip this very zone / close bullish above here then it becomes a completely bullish level ... take out all these trend lines" [day-5 529-547]; [466-476]); (b) the first target being reached (he is "not a swinger" [719-727]). It does NOT need the D/4H MRB to turn. | day-5 (H on (a), M on ASR) | H/M |
| CT6 | Alignment replaced by: HTF KL reaction instead of W+D+4H MRB. Day-5 student-level: build the bias from the highest TF where a FRESH level is reacting, then go down ("you build your bias from the highest TF where a fresh level is reacting (4H here), then 1H -> 30m -> 15m" [trade-review-session-part-1 938-1020]); price-intention: monthly bullish "not invalidated", sells a weekly reject + daily break "I don't do weekly markup, I pay attention to key levels and what price will do around those key levels" [price-intention 21:30-22:20]; things-to-note: monthly KL reaction overrides lower-TF signals, "I have a reason to sell into that particular region" [1598-1604] | H on the idea; the exact ladder length per TF is M |
| CT7 | "Alignment" the engine can still report: `counter_trend = True` whenever the trade fails the 03 5.3 gate (W, D and 4H MRB all equal to the trade direction). A monthly-opposed trade also keeps `counter_monthly` (03 5.4). | 03 5.4, [price-intention 10:50-11:08] | M |

### A2. Targets
- First target = the nearest un-swept low (high for buys) / daily key level beyond the entry. GBPCAD: "my first possible target will be this very low, and then this low next" [day-5 678-692]; 1.84162 in frames f_00748/1140. (H)
- The target advances only on a CLOSE: "if price gives me a close below this guy ... I will not be targeting this one ... and if a close below that place, I will not be targeting this level, because they are daily levels" [day-5 692-714]; "if we do not close 4 hours below this tip we will not be looking for a continuation to shoot it down to this level" [1166-1174]. A wick through the low does not advance the target. (M: ASR "not be targeting" = "next be targeting")
- He takes the first target: "I'm not a swinger" [719-727] (H). Counter-monthly: never target the monthly key level (03 5.4, [AL 1076-1167], M).
- PI-P1: TP at the lower weekly/monthly level (~1.3600-1.3570) [price-intention 14:10-17:00] (M).

### A3. Stop and risk
- ~15 pips on a non-USD pair ("regular 10 to 15 pips ... not a USD pair so I go stop for 15 pips; if I did 10 pips no problem" [day-5 1126-1140], H); shown position tools 15.0 and 14.6 pips (frames day-5 f_01140 / f_01268). Weekly-recap "15 to 20 pips plus" [weekly-recap 1328-1338] (H, with-trend). 5 pips on 15m (below engine scope).
- The 4H zone usually gives a stop beyond ~15 pips ("the stop loss goes through the big structure" [day-5 761-779]) so he REFINES to 2H -> 1H (-> 30m) until the stop fits and the ratio is ~4-5 [761-789, 1176-1180]. => the CT ladder needs 2H (and 1H) entries; a 4H-only engine rejects most CT entries on the stop cap. (H)
- RR shown: 4.37 (2H), 4.86 (15m) [day-5 1140, 1268 frames]; "1 ratio 5" spoken [1176-1180].

### A4. Quality filters / what makes it LOWER grade
| rule | evidence | conf | use |
|---|---|---|---|
| FRESH level only ("this is a fresh open close key level", "the latest fresh level which is reacting") | day-5 [588-594]; part-1 [801-844], [1922-1940] | H | filter (default on) |
| 4H breakout the NEXT day is the best; same-day breakout is lower probability ("at the end of the day most times invalidate it ... because the daily is still rejecting") | how-to-find [260-364, 890-911, 1095-1115] | H | grade (already `same_period` LOW in 03); optional filter `ct_require_next_period` (default off, it is "not that you cannot trade it") |
| A visible un-swept target | how-to-find [926-971] | H | needed for the RR test already |
| Entry zone sits on a KL of the next-higher TF ("this entry of your four hours is inside a daily open-close") | how-to-find [972-1031], [1011-1071] | H | already grade +1 (`entry_on_htf_kl`); optional filter `ct_require_zone_kl` (default off) |
| Counter-trend itself is lower grade: "more like a counter trade"; no TP beyond the first level; he accepts "fewer setups" | day-5 [397-407, 1166]; 03 5.4 | M | grade -2 steps and cap at A (never A+) |
| Wrong-side structure = a loss: sold an "A+" KL stack against D/W up and closed on loss ("structure first, entry last") | things-to-note [200-345, 389-409] | H | motivates freshness + bounded life + HTF-KL reaction; the engine cannot see "draw on liquidity" |
| Do not buy into a fresh opposing D/4H level: "if you want to buy and price is reacting from a daily or 4H sell (fresh), leave the buy alone, price will first sweep it" | part-1 [1596-1690] | H | NOT implemented (spec 02 7.8/4.3 hard block is deferred); listed as a known gap |
| Story life: the breakout must come the next day "or even the next two days" | how-to-find [890-911] | M | `ct_max_age_hours` (UNDETERMINED, default 96 h from the confirming breakout) |

### A5. Entry
Same models as 04: CM at the origin body of the lower-TF breakout (4H, 2H, 1H), optional fully-engulfing. Entry TF drops 4H -> 2H -> 1H as long as the stop fits the cap (A3) [day-5 761-1070]. A 4H trade is
preferred when its stop fits ("4H first", 04 5.5). 15m/30m are out of scope (no data).

### A6. Parameters (UNDETERMINED defaults; all `ct_*`)
`ct_build_tfs=(D,W)`, `ct_require_fresh=True`, `ct_max_age_hours=96`, `ct_require_next_period=False`, `ct_require_zone_kl=False`, `ct_stop_cap_fx_pips=15`, `ct_stop_cap_jpy_pips=23` (same 1.5x ratio as 04 S3),
`ct_min_rr=3.5`, `ct_grade_penalty=2`, `ct_max_grade="A"`.

### A7. Not implemented (documented)
Target advance on a 4H close (A2) beyond "nearest un-swept target" (a wick-swept target drops out, so the engine advances earlier than Kevin); fresh-opposing-level block (A4); M origin.

--------------------------------------------------------------------------------------------------------------
## B. 2H ENTRY TIMEFRAME

2H is a standard step of the refinement chain "4H -> 2H -> 1H" [day-5 761-1070; 04 2.6, 5.5; day-3 CADCHF 4H->2H->1H]. Bars: 2H bars start at 2-hour multiples of the same shifted NY clock as 4H, so every 4H bar is exactly two 2H bars
(Kevin's 2H box start 14:00 UTC+1 = 13:00 UTC on 26 Mar 2026 = a 2H bar start; weekly-recap-2 frame 1056 axis). Models on 2H: CM (BOS of the last 2H origin pivot, zone = origin body) and fully-engulfing + inducement ("2H engulfing + inducement ... fully bearish engulfing" [day-5 804-829], H);
HTF-zone check: the 2H zone overlaps the B rejection candle or sits on a KL of the 4H book. Stop cap and RR as in 04. 2H = default off (`use_2h=False`), also usable in the with-trend ladder.

--------------------------------------------------------------------------------------------------------------
## C. ENGULF-BIAS PATH (separate module, default off: `engulf_bias`)

Source: asm-trade-review (AUDJPY 7-9 May 2025), asm-top-down.
- Bias comes from a **fully bullish engulfing** of the 4H on a 4H / daily key level after a sweep: bearish candle, then a bullish candle whose BODY covers the bearish body ("no space left") AND whose low takes out the bearish candle's low (wick sweep) [trade-review 960-1180, 1480-1550] (M/H); a plain engulf that does not take the wick is weaker [1520-1530] (M).
  "Last night sellers were in control, now buyers are stepping in" [1380-1425] (H). The engulf sits on the KL: 4H 92.400 / daily 92.434, wick to ~92.12-92.17, frame trade-review f_01360 (H).
- "10+10=20, 16+4=20": another route to the same bias when the usual daily-reject story is absent [356-436] (M).
- Execution ladder: daily bias -> 4H KL reacts -> fully engulfing on the 4H -> go 1H: BOS, return, "breakout" (continuation) entry -> TP at the next KL/liquidity [1830-1945, 2050-2080, 1555-1690] (M). Entries 1H / 30m (30m out of scope), also 2H.
- Stop at the engulf/inducement extreme, ratios 4.2-4.8 shown [numbers table of the note] (M). TP 93.358 (daily KL).
- The AUDJPY engulf was NOT W/D aligned (W,M down, D up): it is a counter-trend entry path (`counter_trend` True when W or D MRB oppose).
- Invalidation (L, inferred): a 4H close beyond the engulf extreme or the level.
Definition used: 4H bars c1, c2; `fully_engulf(c1,c2,long, strict sweep)` (04 2.4); a BUY-role level of the D or 4H key-level book (A/V/open-close) with c2.low <= level <= c2.close (the level lies inside the engulf, close back above; mirror for sells);
direction d; the "machine" is alive `eb_max_age_4h` 4H bars (UNDETERMINED, default 12 = 2 days), killed by a 4H close beyond the engulf extreme; entries: CM on 2H/1H whose breakout comes after the engulf close; target = next un-swept D target. Not part of the 03 gate.

--------------------------------------------------------------------------------------------------------------
## D. RETEST-OF-BOS STORYLINE LIFECYCLE (separate module, default off: `retest_bos`)

Evidence: asm-weekly-recap [736-770] "when you have a key level like this, price has two places to react from: this breakout level or this V-shaped key level ... any of those two"; [1256-1290] after a close-body break "there is a recent BOS ... you cannot use your favourite entry mode there ... I'll be taking my price from either this place or this particular place" (H/M).
WR-B2 (GBPAUD sell 20 Feb 2026, frame weekly-recap f_01056: 4H, level 1.91456 = the broken daily level): weekly, daily and 4H all bearish; the first daily rejection (17 Feb) had already reached its target; Kevin sells the RETEST of the 19 Feb daily BOS level, entering ~10 hours before that daily candle closes (WHY_NOT_ALIGNED s2).
Rules:
- D1. The storyline does not die when its first target is tagged; the broken (BOS) level stays an entry area until structure is lost (B close beyond the level on the far side) [weekly-recap 736-770; day-4 USDCAD weekly breakout + retest]. (M) Mechanically `t8_done=False` for this ladder.
- D2. Entry is inside the still-forming daily candle: the H1 bars of the open D candle are visible, so a retest of the broken level is read live: an H1 bar wicks to the BOS level and closes back on the trend side ("I don't even need the daily timeframe to close" [live-session 1371-1396], L; contradicted by how-to-find [221-245] for the daily REJECT story, so this applies only to the retest ladder).
- D3. Preconditions (with-trend): W, D and 4H MRB all equal the trade direction (this is the with-trend case) and the D MRB's last break (BOS/BMS) is <= `rb_max_age_d` (default 5) daily bars old.
- D4. After the retest tap the usual lower-TF break + CM entry on 4H / 2H / 1H applies; the HTF-zone gate is satisfied by the BOS level.
This ladder is labelled `RB`, `counter_trend=False`; its signals are never mixed into the with-trend (`WT`) or counter-trend (`CT`) counts.

--------------------------------------------------------------------------------------------------------------
## E. Source gaps and honesty notes
- The CT ladder's quality filters are a minimal reading of what Kevin says; several of his CT trades (TN-E3 monthly/weekly reaction with 1H continuation, TRS 4H-origin scalps, AM lessons) are on 15m/30m entries the engine cannot observe.
- The hold-out records were read qualitatively in WHY_NOT_ALIGNED while these rules were identified (AI-A3, PI-P1, D5-5, TR-A2a/c). Any hold-out number for A/C/D is therefore contaminated and is not an out-of-sample test.
- Day-5 itself calls the trade "counter trend" but uses the identical D-reject -> 4H-breakout -> refine sequence, so risk and targets are the same as with-trend except for the filters/grade above.
