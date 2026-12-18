# Why the kk2 engine is not aligned with Kevin's shown trades (qualitative root-cause study)

Branch claude/cool-turing-kmlmlq, engine = committed final defaults (C1-C5, min_rr 3.5). Scope: every trade record with price data (37 directional records:
24 TRAIN + 13 HOLD-OUT; WR2-H2 has no direction; TN2-X1, TR-A1, TD-E1 are XAUUSD without price files; 3 GER40/crypto records have no data).
**Hold-out was read here, qualitatively.** It is therefore no longer a clean hold-out for any fix proposed from it (section 4 keeps two lists). No new
hold-out run was made; the hold-out numbers below are a re-score of the existing default-engine output, reported as one aggregate.
Evidence: transcripts `knowledge-base/videos/asm-*/transcript.txt` (`[ts]` = seconds), study notes `kk2/study`, frames (kk_frames: asm-day-3/f_00372.jpg,
asm-how-to-find-good-setup/f_00836.jpg viewed this session; most Kevin states come from the transcript, because the frames show his lines, not his W/D/4H call).
Engine state = most-recent-break (MRB, n=2 close pivots) per TF at Kevin's fill (or window start if no fill time), plus stage statistics over the whole window
(`stage hours`: hours with a same-direction CONFIRMED storyline / W,D,4H aligned / gate passed) from the trace (`diagnose_trace`).

## 1. Scoring at two tiers (definition frozen in SETUP_MATCH.md before scoring)

| tier | TRAIN (n=24) | HOLD-OUT (n=13, one aggregate) |
|---|---|---|
| 1 strict: same direction, entry within 0.1% | 3 (D3-3, D4-1, D6-1) | 2 (WR-A4, D3-4) |
| 2 setup: dir + time + engine entry inside Kevin's stop..target + engine stop inside Kevin's stop + engine story K within his entry zone (+-0.15%) | 3 (WR-A5*, D5-7*, D6-1) | 2 (WR-A4, BB-E3*) |
| 2b (added AFTER seeing tier 2, post-hoc): tier 2 without the K-zone test | 4 (+D4-1) | 3 (+D3-4) |

\* records without stated prices are scored direction+time only. The K-zone test fails for D3-3/D3-4/D4-1 because the engine's K is the wick-based weekly A/V
level (0.58278 vs Kevin's body-top 0.5770 line), a level-geometry difference. Relaxing the definition to setup level adds only ONE record per split:
the engine produces **no same-direction order at all** for 20 of 24 TRAIN and 9 of 13 HOLD-OUT trades, so the miss is upstream of entry geometry.
Entry TF 15m/30m/2H (TRS1-K/G, TRS2-AU/NZ, TR-A2a-d, TD-E2, AM-2a-c, D5-3, D5-5, WR-B2) is "entry unobservable" from H1; the story/direction is still scored (tier 2 needs an order, which these never get).

## 2. Per-trade table

Legend: eng = engine MRB (M W D 4H, +1 up/-1 down) at fill; stage = hours in window [storyline | W,D aligned | full gate]. Classes: MIS = engine misreads structure;
STRICT = spec rule too strict; DIFF = Kevin's rule differs from spec; CT = counter-trend / non-SLK trade; LTF = lower-TF entry; DATA = H1 limit. T/H = TRAIN/HOLD-OUT.

| id (sp) | pair dir, date | Kevin's motive (quote, ts) | Kevin W/D/4H | engine state | gate that differs | class | tier1/2 |
|---|---|---|---|---|---|---|---|
| WR-A4 (H) | EURAUD sell 18 Feb 26 | weekly BOS down -> daily BOS down -> price taps daily KL (weekly behind) -> 4H "QMRO": "weekly, daily and 4 hours, they are in alignment" [weekly-recap 1160-1250]; stop 15-20 pips, TP = low then weekly KL [1200, 1328] | all bearish (explicit) | M+1 W-1 D-1 4H-1; stage 107/125/107 | none (matched via 1H order 1.67463, Kevin 4H 1.67481) | with-trend | 1/1 |
| WR-A5 (T) | EURAUD sell 17-20 Feb | "second confirmation" 4H model [1224-1240] | same | same; stage 73/85/65 | none (direction match) | with-trend | 0/1 |
| WR-B2 (H) | GBPAUD sell 20 Feb 09:00 | same alignment; after the daily BOS the "last V-shaped key level or breakout level" is where price reacts [740-770]; 4H level 1.9145 then 2H model (frame 1056) | all bearish | M-1 W-1 D-1 4H-1; stage 54/67/54 but the only D sell machine (rej 17 Feb) is DONE (target 1.91189 tagged 18 Feb 02:00); the next D rejection closes 20 Feb 22:00, 10 h AFTER Kevin entered | storyline lifecycle + B-close requirement: Kevin trades the retest of the 19 Feb daily BOS level inside the forming daily candle | DIFF + LTF(2H) | 0/0 |
| WR2-E4 (T) | EURCHF sell 26 Feb | monthly + weekly last break down "no buys" [344-396]; 3D and 1D KL "exactly the same ... where two key levels overlap", inducement, then 4H QMR on the same level [778-1028]; "price sold down to here was my TP" | M,W,3D,1D down (D "most recent breakout downside" [741]) | M-1 W-1 D+1 4H+1 at fill (daily rallied into the KL, closing above 0.91269 on 20 Feb); a D sell storyline at K=0.91486 (his 0.9150) CONFIRMED 24 Feb 10:00, HIGH grade; stage 88/50/50 | gate: D and 4H MRB must already equal sell; at a reversal-at-KL entry they are, by construction, still up | gate too strict (+min_rr x1) | 0/0 |
| WR2-G4 (T) | CHFJPY buy 22-24 Feb | "weekly monthly three days they are all bullish and even one day" [1175-1228]; TP 3D box top | M,W,3D,D bullish | M+1 W+1 D-1 4H-1 (n=2); n=1 structure: D +BMS 199.47 on 18 Feb; stage 10/0/0 | D MRB: n=2 close pivots lag Kevin's daily read | MIS | 0/0 |
| WR2-G5 (T) | CHFJPY buy 24 Feb | "I also caught the last one", continuation, ratio ~6 [1281-1290] | same | W+1 D-1 4H+1; stage 20/170/8 (min_rr x2) | D MRB lag again, then min_rr | MIS + STRICT | 0/0 |
| WR2-H1 (H) | AUDCHF buy 26-27 Feb | setup seen 13 Feb, "triggered on the 26th", "when the level is right" [1460-1480]; 4H long after a bearish sweep | alignment (bullish W/D) | M-1 W+1 D+1 4H+1; M and W storylines CONFIRMED; stage 72/72/38; attempts zone_used, stop_cap | entry geometry only | STRICT | 0/0 |
| TN-E1 (H) | EURGBP sell 3-4 Nov 25 | stacked KL (D, 4H, 8H, 3H, 2H, 1H) "A-plus ... I took a big risk ... I realized my mistake and closed on loss" [200-345]; rule "structure first" [389-409] | D/W up (he sold against them) | M+1 W+1 D+1 4H-1; no sell storyline (0 h) | n/a: Kevin's own error | CT (loss, non-SLK) | 0/0 |
| TN-E3 (H) | EURJPY sell 4-5 Nov | monthly/weekly KL reaction, "I have a reason to sell into that region", 1H continuation, TP1 1:8 [1564-1660] | HTF reaction, no W/D MRB alignment stated | M+1 W+1 D+1 4H-1; 0 h storyline | no sell storyline; HTF-reaction sell | CT, shorter ladder (M/W reaction -> 1H CM) | 0/0 |
| TR-A2a (H), TR-A2b (T), TR-A2c (H), TR-A2d (T), TD-E2 (T) | AUDJPY buy 7-9 May 25 | bias = "fully bullish engulfing" (sweep + engulf) of the 4H on 4H KL 92.400 / daily 92.434; "10+10=20, 16+4=20" other models same bias [trade-review 356-436, 960-1180]; 1H BOS then 30m entries; TP 93.358 | not W/D aligned (W,M down, D up, 4H engulf) | M-1 W-1 D+1 4H-1; 0 h storyline in all windows | bias path (engulf) does not exist in the gate; counter to W/M | DIFF + CT + LTF(30m) | 0/0 each |
| TRS1-S (T) | CADJPY sell 28 Mar 25 | bias from the highest TF with a fresh reacting level (4H) "then go 1H -> 30m"; student's sell "cheapest of all trades" [938-1020, 534-605] | 4H-origin; no W/D alignment stated | M-1 W-1 D+1 4H+1; M story CONFIRMED; stage 17/0/0 | gate: D, 4H MRB up | gate too strict + LTF | 0/0 |
| TRS1-K (T) | CADJPY sell 28 Mar 15:15 | same, entry on a 15m KL "10 pips stop", TP next level [1424-1451] | same | M-1 W-1 D+1 4H-1; stage 8/0/0 | D MRB up | gate + LTF(15m, unobservable) | 0/0 |
| TRS1-G (T) | GBPUSD buy 27 Mar | 1H KL under a sweep, break up, ratio 7.6 [2036] | 1H-origin | M-1 W+1 D-1 4H-1; no storyline | 1H-origin (not built: BUILD_TFS M,W,D) | LTF + DIFF | 0/0 |
| TRS2-AU (T) | AUDUSD sell 26 Mar 14:45 | 4H bias, 15m KL with inducement, stop 5 pips [part2 124-345] | 4H-origin | M-1 W+1 D-1 4H+1; W story; stage 6/0/0 | W and 4H MRB against | gate + LTF(15m) | 0/0 |
| TRS2-NZ (T) | NZDUSD sell 28 Mar | shown, not discussed (no prices) | - | M-1 W+1 D+1 4H-1; D story; stage 7/0/0 | W, D | gate + LTF(30m) | 0/0 |
| TRS2-EJ (T) | EURJPY buy 27 Mar 1H | "bullish on daily, 4H, 1H" [part2 1053-1062]; waits inducement, enters on close above [997-1100] | D/4H/1H only (W not mentioned) | M-1 W-1 D+1 4H+1: engine agrees with Kevin on D/4H but gate needs W; no storyline | W gate (Kevin's ladder skips W/M) | DIFF (short ladder) | 0/0 |
| D3-3 (T) / D3-4 (H) | CADCHF sell 24 Mar 13:00 | weekly A-shape KL + sweep of prior high, "daily reject daily", 4H breakout "price is now bearish on the daily", QMR1 + inducement, 5-pip stop on 1H [day-3 98-446]; TP = swing low 0.57198; frame f_00372 | W,D,4H bearish after the break | all -1; M story; order 0.57524/0.57615 RR 3.58, CANCELLED_TARGET_FIRST (price hit TP level before a fill; Kevin took the retest next day) | cancel rule (04 s2.1.5) | STRICT | 1/0 (D3-3), 1/0 (D3-4; 2b yes) |
| D4-1 (T) / D5-7 (T) | USDCAD buy 20-26 Mar | weekly breakout+retest = "weekly confirmed bullish", daily reject daily 23 Mar, 4H breakout 24 Mar, CM entries 1.3726, stop 15 pips, TP weekly KL 1.39172 [day-4 00:02-06:22] | W,D,4H up | all +1; W storyline; engine 1H order 1.37164, cancel target-first | engine entry TF 1H vs Kevin's 4H CM; cancel rule | LTF/entry | 1/0 ; 0/1 |
| D5-3 (T) / D5-5 (H) | GBPCAD sell 25-27 Mar | "more like a counter trade ... not a bullish trend, becomes bullish when we flip this zone" [day-5 397-547]; daily reject daily at a fresh open-close KL, 4H breakout, TP first low 1.84162, 2H engulf+inducement / 15m QM | counter: daily trend up; used only D-reject + 4H-break | M-1 W-1 D+1 4H+-; D story CONFIRMED 27 h / 12 h; gate 0 h | D MRB up (explicitly allowed by Kevin) | CT, shorter ladder + LTF | 0/0 ; 0/0 |
| D5-6 (T) | EURGBP buy 26-29 Mar | re-entry from "a simple one hour key level, the only valid level for me today" [day-5 166-372] | 1H-level | M+1 W-1 D+1 4H-1; W-sell story | W MRB | LTF/1H-origin | 0/0 |
| D6-1 (T) | EURUSD sell 26 Mar | W,3D,D,4H all most-recent-break down, A+ [day-6 591-764, 1408-1450] | all down | all aligned; order 1.1539 filled | none | matched | 1/1 |
| AI-A3 (H) | EURGBP buy 14 Jan 26 | "daily reject daily and 4H break out ... external, internal break ... entry on continuation, TP daily KL" [all-in-1 2031-2110] | D-reject + 4H-break | M+1 W-1 D-1 4H-1; buy D story 38 h; gate 0 h | W/D MRB down | CT, shorter ladder | 0/0 |
| BB-E3 (H) | CADJPY buy 17-31 Oct 25 | daily storyline "confirmed", continuation entry, TP 109.8 [building-a-bias 3796-3808] | W up, D/4H flipping | W+1, D-1 mostly; gate 51/360 h; buy order filled 31 Oct 19:00 | D MRB | gate (direction match) | 0/1 |
| HF-B2 (T) | GBPAUD sell 8-13 May 26 | "daily reject daily on Friday, on Monday four hours breakouts, price came back to this QMRO with rejection" [how-to-find 782-852]; entry "inside a daily open-close KL" [961]; frame f_00836 | W,D,4H down | all -1; D887S970 (K 1.88188) formed 8 May; gate only 8 h (4H MRB up); rejects min_rr x3, stop_cap | 4H MRB at retest, min_rr/stop cap | STRICT + MIS(4H) | 0/0 |
| PI-P1 (H) | USDCAD sell 24-30 Apr 26 | monthly bullish "not invalidated"; sell on weekly reject then daily break; "I don't do weekly markup, I pay attention to key levels" [price-intention 1186-1330] | counter-monthly | M+1 W+1 D-1 4H+1; D story 27 h | W MRB | CT, shorter ladder | 0/0 |
| VD-V7 (T) | GBPAUD buy ~29 Jan 26 | alignment lesson: M/W/D bullish, 4H breakouts up, sweep at 4H low; box shown only [video1162557611] | M,W,D bullish | M+1 W-1 D-1 4H-1; no storyline | MRB reads W/D down | MIS (or lesson illustration, not a taken trade) | 0/0 |
| KL-E3 (T) | GBPUSD sell 8 Jan 25 | key-levels lesson: "this is what key-level trading produces"; box read from tags, nothing said | none stated | M+1 W-1 D-1 4H-1 aligned; stage 6/192/4 (stop_cap) | stop cap | illustration | 0/0 |
| AM-2a (H) / AM-2b (T) / AM-2c (T) | GBPUSD buy Jan-Feb 25 | advanced-market-structure lesson: "sweep, breakout, inducement, take out the inducement, tap the key level and we buy" [advanced-ms 1753-1980]; 30m entries | AMS on 4H | W-1 (AM-2b/c D-1), no/short storyline | different model, counter-W | DIFF + illustration + LTF | 0/0 each |
| WR2-H2 (T), TN2-X1, TR-A1, TD-E1 (H) | - | no direction / no price file | - | not scored | - | DATA | - |

## 3. Answers to the specific questions

1. **Does Kevin require W+D+4H alignment?** Only for his "proper alignment" with-trend trades: weekly-recap [177-207, 260-269], weekly-recap-2 [1198-1210],
   day-6 [591-672] ("if monthly, only W and D needed"). In his own KL-driven trades he uses a shorter ladder and says so: day-5 GBPCAD "counter trade, trend still
   bullish" [466-547] (daily reject daily + 4H breakout, TP at first low); price-intention (monthly bullish "not invalidated", sells a weekly-reject + daily break, "I don't do
   weekly markup, I pay attention to key levels" [1282-1321]); student reviews build bias from the highest TF with a fresh reacting level (4H) [part1 938-1020];
   TN: HTF-KL reaction sell with 1H continuation. 14 of 29 misses are of these shorter-ladder kinds. Also the gate is self-contradictory for reversal-at-KL storylines:
   a D rejection of resistance by construction occurs while D (and 4H) MRB is still up (WR2-E4, D5-5, TRS1-S/K, AI-A3), so "D MRB == trade direction" cannot hold at the
   entry; it becomes true only after the move (Kevin states it in retrospect).
2. **Most recent break per TF vs engine swings.** Engine MRB = close-based pivot with n=2 (needs 2 closes each side) while the storyline uses n=1. Kevin reads
   the daily/weekly on a line chart by eye. Disagreements: CHFJPY D (G4/G5: Kevin up, n=2 down, n=1 up), GBPAUD V7. n=1 helps those but TRAIN-tests worse (section 5: no-trade 3/4, FP x2.5).
   Close-based pivots (S1) are consistent with Kevin (wick vs body irrelevant: every checked frame agrees); what differs is pivot SIZE, which Kevin never states.
3. **HTF candle boundary / "rejection closed".** Engine rolls D/W/M at 17:00 America/New_York, 4H bars start 21,01,05,09,13,17 NY; Kevin's frame labels (4H bars 02:00/06:00... UTC+1 in
   May) and the D3-3 entry bar (13:00 UTC = a 4H bar start) agree; no misdating found. The real timing gap is different: Kevin enters inside the still-forming daily candle
   (WR-B2: 10 h before the D close that the engine needs to form the rejection; also WR2-H1 trigger days after the setup), while the engine demands the B candle to be closed (spec 03 s0.2, 'pre_close_attempt' is only a flag).

## 4. Ranked root causes (29 missed directional trades; a trade may have 2 causes)

1. **Alignment gate applied at entry time to W/D/4H MRB, whereas Kevin's KL-reaction trades use a shorter ladder and are reversals by construction** (14): WR2-E4, TRS1-S/K, TRS2-AU/NZ, D5-3, D5-5, D5-6, AI-A3, PI-P1, BB-E3, TRS2-EJ, WR2-G5 (partly), HF-B2 (4H only). Course: day-5 [397-547], price-intention [1282-1321], part1 [938-1020], day-6 [591-633].
2. **No storyline of that direction exists because Kevin uses a different bias path or counter-trend/HTF-reaction logic** (9): TR-A2a-d + TD-E2 (engulf bias, [trade-review 356-436]), TN-E1 (his own loss), TN-E3, TRS1-G, VD-V7.
3. **Lower-TF entry (15m/30m/2H) and 1H-origin stories** (15 records, mostly co-occurring with 1/2): entry unobservable from H1; not a root cause of the missing order but of the missing price match.
4. **Entry-stage strictness with the right story** (7): WR2-H1 (zone_used/stop_cap), HF-B2 (min_rr, stop_cap), WR2-E4/G5 (min_rr), WR-B2 (no 4H break; 2H model), D3-3/D4-1 (target-first cancel), KL-E3 (stop cap).
5. **MRB pivot size (n=2) and storyline lifecycle** (4): WR2-G4/G5, VD-V7 (n=2 vs Kevin's read); WR-B2 (D storyline DONE at the first tag, Kevin trades the later BOS retest; T8 kills 49% of D storylines within 8 h of confirming, median life 8 h).
Lesson illustrations that are not documented trades (KL-E3, AM-2a/b/c, VD-V7) and Kevin's own admitted error (TN-E1) should not be counted as recall misses: about 6 of the 29.

### Fix lists (no hold-out score is reported for list B)

**A. Fixes derived from TRAIN evidence only** (TRAIN records TRS1-S, TRS1-K, TRS2-AU, WR2-E4, WR2-G4/G5, D5-3, D5-6, TR-A2b/d, HF-B2 + course text):
- A1 gate `HTF` (spec: W must agree and M must not oppose; D/4H are what the D->4H storyline resolves). Engine: `gate_mode="HTF"` (implemented, default OFF).
- A2 `t8_done=False` (storyline stays CONFIRMED until invalidated/superseded, because Kevin enters on later retests: WR2-H1 13->26 Feb, D3-3 next day). Implemented, default OFF.
- A3 pivot size `mrb_swing_n=1` (existing param).
- A4 data: build 2H/30m/15m so LTF entries become observable.
**B. Fixes that also used hold-out evidence** (WR-B2, WR-A4, TN-E3, TR-A2a/c, D3-4, D5-5, AI-A3, BB-E3, PI-P1, AM-2a, WR2-H1): (B1) retest-of-last-BOS-level storyline taking entries inside the forming B candle (WR-B2);
(B2) explicit counter-trend ladder (D reject + 4H break, TP capped at the first daily low, grade -1) (D5-5, AI-A3, PI-P1); (B3) engulf bias path (TR-A2a/c; needs 30m data); (B4) 3D in the stack (weekly-recap-2 [576-610]). Not implemented; no score may be quoted for them.

## 5. TRAIN validation of list A (TRAIN only, 15.67 pair-weeks; baseline = final C1-C5)

| variant | trade dir /24 | full /18 | tier 2b /24 | no-trade /4 | bias /10 | FP unmatched orders per pair-week |
|---|---|---|---|---|---|---|
| baseline | 5 | 3 | 4 | 4/4 | 6/10 | 0.32 |
| A1 gate HTF | 7 | 4 | 4 | 4/4 | 4/10 | 0.70 |
| A2 t8_done off | 5 | 2 | 4 | 4/4 | 7/10 | 0.70 |
| A1+A2 | 7 | 3 | 5 | 4/4 | 5/10 | 1.02 |
| A3 mrb_swing_n=1 | 6 | 2 | 6 | 3/4 | 5/10 | 0.77 |
| A3+A1 | 6 | 3 | 4 | 3/4 | 6/10 | 1.08 |

No variant improves recall without doubling the false-positive rate and/or costing the bias or no-trade check, so **none is adopted**: the engine default is unchanged.
Safe to implement now: the default-off options, the setup-level scorer (`setup_score.py`) and tests. Next, before touching behaviour: (i) get 2H/30m/15m data, (ii) a labelled
sample of days Kevin did NOT trade to measure precision of the A1 gate, (iii) design B1/B2 on new data, not on these 81 records.
