# Side by side: the old live bot (slk/) vs kk2, same data, same execution, same costs

Script: `python3 -m kk2.compare.side_by_side bot|kk2|report|lookahead` (its docstring has the full protocol).
Outputs: `side_by_side.json`, `side_by_side_tables.md` (all tables), `bot_lookahead.json`.

## Verdict

- **Neither engine has an edge after costs.** Every net CI includes zero or lies below it.
- **The old bot is the better of the two, and only before costs.**
  - Gross: +0.31R per trade [+0.03, +0.61]. That is +0.35R above its random-time control [+0.08, +0.65].
  - Net: −0.045R [−0.33, +0.28]. Total net is −22R over 498 trades.
  - Costs eat about 0.35R per trade. Its median stop is 11 pips with a 3R target, and 16% of its stops are 5 pips or less.
- **kk2 primary is clearly negative.**
  - Gross: −0.067R [−0.21, +0.08], which is at chance (+0.04 vs control).
  - Net: −0.31R [−0.46, −0.16] over 1,801 trades.
- **kk2 graded alignment beats random-time entries gross.**
  - +0.19R over the control [+0.08, +0.31].
  - Net it still loses: −0.17R [−0.28, −0.04].
- **Difference in net mean R per trade:**
  - The bot is about 0.27R better than kk2 primary and about 0.13R better than kk2 graded.
  - The bot's CI is wide (n = 498, about 0.09 trades per pair-week), so the bot–graded gap is not clearly significant.
- **The bot's gross edge is fragile:**
  - With 1-pip trade-through fills, gross falls to +0.19 [−0.09, +0.52] and net to −0.16R.
  - Without its two best pairs (EURCHF, GBPAUD; a post-hoc check, not a selection), gross is +0.14 [−0.09, +0.38] and net −0.18.
  - By year, net is +0.26 in 2023, −0.15 in 2024, −0.33 in 2025 and +0.07 in 2026.
  - TEST half (after 2025-12-02) net is +0.05, CI [−0.77, +1.25], with only 50-odd trades.
- **Kevin's Telegram trades.**
  - TEST coverage, HAD_IT vs flipped:
    - Bot: 7/122 vs 2 → +5 [0, +11].
    - kk2 primary: 19/122 vs 2 → +17 [+9, +26].
    - kk2 graded: 38/122 vs 8 → +30 [+18, +42].
  - On TRAIN none of the three is clearly above chance (+2, −3, +7).
  - So kk2 is closer to *what Kevin trades*, and the bot is closer to *breaking even*. Neither is both.
- **The two engines rarely take the same trade.**
  - 13% of bot trades have a kk2-primary trade on the same pair and direction within 1 day; 23% have a kk2-graded one.
  - Going the other way, 4% of kk2-primary trades and 3% of kk2-graded trades have a bot trade.
  - They are largely different systems.

Plain answer: **if one had to run one of them, the old bot loses least, by roughly 0.1-0.3R per trade. But it does not make money after realistic costs, and its gross edge depends on touch fills and a few pairs.** Neither should be traded live for profit on this evidence.

## Setup (identical for both)

- **Data.** cTrader bid M15, 27 symbols (26 FX + XAUUSD), 2022-12-01 to 2026-12-04.
  - The bot gets H1 built from the same M15 with kk2's `m15_to_h1`. That equals the cTrader H1 it was built on.
- **(A) Old bot.**
  - Source: clean worktree of `origin/claude-kevin-king` @ 8ae1cd0, imported read-only. Nothing in slk/ was changed.
  - Configured as `slk/live.py` configures the owner's live run: `live.build_cfg({})` (settings defaults) + `kk_paper.entry_config`. The live workflow sets `KK_PAPER_SIGNALS=1`.
    - Stories D, W and M. M/W-conflict and ERL-taken stories are NO_TRADE.
    - D stories use ranked H4/H2 level selection: continuation + QMR + linked-rejection entries.
    - Structural stop with no max-stop cap.
    - 2-hour paper orders.
    - Single target at 3R, held 60 entry-TF bars, then closed at market.
  - The only substitution: the bot's own H1 limit-fill walk (`slk.entry._walk`) is replaced, in this process only, by the same walk on M15 with the shared fill rule. The bot therefore chooses its next order exactly as it would.
  - No DB, no Telegram, no broker.
  - Look-ahead check: on 4 pairs × 4 data cuts, every order created before the cut is identical with and without the later data (`bot_lookahead.json`).
- **(B) kk2.**
  - `kk2_primary` = `TAUGHT`: 4H+2H entries, story target, M15 execution.
  - `kk2_graded` = `TAUGHT` + `gate_mode="grade", min_align_score=2`. This is FORENSICS F2g.
  - Engine runs are the cached `m15_eval.run_config` runs. Parameters are unchanged.
- **Execution (both).**
  - Limit fills on touch. The variant needs 1 pip of trade-through.
  - A fill bar that opens beyond the stop cancels the order.
  - Fill price is the better of the limit and the bar open.
  - Stop-first when stop and target share an M15 bar, fill bar included.
  - A stop that gaps fills at the bar open.
- **Costs (both).**
  - Spread: USD majors 1.0 pip; GBP crosses (GBPJPY/AUD/CAD/CHF/NZD) and EURNZD 3.0; other crosses, incl. EURGBP, 2.0; XAUUSD $0.30.
  - Slippage: 0.5 pip on stop exits.
- **Bot exit variants.**
  - `bot_native` is the live paper rule: 3R + 60-bar timeout.
  - `bot_plain` is 3R with no timeout.
  - `bot_story` uses the story target (the bot backtest's TP2).
  - The live bot has no partials, BE or trailing, so native is already single-target.
- **Statistics.**
  - 95% CIs are bootstrap by calendar month.
  - Random-time control: 50 draws per trade at a random whole-hour M15 open within ±30 days. Same pair, stop distance, RR and exit rule (incl. the timeout for `bot_native`), random direction.
  - Coverage uses the compare.py HAD_IT rule, with the TRAIN/TEST cut at 2025-12-02 09:20 UTC, over every order each engine placed.

## Results

| run | trades | per pair-week | win | gross R [95% CI month] | net R [95% CI month] | PF net | max DD net R | total net R | random-time control (gross) | engine - control [CI] | stop pips med | RR med |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bot_native | 498 | 0.088 | 27.7% | +0.307 [+0.030, +0.613] | -0.045 [-0.333, +0.282] | 0.96 | 95.9 | -22.3 | -0.041 | +0.348 [+0.084, +0.648] | 11.1 | 3.0 |
| bot_plain | 498 | 0.088 | 26.9% | +0.296 [+0.018, +0.604] | -0.056 [-0.345, +0.272] | 0.95 | 100.6 | -27.8 | -0.045 | +0.340 [+0.073, +0.646] | 11.1 | 3.0 |
| bot_story | 498 | 0.088 | 16.3% | +0.015 [-0.294, +0.353] | -0.346 [-0.658, +0.000] | 0.71 | 207.1 | -172.4 | -0.056 | +0.071 [-0.232, +0.408] | 11.1 | 7.8 |
| bot_native_through | 463 | 0.082 | 24.6% | +0.190 [-0.090, +0.521] | -0.163 [-0.457, +0.180] | 0.85 | 145.3 | -75.5 | - | - | 11.8 | 3.0 |
| kk2_primary | 1801 | 0.319 | 11.6% | -0.067 [-0.214, +0.084] | -0.310 [-0.460, -0.156] | 0.72 | 590.2 | -558.2 | -0.108 | +0.041 [-0.107, +0.191] | 11.1 | 7.9 |
| kk2_primary_through | 1759 | 0.312 | 10.7% | -0.149 [-0.298, +0.010] | -0.394 [-0.544, -0.233] | 0.65 | 717.0 | -693.7 | - | - | 11.0 | 7.9 |
| kk2_graded | 4402 | 0.780 | 12.9% | +0.070 [-0.040, +0.205] | -0.172 [-0.282, -0.037] | 0.84 | 911.9 | -757.5 | -0.117 | +0.187 [+0.083, +0.307] | 11.2 | 7.4 |
| kk2_graded_through | 4302 | 0.762 | 12.0% | +0.006 [-0.111, +0.149] | -0.239 [-0.356, -0.097] | 0.79 | 1187.7 | -1026.6 | - | - | 11.1 | 7.4 |

| run | FX only net R | TRAIN net R | TEST net R |
|---|---|---|---|
| bot_native | -0.023 [-0.328, +0.326] | -0.068 [-0.352, +0.233] | +0.048 [-0.773, +1.250] |
| bot_plain | -0.034 [-0.341, +0.317] | -0.079 [-0.365, +0.224] | +0.037 [-0.788, +1.242] |
| bot_story | -0.330 [-0.656, +0.034] | -0.349 [-0.685, +0.017] | -0.336 [-1.137, +0.795] |
| bot_native_through | -0.145 [-0.462, +0.217] | -0.215 [-0.513, +0.107] | +0.048 [-0.828, +1.308] |
| kk2_primary | -0.327 [-0.487, -0.167] | -0.284 [-0.434, -0.121] | -0.378 [-0.746, +0.005] |
| kk2_primary_through | -0.410 [-0.571, -0.243] | -0.364 [-0.531, -0.182] | -0.476 [-0.831, -0.088] |
| kk2_graded | -0.187 [-0.305, -0.043] | -0.097 [-0.218, +0.044] | -0.368 [-0.580, -0.124] |
| kk2_graded_through | -0.254 [-0.378, -0.106] | -0.162 [-0.285, -0.020] | -0.439 [-0.668, -0.183] |

Net R by year: mean (n, total)

| run | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| bot_native | -0.30 (5, -1) | +0.26 (130, +34) | -0.15 (162, -24) | -0.33 (113, -37) | +0.07 (88, +6) |
| bot_plain | -0.30 (5, -1) | +0.26 (130, +34) | -0.16 (162, -27) | -0.35 (113, -39) | +0.06 (88, +5) |
| bot_story | -0.14 (5, -1) | -0.18 (130, -23) | -0.27 (162, -44) | -0.69 (113, -78) | -0.30 (88, -27) |
| bot_native_through | -0.30 (5, -1) | +0.23 (122, +28) | -0.43 (146, -63) | -0.43 (109, -47) | +0.11 (81, +9) |
| kk2_primary | - | -0.21 (354, -73) | -0.32 (510, -161) | -0.37 (482, -180) | -0.32 (455, -144) |
| kk2_primary_through | - | -0.28 (347, -98) | -0.36 (494, -179) | -0.48 (476, -229) | -0.42 (442, -187) |
| kk2_graded | +4.35 (6, +26) | -0.12 (968, -112) | -0.01 (1169, -18) | -0.25 (1160, -293) | -0.33 (1099, -362) |
| kk2_graded_through | +4.35 (6, +26) | -0.20 (948, -194) | -0.06 (1147, -72) | -0.32 (1129, -366) | -0.39 (1072, -420) |

Net R by pair: mean (n, total)

| pair | bot_native | kk2_primary | kk2_graded |
|---|---|---|---|
| AUDCAD | +0.17 (15, +3) | +0.17 (80, +14) | -0.07 (151, -10) |
| AUDCHF | -0.45 (22, -10) | -0.35 (69, -24) | -0.27 (163, -44) |
| AUDJPY | +0.19 (17, +3) | -0.33 (67, -22) | +0.12 (172, +21) |
| AUDUSD | -0.04 (21, -1) | -0.46 (100, -46) | -0.37 (197, -72) |
| CADCHF | -0.21 (27, -6) | -0.63 (80, -50) | -0.25 (199, -49) |
| CADJPY | -0.53 (12, -6) | -0.15 (70, -11) | +0.11 (142, +16) |
| CHFJPY | +0.22 (31, +7) | +1.08 (54, +59) | -0.10 (122, -13) |
| EURAUD | -0.87 (12, -10) | -1.21 (59, -72) | -0.95 (108, -102) |
| EURCAD | -0.23 (23, -5) | -0.69 (81, -56) | -0.40 (188, -75) |
| EURCHF | +2.04 (18, +37) | -0.68 (76, -52) | -0.24 (259, -62) |
| EURGBP | -0.22 (15, -3) | -0.51 (99, -50) | -0.32 (254, -82) |
| EURJPY | -0.06 (14, -1) | +0.15 (59, +9) | +0.31 (149, +47) |
| EURNZD | +0.14 (20, +3) | -1.37 (36, -49) | +0.91 (100, +91) |
| EURUSD | -0.59 (23, -13) | +0.45 (58, +26) | +0.02 (178, +4) |
| GBPAUD | +2.15 (12, +26) | -0.05 (46, -2) | -0.26 (108, -28) |
| GBPCAD | +0.39 (21, +8) | -0.95 (46, -44) | -0.74 (136, -101) |
| GBPCHF | -0.07 (14, -1) | -0.75 (68, -51) | -0.91 (181, -165) |
| GBPJPY | +0.17 (19, +3) | -0.18 (55, -10) | -0.38 (116, -44) |
| GBPNZD | -0.54 (16, -9) | -1.01 (39, -39) | -0.74 (102, -75) |
| GBPUSD | -0.63 (21, -13) | -0.48 (77, -37) | -0.20 (173, -35) |
| NZDCAD | -0.68 (13, -9) | -0.75 (77, -57) | -0.60 (190, -113) |
| NZDJPY | -0.11 (16, -2) | +0.16 (74, +12) | +0.15 (171, +26) |
| NZDUSD | -1.35 (9, -12) | +0.03 (76, +2) | -0.18 (173, -30) |
| USDCAD | +0.05 (22, +1) | -0.69 (72, -49) | +0.18 (179, +33) |
| USDCHF | +0.33 (24, +8) | +0.33 (70, +23) | +0.23 (201, +47) |
| USDJPY | -0.38 (20, -8) | +0.14 (53, +8) | +0.17 (134, +23) |
| XAUUSD | -0.55 (21, -11) | +0.18 (60, +11) | +0.23 (156, +36) |

Coverage of Kevin's FX Telegram trades (HAD_IT vs direction flipped; adj [95% CI])

| engine | orders placed | TRAIN | TEST |
|---|---|---|---|
| bot | 3057 | 7/121 vs 5 -> +2 [-4, +9] | 7/122 vs 2 -> +5 [+0, +11] |
| kk2_primary | 6697 | 3/121 vs 6 -> -3 [-9, +3] | 19/122 vs 2 -> +17 [+9, +26] |
| kk2_graded | 18350 | 20/121 vs 13 -> +7 [-3, +17] | 38/122 vs 8 -> +30 [+18, +42] |

Overlap (filled trades, same pair + direction, entries within 1 day)

| | n | matched | share |
|---|---|---|---|
| bot_native in kk2_primary | 498 | 65 | 13.1% |
| kk2_primary in bot_native | 1801 | 78 | 4.3% |
| bot_native in kk2_graded | 498 | 115 | 23.1% |
| kk2_graded in bot_native | 4402 | 143 | 3.2% |

Post-hoc breakdown of `bot_native`, not used for any selection:
- H4 entries: 256 trades, net +0.34. H2 entries: 242 trades, net −0.45.
- Continuation: 286 trades, net +0.17. QMR: 212 trades, net −0.33.
- Mean cost: 0.35R per trade.

Choosing any of these slices after seeing them would be tuning, so no recommendation is drawn from them.
