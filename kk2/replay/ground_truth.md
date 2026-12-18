# Kevin King SLK replay ground truth

Machine-readable: `ground_truth.json` (81 records). Built from the 24 study notes in `kk2/study/` (Worked examples tables, frame observations) and checked against H1 candles (26 FX pairs in the prices folder, plus XAUUSD from the cTrader debug file). Note: the study notes say GBPUSD/CADCHF are "not in the dataset", but the 26-pair H1 set does contain them, so those were verified too.

## Counts
- Records: 81 (call_type: trade 44, bias 21, no_trade 10, level 6)
- Confidence: H 9, M 43, L 29
- Data available: 72 yes, 9 no (GER40 x3, BTCUSDT/BTCUSDT.P x3, FARTCOINUSDT.P x2 plus one GER40 cross-reference; indices/crypto have no data)
- Confidence x data: H with data 9, M with data 41, L with data 22; H/M/L without data 0/2/7

## Verification status (field `verification_status`)
- entry_reached_outcome_unstated: 7
- levels_partly_untouched: 7
- levels_verified: 27
- mismatch: 4
- no_data: 9
- not_verifiable: 8
- verified: 19

Method: for trades with entry price and a window, find H1 bars whose range touches the entry (tolerance 3 pips, 0.03 on JPY crosses, 0.5 on XAU), then walk forward (up to 7 days past the window) until stop or target is hit. Several distinct touch episodes are recorded; `observed_outcome` is the first episode that does not resolve inside the entry bar (H1 cannot order events within a bar). Level calls were checked by whether any H1 bar in the window (+-3 days) touched the marked price.
Trades with entry+data: 30. Observed outcome agrees with stated win on the first clean episode: 19.

## Timezone finding
Charts that were UTC+1 (trade-review, day-3, day-5, part-1/2 sessions) convert cleanly by subtracting 1 hour, with NO daylight-saving shift (May 2025 and Mar 2026 charts still fit at -1h, not -2h). Evidence: first H1 touch of entry equals stated chart time minus 1h for TR-A1 (14:00 -> 13:00 UTC), TR-A2a (19:00 -> 18:00), TR-A2d (12:00 -> 11:00), TRS1-K, TRS1-G (07:00 -> 06:00), TRS2-AU, TRS2-EJ (09:00 -> 08:00), D3-3/D3-4 (14:00 -> 13:00), D5-3 (12:00 -> 11:00 touch), D5-5 (21:00 -> 20:00). Weekly-recap notes (EURAUD A4 03:00) match UTC directly, as the note states. Offset scan of window-start bars across all trades: offset 0 contained entry in 15/29 start bars vs 12/29 or fewer for any other shift (weak because many windows are day-level), so no alternative global offset is supported.

## Mismatches in stated date/price (data-verified)
- WR-B2 GBPAUD sell 1.91249: note says entry 09:00 on 20 Feb; H1 first reaches 1.91249 at 12:00-13:00 UTC (3h later). Not a timezone offset (3h); box start was likely drawn before the fill. Target 1.90274 hit 20 Feb 21:00 UTC (note's window said it closed Mon 23 Feb 03:00; hit earlier than stated).
- WR2-H1 AUDCHF long 0.54641 (SL 0.54568, TP 0.55179): stated trigger 26 Feb and TP hit 27 Feb. Data: price only reaches 0.54641 on 27 Feb 13:00-15:00 UTC (low 0.54611); max high 27 Feb was ~0.5509, so 0.55179 is NOT reached on 27 Feb. Sunday open 1 Mar 22:00 UTC gaps to 0.53789 (below the stop), then price recovers to 0.55188 on 2 Mar 16:00 (target first tagged then). Stated outcome contradicted for the date; flagged mismatch (weekend gap/spread matches his "spread at weekend big" remark).
- WR2-G5 CHFJPY long 201.472: 24 Feb touches stop out repeatedly (stop 201.174); winning episode only from 26 Feb 10:00 UTC to target 203.289 (27 Feb 15:00). Entry date therefore 26 Feb, not 24 Feb.
- WR2-G4 CHFJPY long 199.434: box labelled from Sun 22 Feb 23:00; first fill 23 Feb 12:00 UTC; target 203.435 first reached only 1 Mar 22:00 UTC (Sunday open), after the 24 Feb 19:00 label end; the note's "won to 202.796" is within the 10-27 Feb window but TP 203.435 was not reached in the labelled window.
- TR-A2c AUDJPY buy 92.505 (stated Thu 8 May ~10:00 chart): H1 range 8 May 09:00-11:00 UTC is 92.73-93.03; price only touched 92.505 at 06:00-07:00 UTC (3-4h earlier). Box time likely mis-read.
- D5-3 GBPCAD sell 1.8497/1.8512: stated entry 25 Mar ~12:00 chart (11:00 UTC) gets stopped the same hour (wick to 1.8515). The winning fill is 26 Mar 14:00 UTC; target 1.84162 hit 27 Mar 11:00 UTC. Either the entry was the 26 Mar bar or the stop was wider.
- D6-1 EURUSD: entry derived (1.1558) from 8.4R; first fills 26 Mar 00:00-05:00 UTC stop out; winning fill 26 Mar 20:00 UTC, target 1.1503 reached 27 Mar 12:00 UTC.
- VD-V7 GBPAUD long 1.9555: first touch 29 Jan 03:00 stopped out within an hour; later fills on 29 Jan 07:00-13:00 reach 1.97 by 15:00 UTC. Window uncertain (L).
- KL-E3 GBPUSD short 1.23723/1.23944: first touch 8 Jan 11:00 stopped; fill at 8 Jan 19:00 UTC runs to 1.21556 by 13 Jan 03:00 (matches "falls to 1.2156 by ~13 Jan").
- TRS2-AU AUDUSD short: entry 15:00 UTC 26 Mar fits (14:45 UTC start) but target 0.62783 not touched by box end 20:00 UTC; first reached 30 Mar 22:00 UTC (consistent with the note's "target may not have been tagged within box").
- TN2-X1 XAUUSD sell 3998.60: target 3912 not reached in window (consistent with note: target not reached by end of recording).
- Level-only calls: untouched levels listed in each record's `verification.levels_untouched` (mostly drawn-corridor/trend lines, or levels from outside the checked window, e.g. PI-P1 weekly 1.39171, AI-A1 corridor 0.82).

## Exclusions
Pure schematics/teaching with no market call were not given records: asm-live-session E1 (EURAUD doodle), asm-structuring, asm-consistency-rule (arithmetic only), advanced-ms AM-1, building-a-bias E0/E4, storyline E1/E3, video1162557611 V1/V3/V4/V5, key-levels E1/E2, how-to B4, GBPJPY P3 (skipped), day-4 D4 (unnamed pair).

## Caveats
Many levels/prices come from reading frame price tags (confidence M/L); `rr_stated` is as spoken or read from the position tool; derived values (entry 1.1558 for D6-1, RR for WR2-H1/TRS2-EJ) are marked in `notes`. H1 data cannot resolve intra-bar order; same-bar stop/target flagged as ambiguous. Items with confidence H: WR-A1, WR-A4, WR-B2, TR-A1, TRS1-K, D3-3, D3-4, D5-3, AI-A1.
