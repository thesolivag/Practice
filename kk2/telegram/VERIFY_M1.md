# Kevin King's Telegram trades re-verified at M1

Script: `python3 -m kk2.telegram.verify_m1 [BARS_DIR]` → `verify_m1.json` (per-trade rows with the H1 result alongside, plus summaries).
Earlier H1 run: `verify.py` / `verify.json` / `REPORT.md` §2.

## Data and rules

**Bars.** cTrader IC Markets **bid** bars in UTC, labelled by bar open time.
- M1 is available from 3 days before to about 11 days after each trade's first post.
- M15 covers 2022-12 to 2026-12-04, XAUUSD included.

For each pair the script builds one **hybrid series**: M1 bars in every 15-minute bucket that has M1 data, and the M15 bar elsewhere. Each fill and exit records which resolution it happened on.

**Checks.**
- M15 resampled to H1 reproduces the H1 data used by `verify.py` exactly (0 mismatches; checked on EURUSD, GBPJPY and XAUUSD).
- M1 resampled to M15 matches M15 in all but 0-4 of 2-15k bars per pair.
- Two recap trades (T172 on 2025-11-29, T186 on 2025-12-16) have no M1 around the post. They run on M15.

**Fill and exit rules.** These are unchanged from `verify.py`; only the bar size changes.
- **Pre-trade:** a limit at entry, live from the first bar starting at or after the post time (now the next minute, not the next hour). If the target trades first the trade is excluded. 14-day fill limit.
- **Live / recap:** fills on the first bar inside the chart window that touches entry. As a sensitivity, the last touch before the post is also run.
- **Exit:** stop versus target. If both are touched in the same bar the result is ambiguous: it is booked stop-first, and target-first is also reported. The fill-bar logic is the same as `verify.walk`. 30-day hold limit.
- **R:** a win is the planned RR and a loss is −1. No costs.
- **No stop drawn:** an assumed 10-pip stop ($5 on XAU) is used.

**Train/test split:** TRAIN is before 2025-12-02 09:20 UTC and TEST is from then on. This is the cut used in `compare.py`.

**Ask-side approximation.** The bars are bid, and his charts are bid charts too. The spread changes only which levels trade:

| side | entry fills when | stop fills when | target fills when |
|---|---|---|---|
| buy | bid ≤ entry − spread | bid ≤ stop | bid ≥ target |
| sell | bid ≥ entry | bid ≥ stop − spread | bid ≤ target − spread |

Fills happen at the drawn levels, so R stays at −1 or the planned RR.

Spreads are fixed, typical retail standard-account values:

| pair class | spread |
|---|---|
| USD majors | 1.0 pip |
| EUR/AUD/CAD/CHF/NZD/JPY crosses | 2.0 pips |
| GBP crosses and EURNZD | 3.0 pips |
| XAUUSD | $0.30 |

A 2× spread stress is also run. Commission is not included.

## 1. Results by first-post kind (stop-first; target-first is identical everywhere at M1)

| first post | filled | win rate (95% Wilson) | mean R (95% bootstrap) | ask 1× | ask 2× | live/recap last-touch rule |
|---|---|---|---|---|---|---|
| **pre-trade** | 17 | **52.9%** (31-74) | **+2.71** (+0.89 to +4.59) | +2.50 (+0.46 to +4.71), n=15 | +2.50, n=15 | – |
| live | 84 | 8.3% (4-16) | −0.16 (−0.72 to +0.48) | −0.15 | −0.15 | 54.2%, +5.17 (+3.59 to +7.05) |
| recap | 109 | 12.8% (8-20) | +0.24 (−0.34 to +0.88) | −0.28 | −0.64 (−0.93 to −0.24) | 76.1%, +8.58 (+5.46 to +13.87) |
| all | 210 | 14.3% (10-20) | +0.28 (−0.16 to +0.73) | −0.03 | −0.21 | 66.7%, +7.10 |

**Pre-trade detail.**
- 9 targets and 8 stops. Planned RR averages 7.1, so break-even needs a 12.4% win rate.
- Split: TRAIN n=15, 46.7%, +2.15R (+0.32 to +4.19). TEST n=2, both wins, +6.95R. TEST is too small to say anything.
- Without the 3 trades with flagged or conflicting levels: n=14, +2.04R (+0.33 to +3.96).
- FX only: n=16, +2.68R.
- Ask 1×: two winning buy limits (T112 XAU, T202 GBPCHF) are never reached by the ask. They become "target before fill" and drop out, which is not a loss.
- With the spread and without the flagged trades: **n=12, 41.7%, +1.66R (−0.22 to +3.74)**.

**Live / recap.**
- Under the first-touch rule the result is unchanged from H1: early fills hours or days before his real entry, stopped out by 5-15 pip stops.
- The last-touch rule is an optimistic bound, because it conditions on the trade being open or won when he posted.
- The spread hurts recap trades most: tight sell stops are hit by the ask.
- 57 live/recap fills fall before the M1 window, where the chart window starts more than 3 days before the post. They are evaluated on M15.

**Remaining ambiguity.**
- Same-bar stop-vs-target ambiguity: **0** on M1 and 0 on M15.
- All 19 trades still labelled ambiguous are fill-bar cases in which the entry and the stop trade in the same bar and the touch comes from the far side: 8 on an M1 minute, 11 on an M15 bar. They are losses under both orderings.

## 2. H1 vs M1, trade by trade

207 trades filled under both. Rows are H1, columns are M1 (stop-first):

| H1 \ M1 | loss | win | still ambiguous (loss) |
|---|---|---|---|
| clean loss | 107 | 0 | 0 |
| clean win | **1** | 28 | 0 |
| ambiguous, booked loss | 50 | **2** | 19 |

Classification counts: 154 same, 50 ambiguous resolved as a loss, 2 ambiguous resolved as a win, 1 changed by an earlier fill, 3 newly evaluable.

Why outcomes changed:
- **Same-bar ambiguity resolved.** 52 of the 71 H1-ambiguous trades now resolve: 50 confirm the stop-first loss and 2 become wins.
  - T238 GBPAUD recap: +10.3R.
  - T268 NZDCAD recap: +5.2R.
  - The H1 primary rule (stop-first) was right in 50 of the 52 resolved cases.
- **Earlier fill.** T086 GBPAUD (pre-trade, entry read as "~2.0707") went from a win to a loss.
  - The post came at 12:04. M1 fills the limit at 12:35 and stops it at 12:37 (MFE 0.9R).
  - H1 could only start at the 13:00 bar, which filled and went to the target.
  - This is the only pre-trade change, and it moves the pre-trade mean from +3.39 to +2.71R.
- **Newly evaluable.** The data now runs to 2026-12-04, so 3 trades become evaluable: T303, T304 and T305, all December 2026, all losses.
- **No other changes.**
  - On the same 207 trades, mean R moves +0.27 → +0.30 overall, pre-trade +3.39 → +2.71, live −0.14 → −0.14 and recap +0.08 → +0.25.
- **Stops within 2 pips.** M1 is the same feed as the H1 (identical extremes), so the 33 H1 "marginal" stops are still stops. The data resolution cannot flip them; only a different broker feed could. Feed tolerance is tested directly instead:
  - **Stop 2 pips wider** (XAU $1): 8 losses become wins (pre-trade 1: T138; live 3; recap 4) and none go the other way. Pre-trade +2.50R; all +0.37R.
  - **Target 2 pips nearer:** 4 losses become wins (pre-trade 1: T126). Pre-trade +3.00R.
  - The stop-bar breach count at M1 (115 ≤2 pips) is **not** comparable with H1: the first touching minute rarely overshoots. Use the flip counts above instead.

## 3. MFE / MAE at M1 and simple management

Losers that first reached a given R before being stopped:

| first post | n stopped | ≥1R | ≥2R | ≥3R | ≥5R |
|---|---|---|---|---|---|
| pre-trade | 8 | 5 (62%) | 5 (62%) | 4 (50%) | 2 (25%) |
| live | 72 | 50% | 38% | 25% | 12% |
| recap | 81 | 49% | 26% | 17% | 9% |
| all | 161 | 50% | 33% | 22% | 11% |

Winners' MAE before the target: median 0.5R and p90 1.0R overall (pre-trade median 0.7R). About one winner in ten came within a pip or two of its stop.

**Management for the 17 pre-trade trades.** Exploratory: chosen after seeing the data, and n is small. The pessimistic intra-bar order is used.

| rule | mean R (95% CI) | total R | wins |
|---|---|---|---|
| as posted (full target) | **+2.71** (+0.89 to +4.59) | 46.1 | 9 |
| 50% at TP1 label + BE (3 trades have a TP1) | +2.53 (+0.81 to +4.34) | 43.0 | 9 |
| 50% at 2R + BE | +2.24 (+1.25 to +3.26) | 38.0 | 14 |
| 50% at 1R + BE | +1.43 (+0.53 to +2.41) | 24.3 | 14 |
| fixed exit at 5R | +2.51 | 42.7 | 11 |
| fixed exit at 3R | +2.01 | 34.2 | 13 |
| fixed exit at 2R | +1.47 | 25.0 | 14 |
| fixed exit at 1R | +0.65 | 11.0 | 14 |

- No management rule beats his full targets on the mean.
- A partial at 2R with break-even narrows the CI and turns 5 of the 8 losers into small winners, giving the steadiest equity, at a cost of about 0.5R per trade.
- Partials at 1R give up the most, because winners' adverse excursion often reaches entry again: T122, T136 and T149 hit 1R, came back to break-even, then went to the target.

## 4. Stop size and time in trade (filled trades, M1)

**Stop size in pips** (median, p25-p75):

| | pre-trade | live | recap | all |
|---|---|---|---|---|
| USD majors | 12.4 (11.0-19.6), n=8 | 7.8 (5.9-9.9) | 6.7 (6.0-13.0) | 8.1 (6.0-11.9) |
| crosses | 9.2 (8.0-10.1), n=6 | 8.3 (7.1-10.2) | 7.8 (5.4-10.6) | 8.2 (5.8-10.4) |
| JPY crosses | 6.7, n=2 | 10.0 (8.2-12.4) | 11.8 (8.6-14.6) | 11.0 (8.0-13.2) |
| XAU | $11.5, n=1 | $6.2 ($5.6-7.8) | $6.8 ($3.8-9.0) | $6.4 ($4.8-8.4) |

Pre-trade stops are wider. That set includes EURUSD with a 37-pip stop, USDJPY with 94 pips and XAU with $11.5.

**Time from fill to exit** (median, p10-p90):

| | winners | losers | losers stopped ≤5 / ≤15 / ≤60 min |
|---|---|---|---|
| pre-trade | 29 h (12.5 h-5.3 d) | 6.9 h (4 min-5.3 d) | 2 / 2 / 2 of 8 |
| live | 15 h (8.5 h-30 h) | 59 min (3 min-14 h) | 15 / 22 / 36 of 72 |
| recap | 29 h (6 h-7.7 d) | 2.1 h (3 min-11.8 h) | 9 / 24 / 35 of 81 |

- Pre-trade losers stopped within minutes: T086 (2 min) and T154 (5 min, MFE 0).
- Live and recap stop-outs within minutes are mostly the first-touch fill artifact: a fill well before his actual entry.
- Winners take a day or more. This fits his 7-10R targets with 5-15 pip stops.

## 5. Conclusion

With exact minute data, the 17 pre-trade setups posted with full entry, stop and target show a **positive expectancy: 52.9% wins, +2.71R per trade (95% CI +0.89 to +4.59)**.
- The break-even win rate at his average 7.1 RR is 12%.
- This is lower than the H1 estimate of +3.39R. The difference comes from one trade (T086) that fills and stops within the hour of the post, which H1 could not see.

How robust it is, from the most to the least favourable variant:

| variant | n | mean R | 95% CI | CI above zero? |
|---|---|---|---|---|
| target 2 pips nearer | 17 | +3.00 | – | – |
| stop 2 pips wider | 17 | +2.50 | – | – |
| ask-side spread 1× and 2× | 15 | +2.50 | +0.46 to +4.71 | yes |
| without best trade | 16 | +2.27 | +0.50 to +4.09 | yes |
| without 3 flagged trades | 14 | +2.04 | +0.33 to +3.96 | yes |
| without best two trades | 15 | +1.84 | +0.19 to +3.61 | yes |
| flagged trades removed and spread applied | 12 | +1.66 | −0.22 to +3.74 | **no** |

So the sign holds under every fill, spread and feed variant tested, but the size is uncertain. The point estimate ranges from about +1.7 to +3.0R, and the most conservative combination is no longer significant.

What the evidence cannot settle:
- The sample is n=17, and 15 of the 17 are TRAIN (before Dec 2025).
- The result relies on a few 8-10R winners.
- The 54 pre-trade posts without a stop cannot be tested as drawn: with an assumed 10-pip stop, all 30 that fill lose.

The live and recap posts still cannot estimate performance. Their outcome depends on which touch is taken as his fill: first-touch gives −0.16R / +0.24R, last-touch gives +5.2R / +8.6R. Their posting time, after the entry or after the result, is a neutral property of that sample that makes it unsuitable for this measurement. M1 resolves the bar-order question (ambiguity 71 → 0 true same-bar cases) but not the fill-identity question.
