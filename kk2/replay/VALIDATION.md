# Component validation (independent of trade replay)

Question: does each kk2 component reproduce what Kevin actually drew or said? Inputs used: `kk2/study/*.md`, extracted frames, H1 prices, engine API. No replay results, no other strategy docs.

## Method
- `component_truth.json`: 85 items ("Kevin drew/said X on pair P, TF T, as of D"), each with price tolerance (pips), time window, confidence (27 H, 57 M, 1 L). 60 are data-verified (a matching candle structure exists in the H1 data inside the tolerance and window); 25 are statement-only (bias, state) and cannot be price-verified. 0 failed verification. Builder: `component_truth_build.py`. Mix: bias 23, swing 17, level 17, tap 11, fresh 7, bos 6, bref 4.
- Engine run in isolation per item: H1 truncated to bars ending <= as_of (no lookahead), `Engine` run, then structs/mrb/books/story read (`component_eval.py`). Tap is scored by a private LevelBook replay with `reaction_level`; bref by Kevin's tap level K then `breakout_reference`.
- Chance baseline: Monte Carlo of random (price, bar-window) draws in the same window, price range and tolerance. Lift = recall / chance. Bias baseline is 0.5 (and a 20-bar momentum rule). 95% Wilson CIs in `out/comp_*.txt`. Medium and high confidence items only enter the summaries.
- Split 50/50 by cluster (video, pair): A (43 items, used for diagnosis/tuning), B (42, held out). Only C6 below was derived from A-side evidence plus the three gap drawings; B is reported separately.

## Scores (DEFAULT engine, all items; lift over chance)
Ranked weakest-first.

| rank | component | recall | chance | lift (CI lo) | A | B | note |
|---|---|---|---|---|---|---|---|
| 1 | bias (k2 mrb) | 21/23 = 0.91 | 0.50 | 1.83x (max 2.0x) | 0.83 | 1.00 | momentum baseline 0.83; k1 0.83 |
| 2 | tap+reject (price) | 7/11 = 0.64 | 0.072 | 8.8x (4.9) | 0.50 | 1.00 | side/bar only 10/11 |
| 3 | tap precision | 7/66 engine taps matched | 0.024 | 4.5x | | | engine emits ~6x more taps than he draws |
| 4 | swing k1, native close | 9/16 = 0.56 | 0.016 | 36x (21) | 0.38 | 0.75 | close-or-wick 15/16 = 0.94 |
| 5 | swing k2, native close | 6/16 = 0.38 | 0.016 | 24x | | | close-or-wick 0.75 |
| 6 | swing precision k1/k2 | 0.08 / 0.10 | 0.006 | 15x / 19x | | | he marks few swings |
| 7 | key level (kind+price+time) | 15/17 = 0.88 | 0.027 | 32x (24) | 0.78 | 1.00 | level precision 0.03, 14.5x |
| 8 | BOS k1 | 5/6 = 0.83 | 0.019 | 44x (23) | 0.50 | 1.00 | precision 0.50 |
| 9 | fresh/used state | 6/7 | n/a | n/a | 2/2 | 4/5 | |
| 10 | breakout ref R (price) | 3/3 | 0.20 | 5x | 2/2 | 1/1 | break time 2/3; integrated machine 4/4 |

Small n: intervals are wide; only bias and tap-precision are weak in a statistical sense. Everything else is far above chance. Swing/BOS "lift" mainly says the engine finds real structure; it does not say the engine marks the same swings he does (see precision).

## Failures and causes
| id | item | engine | cause | course evidence |
|---|---|---|---|---|
| CT004 | EURGBP W bias bullish (all-in-1, 20 Jan 2026) | bearish | engine rule differs: flips on the first close beyond the last opposite pivot; he keeps bias until a weekly close below the HL | weekly-recap frames f_00372/f_00484 (viewed) |
| CT048 | USDCAD M bias bullish | bearish | same rule difference (monthly low must break) | price-intention, monthly low 1.3665 |
| CT001, CT002 | EURGBP W HH/HL lines at wick (0.886, 0.8595) | close pivot 36-44 pips off | engine rule differs: weekly candle swings are wick-drawn by him; engine k1 pivots are close-based (wick matched) | all-in-1 f_01092, f_01728 |
| CT047 | USDCAD M low 1.34846 | 139 pips off | engine rule (close vs wick) | monthly recap frames |
| CT055, CT077, CT081 | 4H/D lows and tops | 6-16 pips off | engine rule (close vs wick); within wick tolerance | statements say "wick" |
| CT023 | EURAUD W V level 1.71717 | no pivot within 51 pips | ambiguous course statement (body vs wick of the base) | study notes flag it |
| CT061 | GBPUSD D low 1.2156 | no pivot | likely data limit (no H1 pivot near the drawn low); not confirmed | |
| CT003 | EURGBP W BOS 0.8755 | none | engine rule (BOS drawn at a wick high; see CT001); not verified on the frame | |
| CT005 | EURGBP D OC_BULL 7 Jan 2026 ~0.8655 | V found at 0.86548 but not OC | engine rule: gap between c1 close and c2 open (about 0.1 ATR14) exceeds the fixed percentage tolerance; fixed by C6 | |
| CT072 | AUDJPY D OC_BEAR 92.434 | none | engine rule: c2 open 14.7 pips from c1 close (0.09 ATR14) exceeds fixed tolerance; fixed by C6 | chart f_01276; also CADJPY 2025-10-01 |
| CT053, CT054, CT071 | taps on a V/A fresh level | credited to a different level/side | not fully diagnosed: engine credits the tap to a different level (kind/price differs); side-only check passes. Likely engine rule (which level is credited) | |
| CT073 | AUDJPY 4H sweep of 92.40 | no level | downstream of CT072 (the level did not exist) | |
| CT046 | USDCAD W level "used" | fresh | not diagnosed (state mismatch only; one item) | |

## Fix proposals (ranked)
1. Bias persistence (CT004, CT048; also 2 more bias items on k1): both misses are sticky bias, but the protected-swing implementation (C7) also broke correct items (see below). Do not adopt; needs a rule that distinguishes a CHoCH from a BMS using his wording ("bullish until a close below the HL"), which the engine has no state for. Not implemented.
2. Tap precision: engine emits ~6x more taps than he draws. Needs a gating rule (HTF level only, first tap only). No course-backed rule found; not implemented.
3. Wick-drawn weekly/monthly swings (CT001, CT002, CT047, CT003): five items, but his line-chart swings (EURAUD D, CHFJPY W, EURCHF M) are close-drawn, so one rule cannot cover both. Proposal: expose `wick` vertices on mrb pivots for W/M candles only; not implemented (would need a candle-vs-line mode flag).
4. OC gap tolerance (C6, implemented opt-in): CT005 / CT072 and one more gap drawing.

## Implemented (opt-in only; DEFAULT unchanged, see CHANGES.md C6, C7)
- C6 `oc_gap_atr=0.12` (`CT_FIX` preset): OC pair gap tolerance = max(pct, 0.12 x ATR14). Three independent drawings (AUDJPY 2025-04-04, CADJPY 2025-10-01, EURGBP 2026-01-07) have gaps 0.09-0.12 ATR14. Component result: level 15/17 -> 17/17 (A 7/9 -> 9/9, B 8/8 -> 8/8). Cost: engine levels 530 -> 589, level precision lift 14.5x -> 12.6x; tap precision lift 4.5x -> 4.1x. Bias and swing unchanged. The tolerance was derived from the three gap drawings, i.e. items inside A and B; the B items were already passing at DEFAULT, so there is no held-out improvement, only a no-regression check. Treat as a supported-but-small fix.
- C7 `dir_protected` (protected-swing direction): fixes both sticky-bias items in a synthetic and real-data test, but bias k2 accuracy 0.91 -> 0.83 overall (A 0.83 -> 0.75, B 1.00 -> 0.91). Rejected, not in `CT_FIX`; flag stays for experiments.

Tests: `kk2/engine/tests/test_component_validation.py` (11 tests); full engine suite 95 pass.

## Caveats
- 25 of 85 items are statement-only. Course statements about "bias" rarely give a price, so bias scoring leans on the single stated direction at a date.
- Tolerances are per item (6-20 pips); wider tolerances raise both recall and chance.
- Frames viewed to check: all-in-1 f_01092/f_01728/f_02084, weekly-recap f_00372/f_00484/f_01100, recap-2 f_00540, CADJPY f_00868 (a 4H horizontal line at the Mar-2025 swing, consistent with the item).
