| variant | family | TRAIN coverage: HAD_IT vs flipped -> adj [CI] | TEST coverage (once) | trades ALL | TRAIN net R [CI] | TEST net R [CI] | ALL gross R [CI] | ALL net R [CI] | ALL net R, trade-through 1 pip | engine - random-time (ALL, gross) [CI] | TRAIN: cov / profit supported |
|---|---|---|---|---|---|---|---|---|---|---|---|
| default | base | 2/121 vs 7 -> -5 [-11, +1] | 6/122 vs 3 -> +3 [-3, +9] | 1341 | -0.198 [-0.376, -0.009] | -0.155 [-0.678, +0.642] | +0.040 [-0.147, +0.265] | -0.188 [-0.380, +0.048] | -0.306 [-0.474, -0.111] | +0.107 [-0.078, +0.331] | - |
| p1be1 | e | 2/121 vs 7 -> -5 [-11, +1] | 6/122 vs 3 -> +3 [-3, +9] | 1315 | -0.316 [-0.410, -0.216] | -0.300 [-0.568, +0.010] | -0.092 [-0.187, +0.009] | -0.312 [-0.409, -0.207] | -0.407 [-0.496, -0.308] | +0.003 [-0.089, +0.102] | no / no |

Orders over his active period (all pairs): stop pips p10/25/50/75/90, share <=10 / <=15 pips, planned RR p25/50/75; his FX stops: {"n": 197, "q10_25_50_75_90": [5.3, 6.3, 8.9, 12.3, 15.5], "le10": 0.6, "le15": 0.88, "rr_q25_50_75": [6.4, 8.5, 10.9], "align_score_share": {"0": 0.041, "1": 0.128, "2": 0.296, "3": 0.366, "4": 0.169}}

| variant | orders | stop pips p10/25/50/75/90 | <=10 pips | <=15 pips | RR p25/50/75 | align score share (0-4) | extra |
|---|---|---|---|---|---|---|---|
| default | 2400 | [5.0, 5.5, 8.5, 13.3, 18.1] | 59% | 81% | [4.8, 6.9, 10.7] | {3: 0.45, 4: 0.55} | {} |
| p1be1 | 2400 | [5.0, 5.5, 8.5, 13.3, 18.1] | 59% | 81% | [4.8, 6.9, 10.7] | {3: 0.45, 4: 0.55} | {} |

TRAIN-chosen combination: {}
