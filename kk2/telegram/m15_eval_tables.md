| config | TRAIN cov FX | TEST cov FX (once) | TEST cov FX+XAU | trades ALL | same-bar ambiguous | TRAIN net R | TEST net R (once) | ALL gross R | ALL net R | XAU net R (n) | ALL net, trade-through | engine - random (ALL gross) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| primary | 3/121 vs 6 -> -3 [-9, +3] | 19/122 vs 2 -> +17 [+9, +26] | 19/133 vs 3 -> +16 [+7, +25] | 1801 | 0 | -0.192 [-0.342, -0.028] | -0.282 [-0.647, +0.100] | -0.067 [-0.214, +0.084] | -0.217 [-0.366, -0.064] | +0.173 (60) | -0.301 [-0.451, -0.140] | +0.044 [-0.105, +0.195] |

| config | orders (his period) | by entry TF | FX stop pips p10/25/50/75/90 | FX <=10 pips | XAU stop $ p25/50/75 | RR p25/50/75 | trades by entry TF |
|---|---|---|---|---|---|---|---|
| primary | 4398 | {'2H': 3102, '4H': 1296} | [5.0, 7.6, 11.6, 16.0, 19.8] | 41% | [6.9, 9.8, 15.6] | [5.6, 9.5, 18.5] | {'2H': 1410, '4H': 391} |

Variant selection (TRAIN only, primary = reference): {}


Kevin's 17 pre-trade setups, config `primary`:

| trade | pair | dir | his R (M1) | HAD_IT | flipped | same-dir orders [A-5d, A+1d] | eng TF | entry dist pips | stop pips his / eng | RR his / eng | eng target - his (pips, + = farther) | eng status | eng R |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| T002 | AUDCHF | buy | -1.0 | no | no | 0 | - | - | 7.9 / - | 5.0 / - | - | - | - |
| T004 | AUDUSD | sell | 8.674074074074314 | no | no | 0 | - | - | 13.5 / - | 8.7 / - | - | - | - |
| T007 | AUDUSD | buy | 5.0791366906474416 | no | no | 1 | 2H | 107.3 | 13.9 / 12.2 | 5.1 / 5.2 | 100.4 | CANCELLED_LIMITS | None |
| T009 | GBPUSD | buy | 9.830357142859171 | no | no | 0 | - | - | 11.2 / - | 9.8 / - | - | - | - |
| T086 | GBPAUD | buy | -1.0 | no | no | 0 | - | - | 10.0 / - | 10.6 / - | - | - | - |
| T110 | USDJPY | sell | -1.0 | no | no | 0 | - | - | 10.9 / - | 17.6 / - | - | - | - |
| T112 | XAUUSD | buy | 3.163844901082742 | no | no | 0 | - | - | 115.3 / - | 3.2 / - | - | - | - |
| T120 | AUDJPY | sell | -1.0 | no | no | 0 | - | - | 7.0 / - | 9.0 / - | - | - | - |
| T122 | EURUSD | buy | 3.27868852459017 | no | no | 2 | 2H | 22.8 | 36.6 / 14.8 | 3.3 / 4.0 | -37.5 | REPLACED | None |
| T126 | EURCHF | buy | -1.0 | no | no | 0 | - | - | 10.2 / - | 5.5 / - | - | - | - |
| T131 | EURGBP | buy | -1.0 | yes | no | 6 | 4H | 7.2 | 21.3 / 6.1 | 3.2 / 16.6 | 40.5 | FILLED | -1.0 |
| T136 | USDJPY | sell | 2.218253799779245 | no | no | 0 | - | - | 94.2 / - | 2.2 / - | - | - | - |
| T138 | GBPUSD | buy | -1.0 | no | no | 0 | - | - | 11.0 / - | 4.9 / - | - | - | - |
| T149 | EURJPY | buy | 7.937500000001027 | no | no | 0 | - | - | 6.4 / - | 7.9 / - | - | - | - |
| T154 | USDCAD | buy | -1.0 | yes | no | 5 | 2H | 2.2 | 5.3 / 7.1 | 10.3 / 6.5 | -10.7 | CANCELLED_STORY | None |
| T202 | GBPCHF | buy | 5.494117647058655 | no | no | 0 | - | - | 8.5 / - | 5.5 / - | - | - | - |
| T219 | AUDCHF | buy | 8.409836065573908 | no | no | 0 | - | - | 6.1 / - | 8.4 / - | - | - | - |
