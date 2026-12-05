Check: with-trend trades in the counter-trend run == default run: True (1354 vs 1354 trades).
- WT: 27 of 1354 closed trades are phantom +1.00R 'stops' (bar opened beyond the stop, order still filled at the open, then booked at the stop price) = +27.0 R of +109.2 R total.
- CT: 26 of 1851 closed trades are phantom +1.00R 'stops' (bar opened beyond the stop, order still filled at the open, then booked at the stop price) = +26.0 R of -53.8 R total.

**Implementation defect found by this evaluation.** In `Engine._manage`, a pending limit whose bar opens already beyond the stop (gap through entry AND stop) is filled at the open and `_exit_check(same_bar=True)` then books a 'stop' at the stop price, which lies on the profitable side of the fill: exactly +1.00R. Fix is a param (`cancel_gap_beyond_stop`, default False = legacy so earlier reports stay reproducible); everything below uses the corrected run.

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| WT AS THE ENGINE IS TODAY (legacy gap handling) | 1354 | 14.5% | +0.081 | [-0.081, +0.246] | [-0.107, +0.305] | +109.2 | 1.09 | 106.1 | 12.4% |
| WT corrected (cancel_gap_beyond_stop=True; PRIMARY below) | 1341 | 12.5% | +0.040 | [-0.118, +0.216] | [-0.147, +0.265] | +53.6 | 1.05 | 112.1 | 12.5% |
| CT AS THE ENGINE IS TODAY (legacy gap handling) | 1851 | 14.4% | -0.029 | [-0.149, +0.101] | [-0.170, +0.112] | -53.8 | 0.97 | 134.7 | 13.7% |
| CT corrected (cancel_gap_beyond_stop=True; PRIMARY below) | 1834 | 13.2% | -0.046 | [-0.167, +0.080] | [-0.191, +0.096] | -83.7 | 0.95 | 162.5 | 13.7% |

## 1. Headline (gross R, touch-fill, same-bar stop-first)


### WT ladder: default WD4 engine, with-trend

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| ALL | 1341 | 12.5% | +0.040 | [-0.118, +0.216] | [-0.147, +0.265] | +53.6 | 1.05 | 112.1 | 12.5% |

By year of entry:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| 2023 | 295 | 15.6% | +0.130 | [-0.200, +0.507] | [-0.190, +0.430] | +38.3 | 1.15 | 33.1 | 12.9% |
| 2024 | 389 | 13.1% | +0.033 | [-0.249, +0.343] | [-0.266, +0.397] | +12.9 | 1.04 | 46.4 | 12.6% |
| 2025 | 372 | 10.8% | -0.009 | [-0.335, +0.331] | [-0.230, +0.232] | -3.4 | 0.99 | 72.7 | 11.8% |
| 2026 | 285 | 10.9% | +0.020 | [-0.346, +0.460] | [-0.519, +0.825] | +5.8 | 1.02 | 112.1 | 12.7% |

By pair (CI over trades only):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| AUDCAD | 54 | 5.6% | -0.684 | [-1.000, -0.284] | - | -36.9 | 0.28 | 36.9 | 14.0% |
| AUDCHF | 39 | 15.4% | +0.066 | [-0.749, +1.057] | - | +2.6 | 1.07 | 16.6 | 12.7% |
| AUDJPY | 59 | 11.9% | +0.094 | [-0.662, +1.203] | - | +5.5 | 1.11 | 26.0 | 12.9% |
| AUDUSD | 71 | 16.9% | +0.609 | [-0.255, +1.670] | - | +43.2 | 1.73 | 15.0 | 12.6% |
| CADCHF | 56 | 10.7% | -0.355 | [-0.811, +0.189] | - | -19.9 | 0.60 | 26.9 | 13.4% |
| CADJPY | 53 | 28.3% | +0.954 | [+0.123, +1.951] | - | +50.5 | 2.32 | 11.0 | 11.7% |
| CHFJPY | 41 | 19.5% | +0.557 | [-0.389, +1.678] | - | +22.8 | 1.69 | 8.0 | 12.7% |
| EURAUD | 64 | 7.8% | -0.300 | [-0.854, +0.385] | - | -19.2 | 0.67 | 28.5 | 12.0% |
| EURCAD | 55 | 10.9% | -0.245 | [-0.801, +0.399] | - | -13.5 | 0.73 | 26.3 | 13.5% |
| EURCHF | 56 | 14.3% | -0.297 | [-0.816, +0.299] | - | -16.6 | 0.69 | 23.2 | 13.3% |
| EURGBP | 59 | 11.9% | -0.281 | [-0.828, +0.401] | - | -16.6 | 0.71 | 16.7 | 13.4% |
| EURJPY | 42 | 11.9% | -0.181 | [-0.784, +0.677] | - | -7.6 | 0.79 | 14.4 | 11.7% |
| EURNZD | 36 | 2.8% | -0.690 | [-1.000, -0.071] | - | -24.9 | 0.29 | 26.0 | 11.9% |
| EURUSD | 43 | 23.3% | +0.877 | [-0.124, +2.019] | - | +37.7 | 2.14 | 12.0 | 13.2% |
| GBPAUD | 37 | 21.6% | +1.273 | [-0.188, +3.014] | - | +47.1 | 2.62 | 13.0 | 11.6% |
| GBPCAD | 51 | 13.7% | +0.090 | [-0.639, +0.983] | - | +4.6 | 1.10 | 15.8 | 11.5% |
| GBPCHF | 57 | 5.3% | -0.710 | [-1.000, -0.366] | - | -40.5 | 0.25 | 43.0 | 12.1% |
| GBPJPY | 50 | 12.0% | +0.221 | [-0.693, +1.441] | - | +11.1 | 1.25 | 22.3 | 10.6% |
| GBPNZD | 48 | 14.6% | +1.023 | [-0.425, +2.802] | - | +49.1 | 2.20 | 11.0 | 11.6% |
| GBPUSD | 61 | 9.8% | -0.257 | [-0.776, +0.401] | - | -15.7 | 0.71 | 27.6 | 12.1% |
| NZDCAD | 71 | 15.5% | +0.123 | [-0.483, +0.820] | - | +8.7 | 1.14 | 33.6 | 14.2% |
| NZDJPY | 52 | 9.6% | +0.305 | [-0.747, +1.596] | - | +15.8 | 1.33 | 21.3 | 11.6% |
| NZDUSD | 46 | 10.9% | -0.170 | [-0.830, +0.591] | - | -7.8 | 0.81 | 20.0 | 13.2% |
| USDCAD | 47 | 6.4% | -0.195 | [-1.000, +1.044] | - | -9.2 | 0.79 | 28.2 | 12.1% |
| USDCHF | 45 | 11.1% | +0.141 | [-0.747, +1.277] | - | +6.3 | 1.16 | 21.0 | 12.5% |
| USDJPY | 48 | 6.2% | -0.486 | [-1.000, +0.185] | - | -23.3 | 0.48 | 24.3 | 11.1% |

By calendar month (clusters): 47 months with trades, 21 positive (45%), monthly total R mean +1.14, sd 20.34, best +90.5 (2026-01), worst -27.0 (2024-01).

Total R by year x month (entry month):

| year | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2023 | -1.0 | -7.8 | -13.6 | +26.0 | +6.1 | -10.3 | -10.7 | +24.6 | +14.9 | +6.2 | +10.0 | -6.1 |
| 2024 | -27.0 | +2.8 | +8.0 | -10.4 | -11.3 | -3.1 | +52.4 | +3.4 | -8.4 | -11.1 | +23.6 | -6.0 |
| 2025 | -12.3 | -17.0 | -13.8 | -2.8 | -7.6 | +9.5 | +7.7 | +24.3 | +1.5 | +4.2 | -10.8 | +13.7 |
| 2026 | +90.5 | -2.5 | -12.3 | +16.0 | -22.6 | -20.1 | -16.3 | -24.4 | +4.4 | -11.9 | +4.9 |  |


Concentration: top-10 winning trades = +212.0 R of total +53.6 R; mean R excluding the top 10 = -0.119.

### CT ladder: counter-trend ladder (gate_mode=counter_trend, ladder=CT)

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| ALL | 1834 | 13.2% | -0.046 | [-0.167, +0.080] | [-0.191, +0.096] | -83.7 | 0.95 | 162.5 | 13.7% |

By year of entry:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| 2022 | 20 | 25.0% | +0.699 | [-0.535, +2.161] | [+0.699, +0.699] | +14.0 | 1.93 | 8.3 | 13.0% |
| 2023 | 478 | 12.6% | -0.121 | [-0.339, +0.111] | [-0.357, +0.131] | -57.7 | 0.86 | 92.4 | 13.7% |
| 2024 | 446 | 13.7% | +0.029 | [-0.235, +0.312] | [-0.192, +0.265] | +12.8 | 1.03 | 75.1 | 13.9% |
| 2025 | 526 | 11.4% | -0.154 | [-0.368, +0.070] | [-0.430, +0.124] | -80.9 | 0.83 | 93.9 | 13.5% |
| 2026 | 364 | 15.4% | +0.077 | [-0.217, +0.376] | [-0.288, +0.428] | +28.1 | 1.09 | 92.2 | 13.8% |

By pair (CI over trades only):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| AUDCAD | 60 | 10.0% | -0.320 | [-0.815, +0.289] | - | -19.2 | 0.65 | 19.2 | 14.9% |
| AUDCHF | 73 | 6.8% | -0.542 | [-0.892, -0.107] | - | -39.5 | 0.42 | 39.5 | 14.3% |
| AUDJPY | 78 | 9.0% | -0.429 | [-0.858, +0.084] | - | -33.5 | 0.55 | 33.5 | 12.6% |
| AUDUSD | 83 | 8.4% | -0.338 | [-0.798, +0.197] | - | -28.0 | 0.63 | 32.7 | 13.8% |
| CADCHF | 64 | 18.8% | +0.266 | [-0.440, +1.017] | - | +17.0 | 1.31 | 13.3 | 15.1% |
| CADJPY | 71 | 9.9% | -0.297 | [-0.788, +0.384] | - | -21.1 | 0.67 | 40.7 | 13.2% |
| CHFJPY | 55 | 27.3% | +1.102 | [+0.173, +2.118] | - | +60.6 | 2.52 | 8.0 | 12.9% |
| EURAUD | 63 | 4.8% | -0.771 | [-1.000, -0.467] | - | -48.6 | 0.19 | 48.6 | 14.4% |
| EURCAD | 87 | 11.5% | -0.182 | [-0.656, +0.348] | - | -15.8 | 0.79 | 25.4 | 13.7% |
| EURCHF | 99 | 13.1% | -0.124 | [-0.556, +0.374] | - | -12.2 | 0.86 | 35.2 | 15.6% |
| EURGBP | 71 | 26.8% | +0.748 | [+0.052, +1.562] | - | +53.1 | 2.02 | 10.0 | 15.7% |
| EURJPY | 54 | 9.3% | -0.308 | [-0.832, +0.343] | - | -16.7 | 0.66 | 25.8 | 13.1% |
| EURNZD | 49 | 4.1% | -0.635 | [-1.000, +0.054] | - | -31.1 | 0.34 | 33.0 | 11.8% |
| EURUSD | 92 | 17.4% | +0.294 | [-0.285, +0.939] | - | +27.1 | 1.35 | 19.7 | 14.0% |
| GBPAUD | 43 | 9.3% | -0.254 | [-0.894, +0.616] | - | -10.9 | 0.72 | 20.4 | 13.2% |
| GBPCAD | 67 | 6.0% | -0.458 | [-0.914, +0.118] | - | -30.7 | 0.52 | 46.0 | 13.4% |
| GBPCHF | 85 | 11.8% | +0.112 | [-0.553, +0.927] | - | +9.5 | 1.13 | 20.5 | 13.1% |
| GBPJPY | 59 | 15.3% | +0.201 | [-0.502, +0.999] | - | +11.9 | 1.24 | 27.7 | 13.2% |
| GBPNZD | 69 | 13.0% | -0.154 | [-0.665, +0.426] | - | -10.6 | 0.82 | 31.1 | 12.3% |
| GBPUSD | 74 | 10.8% | -0.174 | [-0.705, +0.466] | - | -12.9 | 0.80 | 33.0 | 13.4% |
| NZDCAD | 77 | 13.0% | -0.027 | [-0.620, +0.692] | - | -2.0 | 0.97 | 21.1 | 13.4% |
| NZDJPY | 72 | 13.9% | +0.139 | [-0.523, +0.964] | - | +10.0 | 1.16 | 23.8 | 13.4% |
| NZDUSD | 65 | 29.2% | +1.254 | [+0.285, +2.359] | - | +81.5 | 2.77 | 10.0 | 14.1% |
| USDCAD | 63 | 20.6% | +0.202 | [-0.353, +0.836] | - | +12.7 | 1.25 | 21.5 | 15.2% |
| USDCHF | 88 | 11.4% | -0.133 | [-0.653, +0.473] | - | -11.7 | 0.85 | 21.5 | 13.5% |
| USDJPY | 73 | 12.3% | -0.309 | [-0.779, +0.224] | - | -22.5 | 0.67 | 35.3 | 12.2% |

By calendar month (clusters): 48 months with trades, 19 positive (40%), monthly total R mean -1.74, sd 19.39, best +44.3 (2024-11), worst -40.8 (2025-08).

Total R by year x month (entry month):

| year | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2022 |  |  |  |  |  |  |  |  |  |  |  | +14.0 |
| 2023 | -11.9 | -20.0 | +9.8 | -26.0 | -2.5 | -32.1 | +35.3 | -11.4 | +4.5 | -7.5 | +3.5 | +0.5 |
| 2024 | -4.5 | -10.1 | -9.3 | -11.6 | +19.7 | -1.7 | +8.5 | -5.1 | -10.5 | -13.5 | +44.3 | +6.6 |
| 2025 | -16.3 | +16.3 | -7.8 | -19.9 | -11.6 | -13.6 | +43.3 | -40.8 | -7.5 | -8.8 | +16.2 | -30.4 |
| 2026 | +30.8 | +14.9 | +9.7 | -10.5 | -17.7 | +13.0 | -11.1 | -12.2 | -29.3 | +39.0 | +1.5 |  |


Concentration: top-10 winning trades = +169.4 R of total -83.7 R; mean R excluding the top 10 = -0.139.

WT+CT union (not pooled elsewhere):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| WT+CT | 3175 | 12.9% | -0.009 | [-0.111, +0.096] | [-0.122, +0.121] | -30.1 | 0.99 | 190.6 | 13.2% |

## 2. Measurement bounds: same-bar ambiguity, fill rule, costs

Same-bar ambiguity (stop AND target both inside the exit bar) and trades whose whole life is the fill bar:

| ladder | closed trades | ambiguous exit bar | exit in the fill bar | target-exits |
|---|---|---|---|---|
| WT | 1341 | 2 (0.15%) | 374 (27.9%) | 12.5% |
| CT | 1834 | 12 (0.65%) | 570 (31.1%) | 13.2% |

Second ambiguity: a limit that fills in the same bar whose range also reaches the target is booked as a target win (the target may have been tagged BEFORE the touch; the engine only cancels when T1 was tagged in an earlier bar):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| WT as simulated | 1341 | 12.5% | +0.040 | [-0.118, +0.216] | [-0.147, +0.265] | +53.6 | 1.05 | 112.1 | 12.5% |
| WT 8 target exits inside the FILL bar set to 0R (target may have been tagged before the limit filled) | 1341 | 11.9% | +0.011 | [-0.147, +0.185] | [-0.178, +0.237] | +14.9 | 1.01 | 116.0 | 12.5% |
| CT as simulated | 1834 | 13.2% | -0.046 | [-0.167, +0.080] | [-0.191, +0.096] | -83.7 | 0.95 | 162.5 | 13.7% |
| CT 18 target exits inside the FILL bar set to 0R (target may have been tagged before the limit filled) | 1834 | 12.2% | -0.100 | [-0.221, +0.022] | [-0.236, +0.038] | -183.0 | 0.89 | 261.8 | 13.7% |

Full engine re-run with `same_bar_priority` stop vs target (daily-limit feedback included, so n can differ):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| WT stop-first (pessimistic) | 1341 | 12.5% | +0.040 | [-0.118, +0.216] | [-0.147, +0.265] | +53.6 | 1.05 | 112.1 | 12.5% |
| WT target-first (optimistic) | 1341 | 12.7% | +0.048 | [-0.109, +0.223] | [-0.137, +0.276] | +64.2 | 1.05 | 112.1 | 12.5% |
| CT stop-first (pessimistic) | 1834 | 13.2% | -0.046 | [-0.167, +0.080] | [-0.191, +0.096] | -83.7 | 0.95 | 162.5 | 13.7% |
| CT target-first (optimistic) | 1834 | 13.8% | -0.006 | [-0.128, +0.123] | [-0.148, +0.135] | -10.4 | 0.99 | 99.8 | 13.7% |

Fill rule. Engine rule: a pending limit fills when the bar's low (long) / high (short) is `<=` / `>=` the entry price, i.e. a TOUCH fills it; fill price = min(limit, bar open) for longs. Test: require price to trade through the limit by 0.1 pip (1 price point) or 1 pip. (`Params.fill_through_pips`; default 0 = unchanged behaviour.) Stop-first throughout:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| WT fill: touch (<=) = engine default | 1341 | 12.5% | +0.040 | [-0.118, +0.216] | [-0.147, +0.265] | +53.6 | 1.05 | 112.1 | 12.5% |
| CT fill: touch (<=) = engine default | 1834 | 13.2% | -0.046 | [-0.167, +0.080] | [-0.191, +0.096] | -83.7 | 0.95 | 162.5 | 13.7% |
| WT fill: must trade >=0.1 pip beyond | 1339 | 12.3% | +0.030 | [-0.144, +0.202] | [-0.161, +0.255] | +39.8 | 1.03 | 112.1 | 12.5% |
| CT fill: must trade >=0.1 pip beyond | 1822 | 12.8% | -0.074 | [-0.194, +0.057] | [-0.211, +0.064] | -135.1 | 0.92 | 214.0 | 13.7% |
| WT fill: must trade >=1.0 pip beyond | 1315 | 11.3% | -0.076 | [-0.228, +0.082] | [-0.242, +0.115] | -100.3 | 0.92 | 118.0 | 12.4% |
| CT fill: must trade >=1.0 pip beyond | 1758 | 11.3% | -0.191 | [-0.306, -0.067] | [-0.316, -0.064] | -336.3 | 0.79 | 403.4 | 13.7% |

**Costs.** Spread by pair class (assumption): majors (EURUSD GBPUSD USDJPY USDCHF USDCAD AUDUSD NZDUSD EURGBP) 0.7 pip, wide crosses (GBPJPY GBPAUD GBPCAD GBPCHF GBPNZD EURNZD) 1.5, other crosses 1.0 (`mid`); flat 0.5 (`lo`) and 1.5 (`hi`) as brackets. Charged once per trade as spread/risk_pips in R. Slippage variant: +0.5 pip on every stop-type exit. Median stop length is the key: a 1-pip cost on a 6-pip stop is 0.17R.

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| WT gross | 1341 | 12.5% | +0.040 | [-0.118, +0.216] | [-0.147, +0.265] | +53.6 | 1.05 | 112.1 | 12.5% |
| WT spread lo 0.5 | 1341 | 12.5% | -0.039 | [-0.198, +0.135] | [-0.226, +0.187] | -52.7 | 0.96 | 126.2 | 12.5% |
| WT spread mid (by class) | 1341 | 12.5% | -0.117 | [-0.277, +0.058] | [-0.303, +0.115] | -156.8 | 0.89 | 190.0 | 12.5% |
| WT spread hi 1.5 | 1341 | 12.5% | -0.198 | [-0.361, -0.020] | [-0.388, +0.033] | -265.3 | 0.82 | 280.8 | 12.5% |
| WT mid + slippage 0.5 on stops | 1341 | 12.5% | -0.188 | [-0.352, -0.008] | [-0.380, +0.048] | -251.7 | 0.83 | 270.1 | 12.5% |
| CT gross | 1834 | 13.2% | -0.046 | [-0.167, +0.080] | [-0.191, +0.096] | -83.7 | 0.95 | 162.5 | 13.7% |
| CT spread lo 0.5 | 1834 | 13.2% | -0.121 | [-0.243, +0.005] | [-0.267, +0.020] | -222.6 | 0.87 | 298.5 | 13.7% |
| CT spread mid (by class) | 1834 | 13.2% | -0.195 | [-0.317, -0.069] | [-0.341, -0.054] | -356.9 | 0.81 | 430.1 | 13.7% |
| CT spread hi 1.5 | 1834 | 13.2% | -0.273 | [-0.395, -0.146] | [-0.419, -0.132] | -500.3 | 0.75 | 570.3 | 13.7% |
| CT mid + slippage 0.5 on stops | 1834 | 13.2% | -0.261 | [-0.384, -0.133] | [-0.410, -0.118] | -478.1 | 0.76 | 549.6 | 13.7% |

WT stop length pips (p10/25/50/75/90): [5.0, 5.0, 7.5, 11.5, 16.9]; mean spread cost in R (mid): 0.157.

CT stop length pips (p10/25/50/75/90): [5.0, 5.0, 6.9, 10.0, 13.0]; mean spread cost in R (mid): 0.149.

Bracket with costs:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| WT target-first + mid spread + slippage (best case with costs) | 1341 | 12.7% | -0.180 | [-0.342, +0.002] | [-0.373, +0.060] | -241.0 | 0.84 | 259.3 | 12.5% |
| WT stop-first + mid spread + slippage (worst case with costs) | 1341 | 12.5% | -0.188 | [-0.352, -0.008] | [-0.380, +0.048] | -251.7 | 0.83 | 270.1 | 12.5% |
| CT target-first + mid spread + slippage (best case with costs) | 1834 | 13.8% | -0.220 | [-0.345, -0.089] | [-0.366, -0.077] | -404.0 | 0.79 | 475.4 | 13.7% |
| CT stop-first + mid spread + slippage (worst case with costs) | 1834 | 13.2% | -0.261 | [-0.384, -0.133] | [-0.410, -0.118] | -478.1 | 0.76 | 549.6 | 13.7% |

## 3. Chance baseline (matched random controls)

For every engine trade: **random time control** = same pair, entry at the open of a random H1 bar within +-30 days of the engine entry, random direction, same stop distance (pips) and RR, K=100 draws per trade (tests whether the engine's *timing + direction* beat a coin with the same payoff geometry); a second set keeps the engine's direction but randomises the time. Controls use the same bar rules (stop-first for pessimistic, target-first for optimistic; gap stops fill at the open). Unresolved controls (neither level in 3000 bars) are dropped. Gross R; difference = engine R minus the control's R for the same trade; CI = month-cluster bootstrap of the paired difference.

| ladder | bar rule | n | engine win | random-time win | engine mean R | random-time mean R (random dir) | random-time mean R (engine dir) | engine - random [95% CI month-cluster] | engine - same-dir random [95% CI] |
|---|---|---|---|---|---|---|---|---|---|
| WT | stop-first | 1341 | 12.5% | 11.3% | +0.040 | -0.098 | +0.012 | +0.138 [-0.049, +0.357] | +0.028 [-0.151, +0.228] |
| WT | target-first | 1341 | 12.7% | 11.7% | +0.048 | -0.071 | +0.042 | +0.119 [-0.071, +0.343] | +0.005 [-0.177, +0.215] |
| CT | stop-first | 1834 | 13.2% | 12.4% | -0.046 | -0.100 | -0.093 | +0.055 [-0.090, +0.195] | +0.047 [-0.089, +0.178] |
| CT | target-first | 1834 | 13.8% | 12.9% | -0.006 | -0.067 | -0.059 | +0.061 [-0.082, +0.202] | +0.054 [-0.081, +0.184] |

(Random-time win rate is derived from the control mean R and RR: p = (R+1)/(RR+1), exact when stops fill at -1R. The engine columns are restricted to trades with a defined control.)

## 4. Where could the implementation be mis-measuring? (diagnostics, WT and CT separately)


### WT

- planned RR quantiles p10/25/50/75/90: [4.0, 4.9, 7.0, 11.3, 17.6]; share with RR>=5: 73%, RR>=8: 41%, RR>=12: 23%.
- stop length (pips) quantiles p10/25/50/75/90: [5.0, 5.0, 7.5, 11.5, 16.9]; share at the 5-pip floor: 26%.
- actual win 12.5% vs zero-edge win rate mean(1/(1+RR)) 12.5%; expected mean R at zero edge = 0, observed +0.040. Win rate needed for breakeven if every trade had the median RR (7.0): 12.5%.
- bars from fill bar to stop exit (0 = fill bar): stopped in the fill bar 27.3% of ALL trades, within 1 bar 46.7%, within 3 bars 60.9%; median stop life 1 bars. Random-time control (same stop pips, same RR): exits within the first bar 34.0%, within 1 bar 48.3%, within 3 bars 63.0% (almost all stops at RR>=3.5).
- stop length in H1 ATR14 units: quantiles [0.33, 0.46, 0.62, 0.85, 1.14]; win/mean R by stop-in-ATR tercile:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| stop/ATR tight (0.01-0.51) | 447 | 11.0% | +0.064 | [-0.239, +0.382] | [-0.261, +0.403] | +28.5 | 1.07 | 57.0 | 10.6% |
| stop/ATR mid (0.51-0.76) | 447 | 11.4% | -0.089 | [-0.336, +0.193] | [-0.360, +0.220] | -39.6 | 0.90 | 60.8 | 12.9% |
| stop/ATR wide (0.76-3.73) | 447 | 15.2% | +0.145 | [-0.146, +0.471] | [-0.133, +0.479] | +64.6 | 1.17 | 52.5 | 14.0% |

By stop length in pips:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| 5 (floor) | 345 | 11.6% | -0.046 | [-0.359, +0.317] | [-0.378, +0.332] | -16.0 | 0.95 | 50.4 | 11.4% |
| 5-8 | 386 | 11.9% | -0.007 | [-0.295, +0.282] | [-0.305, +0.306] | -2.7 | 0.99 | 52.6 | 12.3% |
| 8-12 | 301 | 16.3% | +0.287 | [-0.074, +0.708] | [-0.154, +0.831] | +86.4 | 1.34 | 39.1 | 13.0% |
| >12 | 309 | 10.7% | -0.046 | [-0.387, +0.341] | [-0.410, +0.348] | -14.1 | 0.95 | 87.7 | 13.4% |

By planned RR:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| 3.5-5 | 357 | 17.6% | -0.095 | [-0.299, +0.116] | [-0.298, +0.128] | -33.8 | 0.89 | 63.6 | 19.2% |
| 5-8 | 430 | 12.8% | -0.083 | [-0.299, +0.158] | [-0.307, +0.160] | -35.6 | 0.91 | 84.4 | 13.8% |
| 8-12 | 249 | 13.3% | +0.430 | [-0.015, +0.913] | [+0.055, +0.826] | +107.1 | 1.50 | 25.0 | 9.3% |
| >12 | 305 | 5.6% | +0.052 | [-0.417, +0.585] | [-0.490, +0.677] | +15.9 | 1.05 | 74.3 | 5.3% |

Entry timing. `signal` = entry-TF close at which the order was placed (storyline already CONFIRMED = B-TF rejection closed and lower-TF breakout closed; the engine cannot enter before that). HTF candle = next-higher TF of the entry TF (4H for 1H entries, D for 4H entries); B candle = the storyline's build TF candle (M/W/D) that contains the signal:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| filled inside the same HTF candle as the signal (HTF not yet closed) = True | 508 | 11.6% | -0.028 | [-0.285, +0.248] | [-0.339, +0.362] | -14.4 | 0.97 | 69.2 | 12.3% |
| filled inside the same HTF candle as the signal (HTF not yet closed) = False | 833 | 13.1% | +0.082 | [-0.124, +0.301] | [-0.114, +0.296] | +67.9 | 1.09 | 82.0 | 12.6% |
| filled inside the same B-TF candle as the signal = True | 1236 | 12.3% | +0.014 | [-0.155, +0.197] | [-0.169, +0.237] | +17.3 | 1.02 | 111.1 | 12.5% |
| filled inside the same B-TF candle as the signal = False | 105 | 15.2% | +0.345 | [-0.315, +1.138] | [-0.426, +1.256] | +36.3 | 1.41 | 25.8 | 12.1% |

Hours from signal to fill: median 0, p10/p90 0/9; filled within 1 bar of the signal: 66%.

Trades taken into key levels of the opposite role that lie between entry and target (levels known at order time; state FRESH/FLIPPED_FRESH per spec/02; the engine only uses these for the target and as a grade bonus, never to block):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| fresh D/W/M opposing level within 1R of entry : YES | 126 | 12.7% | -0.101 | [-0.568, +0.465] | [-0.574, +0.448] | -12.7 | 0.89 | 29.1 | 12.2% |
| fresh D/W/M opposing level within 1R of entry : no | 1215 | 12.5% | +0.055 | [-0.119, +0.249] | [-0.139, +0.289] | +66.3 | 1.06 | 95.9 | 12.5% |
| fresh D/W/M opposing level within 3R : YES | 371 | 11.9% | -0.138 | [-0.399, +0.144] | [-0.398, +0.135] | -51.1 | 0.85 | 56.3 | 12.7% |
| fresh D/W/M opposing level within 3R : no | 970 | 12.8% | +0.108 | [-0.090, +0.319] | [-0.125, +0.384] | +104.7 | 1.12 | 69.9 | 12.4% |
| any (any-state) D/W/M opposing level within 1R : YES | 430 | 13.0% | -0.055 | [-0.310, +0.209] | [-0.295, +0.212] | -23.4 | 0.94 | 50.7 | 12.6% |
| any (any-state) D/W/M opposing level within 1R : no | 911 | 12.3% | +0.085 | [-0.126, +0.307] | [-0.161, +0.385] | +77.0 | 1.10 | 86.5 | 12.4% |
| fresh 4H opposing level within 1R : YES | 356 | 11.5% | -0.043 | [-0.344, +0.297] | [-0.378, +0.391] | -15.5 | 0.95 | 72.7 | 12.6% |
| fresh 4H opposing level within 1R : no | 985 | 12.9% | +0.070 | [-0.117, +0.273] | [-0.129, +0.288] | +69.0 | 1.08 | 69.1 | 12.5% |
| fresh 4H opposing level within 3R : YES | 751 | 11.5% | -0.081 | [-0.282, +0.137] | [-0.277, +0.161] | -60.9 | 0.91 | 104.2 | 12.6% |
| fresh 4H opposing level within 3R : no | 590 | 13.9% | +0.194 | [-0.080, +0.477] | [-0.075, +0.495] | +114.5 | 1.22 | 45.9 | 12.3% |

Grade and flags (win = target hit, mean R gross, stop-first):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| grade A | 686 | 12.2% | +0.033 | [-0.200, +0.287] | [-0.195, +0.310] | +23.0 | 1.04 | 106.4 | 12.6% |
| grade A+ | 177 | 12.4% | -0.169 | [-0.500, +0.221] | [-0.569, +0.260] | -30.0 | 0.81 | 40.8 | 13.5% |
| grade B | 478 | 13.0% | +0.127 | [-0.160, +0.434] | [-0.150, +0.397] | +60.6 | 1.14 | 55.8 | 12.0% |

By numeric score (>=15 trades):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| score 1 | 22 | 13.6% | -0.147 | [-1.000, +0.897] | [-1.000, +0.723] | -3.2 | 0.83 | 8.0 | 10.8% |
| score 2 | 82 | 12.2% | +0.226 | [-0.550, +1.167] | [-0.517, +1.149] | +18.5 | 1.26 | 19.2 | 11.5% |
| score 3 | 177 | 10.2% | -0.108 | [-0.505, +0.311] | [-0.445, +0.277] | -19.0 | 0.88 | 36.9 | 11.8% |
| score 4 | 197 | 15.7% | +0.327 | [-0.153, +0.860] | [-0.131, +0.769] | +64.3 | 1.39 | 23.0 | 12.6% |
| score 5 | 238 | 8.0% | -0.185 | [-0.557, +0.236] | [-0.521, +0.244] | -44.0 | 0.80 | 81.2 | 12.6% |
| score 6 | 270 | 13.7% | +0.105 | [-0.252, +0.498] | [-0.216, +0.465] | +28.4 | 1.12 | 40.4 | 12.3% |
| score 7 | 178 | 15.7% | +0.216 | [-0.262, +0.749] | [-0.208, +0.710] | +38.5 | 1.25 | 26.3 | 12.8% |
| score 8 | 121 | 9.9% | -0.320 | [-0.710, +0.136] | [-0.683, +0.090] | -38.7 | 0.65 | 52.8 | 13.4% |
| score 9 | 45 | 11.1% | -0.224 | [-0.818, +0.492] | [-0.891, +0.581] | -10.1 | 0.75 | 17.6 | 13.4% |

Spearman rank correlation with trade R: score +0.014, grade -0.014 (n=1341; |rho| < 0.055 is noise).

Boolean flags (True vs False):

| flag | n True | win | mean R | n False | win | mean R | win diff | mean R diff |
|---|---|---|---|---|---|---|---|---|
| f_not_fresh | 513 | 11.7% | -0.116 | 828 | 13.0% | +0.137 | -1.3 pp | -0.252 (z=-1.5) |
| f_choch_first | 471 | 15.1% | +0.379 | 870 | 11.1% | -0.143 | +3.9 pp | +0.522 (z=+2.6) |
| f_same_period | 877 | 13.0% | +0.117 | 464 | 11.6% | -0.107 | +1.4 pp | +0.224 (z=+1.3) |
| f_sweep_before_break | 934 | 11.5% | -0.064 | 407 | 15.0% | +0.278 | -3.5 pp | -0.341 (z=-1.7) |
| f_overlap | 325 | 14.8% | +0.045 | 1016 | 11.8% | +0.038 | +3.0 pp | +0.007 (z=+0.0) |
| f_next_period | 449 | 11.6% | -0.125 | 892 | 13.0% | +0.123 | -1.4 pp | -0.248 (z=-1.4) |
| f_counter_monthly | 464 | 11.4% | +0.066 | 877 | 13.1% | +0.026 | -1.7 pp | +0.039 (z=+0.2) |
| f_inducement | 774 | 12.7% | +0.047 | 567 | 12.3% | +0.030 | +0.3 pp | +0.017 (z=+0.1) |
| f_entry_on_htf_kl | 686 | 14.9% | +0.175 | 655 | 10.1% | -0.101 | +4.8 pp | +0.276 (z=+1.6) |
| f_a_plus_alignment | 650 | 12.3% | -0.010 | 691 | 12.7% | +0.087 | -0.4 pp | -0.097 (z=-0.6) |

Storyline breakout timing (the 'next-day breakout' grade input; periods counted in the build-TF candles after the rejection):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| 3+ periods | 15 | 13.3% | +0.454 | [-1.000, +2.722] | [-1.000, +2.787] | +6.8 | 1.52 | 11.0 | 11.4% |
| next period (1-2) | 449 | 11.6% | -0.125 | [-0.371, +0.153] | [-0.412, +0.244] | -56.2 | 0.86 | 117.7 | 12.5% |
| same period | 877 | 13.0% | +0.117 | [-0.096, +0.345] | [-0.100, +0.343] | +103.0 | 1.13 | 79.6 | 12.5% |

By entry TF and build TF:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| entry 1H | 1143 | 13.2% | +0.081 | [-0.094, +0.277] | [-0.137, +0.338] | +92.1 | 1.09 | 98.5 | 12.7% |
| entry 4H | 198 | 8.6% | -0.195 | [-0.604, +0.289] | [-0.638, +0.341] | -38.5 | 0.79 | 68.4 | 11.2% |
| build D | 593 | 13.7% | +0.031 | [-0.196, +0.283] | [-0.202, +0.272] | +18.4 | 1.04 | 50.8 | 14.1% |
| build M | 145 | 8.3% | -0.086 | [-0.608, +0.529] | [-0.678, +0.611] | -12.4 | 0.91 | 46.8 | 10.1% |
| build W | 603 | 12.4% | +0.079 | [-0.167, +0.351] | [-0.224, +0.461] | +47.6 | 1.09 | 69.8 | 11.4% |

By story grade (HIGH = breakout within 1-2 periods, MEDIUM 3+, LOW same period):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| HIGH | 449 | 11.6% | -0.125 | [-0.371, +0.153] | [-0.412, +0.244] | -56.2 | 0.86 | 117.7 | 12.5% |
| LOW | 877 | 13.0% | +0.117 | [-0.096, +0.345] | [-0.100, +0.343] | +103.0 | 1.13 | 79.6 | 12.5% |
| MEDIUM | 15 | 13.3% | +0.454 | [-1.000, +2.722] | [-1.000, +2.787] | +6.8 | 1.52 | 11.0 | 11.4% |

### CT

- planned RR quantiles p10/25/50/75/90: [3.9, 4.6, 6.3, 9.1, 14.0]; share with RR>=5: 68%, RR>=8: 32%, RR>=12: 14%.
- stop length (pips) quantiles p10/25/50/75/90: [5.0, 5.0, 6.9, 10.0, 13.0]; share at the 5-pip floor: 29%.
- actual win 13.2% vs zero-edge win rate mean(1/(1+RR)) 13.7%; expected mean R at zero edge = 0, observed -0.046. Win rate needed for breakeven if every trade had the median RR (6.3): 13.8%.
- bars from fill bar to stop exit (0 = fill bar): stopped in the fill bar 30.1% of ALL trades, within 1 bar 48.6%, within 3 bars 63.3%; median stop life 1 bars. Random-time control (same stop pips, same RR): exits within the first bar 38.0%, within 1 bar 52.7%, within 3 bars 67.8% (almost all stops at RR>=3.5).
- stop length in H1 ATR14 units: quantiles [0.32, 0.42, 0.56, 0.74, 0.95]; win/mean R by stop-in-ATR tercile:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| stop/ATR tight (0.05-0.47) | 612 | 12.4% | +0.066 | [-0.171, +0.325] | [-0.201, +0.362] | +40.4 | 1.07 | 50.5 | 11.6% |
| stop/ATR mid (0.47-0.67) | 611 | 10.5% | -0.266 | [-0.451, -0.081] | [-0.439, -0.076] | -162.4 | 0.71 | 197.1 | 14.0% |
| stop/ATR wide (0.67-2.36) | 611 | 16.7% | +0.063 | [-0.137, +0.279] | [-0.160, +0.281] | +38.3 | 1.07 | 57.8 | 15.6% |

By stop length in pips:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| 5 (floor) | 532 | 14.3% | +0.102 | [-0.149, +0.369] | [-0.158, +0.370] | +54.5 | 1.12 | 56.7 | 12.8% |
| 5-8 | 585 | 11.3% | -0.140 | [-0.355, +0.095] | [-0.374, +0.118] | -81.7 | 0.85 | 92.7 | 13.6% |
| 8-12 | 460 | 14.3% | -0.013 | [-0.242, +0.240] | [-0.244, +0.228] | -6.2 | 0.98 | 76.9 | 14.2% |
| >12 | 257 | 13.2% | -0.196 | [-0.460, +0.083] | [-0.465, +0.100] | -50.3 | 0.78 | 72.7 | 15.0% |

By planned RR:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| 3.5-5 | 584 | 18.0% | -0.083 | [-0.247, +0.081] | [-0.233, +0.073] | -48.7 | 0.90 | 83.2 | 19.5% |
| 5-8 | 656 | 13.7% | -0.021 | [-0.204, +0.170] | [-0.254, +0.200] | -13.6 | 0.98 | 96.1 | 13.8% |
| 8-12 | 346 | 10.1% | +0.060 | [-0.276, +0.433] | [-0.281, +0.425] | +20.7 | 1.06 | 48.3 | 9.5% |
| >12 | 248 | 4.8% | -0.170 | [-0.598, +0.329] | [-0.636, +0.373] | -42.1 | 0.82 | 49.0 | 5.6% |

Entry timing. `signal` = entry-TF close at which the order was placed (storyline already CONFIRMED = B-TF rejection closed and lower-TF breakout closed; the engine cannot enter before that). HTF candle = next-higher TF of the entry TF (4H for 1H entries, D for 4H entries); B candle = the storyline's build TF candle (M/W/D) that contains the signal:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| filled inside the same HTF candle as the signal (HTF not yet closed) = True | 662 | 13.1% | -0.053 | [-0.248, +0.159] | [-0.263, +0.173] | -35.0 | 0.94 | 90.7 | 13.8% |
| filled inside the same HTF candle as the signal (HTF not yet closed) = False | 1172 | 13.2% | -0.042 | [-0.194, +0.116] | [-0.199, +0.111] | -48.7 | 0.95 | 87.8 | 13.7% |
| filled inside the same B-TF candle as the signal = True | 1639 | 13.0% | -0.069 | [-0.199, +0.062] | [-0.209, +0.078] | -113.3 | 0.92 | 189.2 | 13.8% |
| filled inside the same B-TF candle as the signal = False | 195 | 14.9% | +0.152 | [-0.271, +0.646] | [-0.296, +0.654] | +29.6 | 1.17 | 35.7 | 12.8% |

Hours from signal to fill: median 0, p10/p90 0/6; filled within 1 bar of the signal: 70%.

Trades taken into key levels of the opposite role that lie between entry and target (levels known at order time; state FRESH/FLIPPED_FRESH per spec/02; the engine only uses these for the target and as a grade bonus, never to block):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| fresh D/W/M opposing level within 1R of entry : YES | 139 | 15.1% | -0.053 | [-0.469, +0.435] | [-0.471, +0.451] | -7.3 | 0.94 | 23.9 | 14.0% |
| fresh D/W/M opposing level within 1R of entry : no | 1695 | 13.0% | -0.045 | [-0.172, +0.084] | [-0.185, +0.089] | -76.4 | 0.95 | 155.3 | 13.7% |
| fresh D/W/M opposing level within 3R : YES | 411 | 12.7% | -0.091 | [-0.342, +0.194] | [-0.360, +0.191] | -37.6 | 0.90 | 51.6 | 13.6% |
| fresh D/W/M opposing level within 3R : no | 1423 | 13.4% | -0.032 | [-0.172, +0.110] | [-0.187, +0.123] | -46.1 | 0.96 | 111.9 | 13.7% |
| any (any-state) D/W/M opposing level within 1R : YES | 492 | 13.2% | -0.092 | [-0.314, +0.148] | [-0.359, +0.179] | -45.0 | 0.90 | 77.9 | 14.0% |
| any (any-state) D/W/M opposing level within 1R : no | 1342 | 13.2% | -0.029 | [-0.171, +0.126] | [-0.174, +0.115] | -38.6 | 0.97 | 98.5 | 13.6% |
| fresh 4H opposing level within 1R : YES | 539 | 13.2% | -0.063 | [-0.275, +0.187] | [-0.288, +0.178] | -33.9 | 0.93 | 94.9 | 14.0% |
| fresh 4H opposing level within 1R : no | 1295 | 13.2% | -0.038 | [-0.186, +0.111] | [-0.199, +0.111] | -49.8 | 0.96 | 89.9 | 13.6% |
| fresh 4H opposing level within 3R : YES | 1080 | 13.4% | -0.047 | [-0.211, +0.118] | [-0.218, +0.134] | -50.5 | 0.95 | 118.4 | 14.0% |
| fresh 4H opposing level within 3R : no | 754 | 12.9% | -0.044 | [-0.232, +0.167] | [-0.214, +0.124] | -33.1 | 0.95 | 61.8 | 13.4% |

Grade and flags (win = target hit, mean R gross, stop-first):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| grade A | 313 | 14.4% | +0.015 | [-0.285, +0.338] | [-0.344, +0.417] | +4.7 | 1.02 | 38.8 | 13.7% |
| grade B | 1521 | 13.0% | -0.058 | [-0.186, +0.083] | [-0.194, +0.071] | -88.4 | 0.93 | 152.8 | 13.7% |

By numeric score (>=15 trades):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| score 1 | 94 | 17.0% | +0.458 | [-0.261, +1.253] | [-0.253, +1.359] | +43.1 | 1.54 | 15.4 | 12.6% |
| score 2 | 403 | 10.4% | -0.279 | [-0.495, -0.043] | [-0.459, -0.103] | -112.3 | 0.69 | 136.5 | 13.8% |
| score 3 | 536 | 12.9% | -0.053 | [-0.270, +0.183] | [-0.272, +0.172] | -28.5 | 0.94 | 82.3 | 13.8% |
| score 4 | 488 | 14.3% | +0.019 | [-0.221, +0.271] | [-0.201, +0.257] | +9.2 | 1.02 | 44.2 | 13.8% |
| score 5 | 251 | 13.9% | +0.010 | [-0.326, +0.378] | [-0.356, +0.415] | +2.4 | 1.01 | 40.7 | 13.3% |
| score 6 | 62 | 16.1% | +0.038 | [-0.524, +0.714] | [-0.560, +0.797] | +2.3 | 1.04 | 18.5 | 15.5% |

Spearman rank correlation with trade R: score +0.012, grade +0.005 (n=1834; |rho| < 0.047 is noise).

Boolean flags (True vs False):

| flag | n True | win | mean R | n False | win | mean R | win diff | mean R diff |
|---|---|---|---|---|---|---|---|---|
| f_choch_first | 566 | 13.1% | -0.113 | 1268 | 13.2% | -0.016 | -0.2 pp | -0.097 (z=-0.7) |
| f_same_period | 1196 | 12.9% | -0.084 | 638 | 13.8% | +0.026 | -0.9 pp | -0.109 (z=-0.8) |
| f_sweep_before_break | 1321 | 13.1% | -0.043 | 513 | 13.5% | -0.051 | -0.4 pp | +0.008 (z=+0.1) |
| f_overlap | 851 | 13.7% | -0.077 | 983 | 12.7% | -0.018 | +1.0 pp | -0.059 (z=-0.5) |
| f_next_period | 629 | 14.0% | +0.040 | 1205 | 12.8% | -0.091 | +1.2 pp | +0.131 (z=+0.9) |
| f_counter_monthly | 735 | 13.6% | -0.039 | 1099 | 12.9% | -0.050 | +0.7 pp | +0.012 (z=+0.1) |
| f_inducement | 1159 | 13.1% | -0.078 | 675 | 13.3% | +0.010 | -0.2 pp | -0.088 (z=-0.7) |
| f_entry_on_htf_kl | 976 | 13.8% | -0.006 | 858 | 12.5% | -0.091 | +1.4 pp | +0.085 (z=+0.7) |

Storyline breakout timing (the 'next-day breakout' grade input; periods counted in the build-TF candles after the rejection):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| 3+ periods | 9 | 0.0% | -1.000 | [-1.000, -1.000] | [-1.000, -1.000] | -9.0 | 0.00 | 9.0 | 14.1% |
| next period (1-2) | 629 | 14.0% | +0.040 | [-0.175, +0.274] | [-0.226, +0.325] | +25.4 | 1.05 | 41.6 | 13.4% |
| same period | 1196 | 12.9% | -0.084 | [-0.231, +0.069] | [-0.249, +0.077] | -100.1 | 0.91 | 165.4 | 13.9% |

By entry TF and build TF:

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| entry 1H | 1738 | 13.0% | -0.058 | [-0.181, +0.069] | [-0.206, +0.091] | -101.0 | 0.93 | 179.1 | 13.6% |
| entry 4H | 96 | 16.7% | +0.181 | [-0.392, +0.862] | [-0.393, +0.874] | +17.4 | 1.20 | 22.6 | 15.0% |
| build D | 1470 | 13.4% | -0.059 | [-0.188, +0.087] | [-0.219, +0.105] | -86.9 | 0.93 | 167.8 | 14.2% |
| build W | 364 | 12.4% | +0.009 | [-0.291, +0.323] | [-0.288, +0.357] | +3.2 | 1.01 | 42.6 | 11.6% |

By story grade (HIGH = breakout within 1-2 periods, MEDIUM 3+, LOW same period):

| group | n | win | mean R | 95% CI (trades) | 95% CI (month clusters) | total R | PF | maxDD R | breakeven win |
|---|---|---|---|---|---|---|---|---|---|
| HIGH | 629 | 14.0% | +0.040 | [-0.175, +0.274] | [-0.226, +0.325] | +25.4 | 1.05 | 41.6 | 13.4% |
| LOW | 1196 | 12.9% | -0.084 | [-0.231, +0.069] | [-0.249, +0.077] | -100.1 | 0.91 | 165.4 | 13.9% |
| MEDIUM | 9 | 0.0% | -1.000 | [-1.000, -1.000] | [-1.000, -1.000] | -9.0 | 0.00 | 9.0 | 14.1% |

## 5. MFE and exit-management study (exploratory, in-sample)

Post-hoc re-simulation of every engine trade from its fill bar on H1 bars (no re-run of the engine: daily win/loss limits that depend on exit outcomes are NOT re-applied). In `opt` every favourable level (incl. the fill bar's high) is credited before the stop; in `pess` the stop goes first when it shares a bar with a level, and levels INSIDE THE FILL BAR (other than the engine's own T1) are ignored because the fill bar's far extreme may have printed before the limit filled. `opt` is a loose upper bound, not an estimate. Native variant is validated against the engine's own R below. MFE = max favourable excursion in R reached before the stop-out (the stop-out bar's own high excluded in `pess`, included in `opt`).

- WT: sim native (pess) vs engine R: 100.0% identical, max |diff| 0.000.

**WT MFE** (n=1341, stopped 1173): share of trades reaching +kR before the stop-out; last column = driftless random-walk reference 1/(1+k) (no spread):

| level | all trades pess | all opt | stopped trades pess | stopped opt | random-walk reference |
|---|---|---|---|---|---|
| 0.5R | 49.7% | 90.6% | 42.5% | 89.3% | 66.7% |
| 1R | 42.1% | 73.8% | 33.8% | 70.1% | 50.0% |
| 2R | 30.4% | 46.8% | 20.4% | 39.2% | 33.3% |
| 3R | 24.2% | 32.1% | 13.3% | 22.3% | 25.0% |
| 5R | 15.0% | 17.9% | 5.3% | 8.6% | 16.7% |
Random-time control, same stop pips/RR (pess): reached 1R/2R/3R before stop = [0.446, 0.314, 0.238]; engine = [0.421, 0.304, 0.242].
Gross mean R implied by a fixed kR target with the fill-bar high excluded (pess; = k*P(reach) - (1-P)): 1R: engine -0.157 vs random-time -0.107; 2R: engine -0.089 vs random-time -0.059; 3R: engine -0.034 vs random-time -0.049.
MFE of stopped trades quantiles p25/50/75/90 (pess): [0.0, 0.18, 1.63, 3.64].
R distribution (engine): {'count': 1341.0, 'mean': 0.04, 'std': 3.19, 'min': -5.92, '50%': -1.0, '90%': 4.22, '99%': 13.33, 'max': 26.62}; planned-RR reach: targets hit 12.5%.
- CT: sim native (pess) vs engine R: 100.0% identical, max |diff| 0.000.

**CT MFE** (n=1834, stopped 1592): share of trades reaching +kR before the stop-out; last column = driftless random-walk reference 1/(1+k) (no spread):

| level | all trades pess | all opt | stopped trades pess | stopped opt | random-walk reference |
|---|---|---|---|---|---|
| 0.5R | 48.9% | 90.2% | 41.1% | 88.8% | 66.7% |
| 1R | 41.8% | 74.9% | 32.9% | 71.0% | 50.0% |
| 2R | 30.8% | 48.1% | 20.3% | 40.3% | 33.3% |
| 3R | 24.3% | 32.2% | 12.8% | 21.9% | 25.0% |
| 5R | 14.6% | 17.0% | 5.5% | 8.3% | 16.7% |
Random-time control, same stop pips/RR (pess): reached 1R/2R/3R before stop = [0.441, 0.313, 0.237]; engine = [0.418, 0.308, 0.243].
Gross mean R implied by a fixed kR target with the fill-bar high excluded (pess; = k*P(reach) - (1-P)): 1R: engine -0.165 vs random-time -0.119; 2R: engine -0.076 vs random-time -0.060; 3R: engine -0.029 vs random-time -0.051.
MFE of stopped trades quantiles p25/50/75/90 (pess): [0.0, 0.09, 1.56, 3.52].
R distribution (engine): {'count': 1834.0, 'mean': -0.05, 'std': 2.73, 'min': -4.81, '50%': -1.0, '90%': 4.14, '99%': 10.41, 'max': 25.0}; planned-RR reach: targets hit 13.2%.

### WT exit variants (IN-SAMPLE, all trades; net = mid spread + slippage on stop-type exits)

| bar rule | variant | win (R>0) | mean R gross | 95% CI (month) | mean R net | 95% CI net (month) | total R gross | maxDD net | PF gross |
|---|---|---|---|---|---|---|---|---|---|
| pess | native T1 (engine) | 12.5% | +0.040 | [-0.147, +0.265] | -0.188 | [-0.380, +0.048] | +54 | 270.1 | 1.05 |
| pess | fixed 1R | 40.5% | -0.196 | [-0.251, -0.144] | -0.405 | [-0.469, -0.343] | -262 | 544.3 | 0.67 |
| pess | fixed 2R | 29.8% | -0.113 | [-0.185, -0.043] | -0.329 | [-0.406, -0.254] | -152 | 441.2 | 0.84 |
| pess | fixed 3R | 23.7% | -0.057 | [-0.155, +0.040] | -0.277 | [-0.374, -0.176] | -77 | 371.7 | 0.93 |
| pess | BE at 1R, then native T1 | 5.9% | -0.197 | [-0.323, -0.049] | -0.429 | [-0.558, -0.281] | -264 | 574.9 | 0.68 |
| pess | BE at 2R, then native T1 | 8.5% | -0.122 | [-0.255, +0.035] | -0.352 | [-0.494, -0.189] | -164 | 472.7 | 0.83 |
| pess | 50% at 2R + BE, rest native T1 | 29.8% | -0.107 | [-0.196, -0.006] | -0.330 | [-0.428, -0.221] | -144 | 442.5 | 0.85 |
| pess | 50% at 1R + BE, rest native T1 | 40.4% | -0.183 | [-0.268, -0.091] | -0.404 | [-0.492, -0.308] | -246 | 542.7 | 0.69 |
| pess | 50% at 2R + BE, rest trails 2R | 29.7% | -0.106 | [-0.199, -0.007] | -0.332 | [-0.433, -0.226] | -142 | 445.0 | 0.85 |
| opt | native T1 (engine) | 12.7% | +0.048 | [-0.137, +0.276] | -0.180 | [-0.373, +0.060] | +64 | 259.3 | 1.05 |
| opt | fixed 1R | 73.8% | +0.474 | [+0.430, +0.517] | +0.300 | [+0.253, +0.347] | +635 | 11.7 | 2.79 |
| opt | fixed 2R | 46.6% | +0.393 | [+0.308, +0.474] | +0.200 | [+0.118, +0.281] | +526 | 28.3 | 1.73 |
| opt | fixed 3R | 31.9% | +0.271 | [+0.159, +0.381] | +0.068 | [-0.040, +0.175] | +363 | 50.5 | 1.39 |
| opt | BE at 1R, then native T1 | 2.5% | -0.133 | [-0.197, -0.061] | -0.367 | [-0.442, -0.286] | -178 | 493.5 | 0.51 |
| opt | BE at 2R, then native T1 | 7.2% | -0.098 | [-0.204, +0.016] | -0.329 | [-0.443, -0.204] | -131 | 441.4 | 0.82 |
| opt | 50% at 2R + BE, rest native T1 | 46.5% | +0.147 | [+0.064, +0.228] | -0.064 | [-0.149, +0.023] | +198 | 108.6 | 1.27 |
| opt | 50% at 1R + BE, rest native T1 | 73.6% | +0.170 | [+0.124, +0.220] | -0.034 | [-0.089, +0.024] | +229 | 52.1 | 1.65 |
| opt | 50% at 2R + BE, rest trails 2R | 46.5% | +0.135 | [+0.052, +0.217] | -0.080 | [-0.164, +0.009] | +180 | 128.5 | 1.25 |

#### WT walk-forward by year (selection on all earlier years' NET mean R, bar rule = pess; the 'chosen' variant is a function of earlier data only)

Net mean R per entry year, every variant, pess (in-sample per year, shown for transparency; n per year: 2022: 0, 2023: 295, 2024: 389, 2025: 372, 2026: 285):

| variant | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| native T1 (engine) | - | -0.075 | -0.223 | -0.232 | -0.198 |
| fixed 1R | - | -0.426 | -0.397 | -0.370 | -0.439 |
| fixed 2R | - | -0.319 | -0.310 | -0.316 | -0.382 |
| fixed 3R | - | -0.258 | -0.261 | -0.302 | -0.287 |
| BE at 1R, then native T1 | - | -0.474 | -0.335 | -0.539 | -0.366 |
| BE at 2R, then native T1 | - | -0.378 | -0.289 | -0.414 | -0.333 |
| 50% at 2R + BE, rest native T1 | - | -0.340 | -0.291 | -0.349 | -0.347 |
| 50% at 1R + BE, rest native T1 | - | -0.441 | -0.357 | -0.435 | -0.388 |
| 50% at 2R + BE, rest trails 2R | - | -0.323 | -0.313 | -0.360 | -0.330 |

| test year | variant chosen on earlier years | its train net mean R | its TEST net mean R | n test | engine-native TEST net mean R |
|---|---|---|---|---|---|
| 2024 | native T1 (engine) | -0.075 | -0.223 | 389 | -0.223 |
| 2025 | native T1 (engine) | -0.159 | -0.232 | 372 | -0.232 |
| 2026 | native T1 (engine) | -0.185 | -0.198 | 285 | -0.198 |

### CT exit variants (IN-SAMPLE, all trades; net = mid spread + slippage on stop-type exits)

| bar rule | variant | win (R>0) | mean R gross | 95% CI (month) | mean R net | 95% CI net (month) | total R gross | maxDD net | PF gross |
|---|---|---|---|---|---|---|---|---|---|
| pess | native T1 (engine) | 13.2% | -0.046 | [-0.191, +0.096] | -0.261 | [-0.410, -0.118] | -84 | 549.6 | 0.95 |
| pess | fixed 1R | 39.4% | -0.217 | [-0.265, -0.168] | -0.414 | [-0.465, -0.361] | -399 | 762.3 | 0.64 |
| pess | fixed 2R | 29.5% | -0.124 | [-0.190, -0.055] | -0.327 | [-0.397, -0.255] | -227 | 617.5 | 0.83 |
| pess | fixed 3R | 23.2% | -0.081 | [-0.167, +0.002] | -0.288 | [-0.378, -0.202] | -148 | 565.6 | 0.90 |
| pess | BE at 1R, then native T1 | 6.6% | -0.200 | [-0.303, -0.099] | -0.420 | [-0.525, -0.317] | -367 | 776.8 | 0.68 |
| pess | BE at 2R, then native T1 | 9.3% | -0.149 | [-0.282, -0.012] | -0.367 | [-0.503, -0.230] | -273 | 692.8 | 0.79 |
| pess | 50% at 2R + BE, rest native T1 | 29.7% | -0.115 | [-0.212, -0.018] | -0.326 | [-0.425, -0.226] | -211 | 614.9 | 0.84 |
| pess | 50% at 1R + BE, rest native T1 | 39.3% | -0.184 | [-0.255, -0.110] | -0.392 | [-0.466, -0.316] | -337 | 723.1 | 0.70 |
| pess | 50% at 2R + BE, rest trails 2R | 29.4% | -0.127 | [-0.213, -0.043] | -0.341 | [-0.429, -0.255] | -233 | 637.9 | 0.82 |
| opt | native T1 (engine) | 13.8% | -0.006 | [-0.148, +0.135] | -0.220 | [-0.366, -0.077] | -10 | 475.4 | 0.99 |
| opt | fixed 1R | 74.7% | +0.490 | [+0.435, +0.545] | +0.323 | [+0.265, +0.381] | +900 | 10.6 | 2.91 |
| opt | fixed 2R | 47.6% | +0.421 | [+0.346, +0.497] | +0.235 | [+0.158, +0.313] | +772 | 36.8 | 1.79 |
| opt | fixed 3R | 31.5% | +0.251 | [+0.161, +0.340] | +0.053 | [-0.042, +0.144] | +460 | 47.0 | 1.36 |
| opt | BE at 1R, then native T1 | 2.8% | -0.117 | [-0.174, -0.057] | -0.339 | [-0.400, -0.278] | -214 | 629.2 | 0.57 |
| opt | BE at 2R, then native T1 | 7.4% | -0.122 | [-0.231, -0.010] | -0.342 | [-0.453, -0.228] | -224 | 636.9 | 0.77 |
| opt | 50% at 2R + BE, rest native T1 | 47.5% | +0.149 | [+0.064, +0.234] | -0.054 | [-0.143, +0.033] | +274 | 146.0 | 1.28 |
| opt | 50% at 1R + BE, rest native T1 | 74.5% | +0.187 | [+0.134, +0.240] | -0.008 | [-0.063, +0.048] | +343 | 79.6 | 1.73 |
| opt | 50% at 2R + BE, rest trails 2R | 47.5% | +0.098 | [+0.031, +0.163] | -0.108 | [-0.176, -0.042] | +179 | 230.8 | 1.18 |

#### CT walk-forward by year (selection on all earlier years' NET mean R, bar rule = pess; the 'chosen' variant is a function of earlier data only)

Net mean R per entry year, every variant, pess (in-sample per year, shown for transparency; n per year: 2022: 20, 2023: 478, 2024: 446, 2025: 526, 2026: 364):

| variant | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| native T1 (engine) | +0.525 | -0.321 | -0.193 | -0.371 | -0.150 |
| fixed 1R | +0.050 | -0.422 | -0.408 | -0.433 | -0.407 |
| fixed 2R | +0.497 | -0.334 | -0.321 | -0.351 | -0.335 |
| fixed 3R | +0.845 | -0.345 | -0.216 | -0.360 | -0.257 |
| BE at 1R, then native T1 | -0.057 | -0.434 | -0.344 | -0.409 | -0.531 |
| BE at 2R, then native T1 | +0.512 | -0.458 | -0.252 | -0.349 | -0.464 |
| 50% at 2R + BE, rest native T1 | +0.505 | -0.366 | -0.268 | -0.341 | -0.365 |
| 50% at 1R + BE, rest native T1 | -0.004 | -0.393 | -0.356 | -0.412 | -0.427 |
| 50% at 2R + BE, rest trails 2R | +0.367 | -0.367 | -0.269 | -0.363 | -0.402 |

| test year | variant chosen on earlier years | its train net mean R | its TEST net mean R | n test | engine-native TEST net mean R |
|---|---|---|---|---|---|
| 2024 | native T1 (engine) | -0.287 | -0.193 | 446 | -0.193 |
| 2025 | native T1 (engine) | -0.242 | -0.371 | 526 | -0.371 |
| 2026 | native T1 (engine) | -0.288 | -0.150 | 364 | -0.150 |
