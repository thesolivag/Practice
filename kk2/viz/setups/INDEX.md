# kk2 engine setups: 24 random trades (12 winners, 12 losers)

Engine: `TAUGHT` (4H + 2H entries, M15 data and execution, target_mode='story') with graded alignment (gate_mode='grade', min_align_score=2). 4402 trades on 27 symbols, 2022-12 .. 2026-12.
Random draw: seed 20261207, 12 winners and 12 losers by M15 outcome, one pair per chart where possible, at most 3 per year per outcome (`python -m kk2.viz.plot_setups --seed 20261207`). Times UTC. Grade = entry grade / storyline grade.

| # | chart | pair | dir | story -> entry TF | grade | alignment (agreeing TFs) | next-day | planned RR | exit | R |
|---|---|---|---|---|---|---|---|---|---|---|
| 01 | [01_AUDJPY_2023-03-03_win.png](01_AUDJPY_2023-03-03_win.png) | AUDJPY | short | W -> 4H | B / LOW | 2/4 D 4H | no | 8.5 | TP | +8.49 |
| 02 | [02_USDCAD_2023-05-24_win.png](02_USDCAD_2023-05-24_win.png) | USDCAD | long | D -> 2H | A / LOW | 2/4 W 4H | no | 4.5 | TP | +4.54 |
| 03 | [03_EURUSD_2023-06-01_loss.png](03_EURUSD_2023-06-01_loss.png) | EURUSD | short | D -> 2H | A / HIGH | 2/4 D 4H | yes | 7.2 | SL | -1.00 |
| 04 | [04_AUDUSD_2023-06-09_loss.png](04_AUDUSD_2023-06-09_loss.png) | AUDUSD | long | D -> 2H | A / LOW | 2/4 D 4H | no | 5.5 | SL | -1.00 |
| 05 | [05_XAUUSD_2023-07-03_loss.png](05_XAUUSD_2023-07-03_loss.png) | XAUUSD | short | W -> 4H | B / LOW | 2/4 W D | no | 4.3 | SL | -1.00 |
| 06 | [06_CADCHF_2023-09-05_win.png](06_CADCHF_2023-09-05_win.png) | CADCHF | long | D -> 4H | B / LOW | 2/4 D 4H | no | 7.8 | TP | +8.83 |
| 07 | [07_CADJPY_2024-05-08_win.png](07_CADJPY_2024-05-08_win.png) | CADJPY | long | D -> 2H | A+ / HIGH | 4/4 M W D 4H | yes | 6.3 | TP | +14.02 |
| 08 | [08_USDCHF_2024-07-31_win.png](08_USDCHF_2024-07-31_win.png) | USDCHF | short | W -> 2H | B / LOW | 3/4 W D 4H | no | 5.4 | TP | +5.38 |
| 09 | [09_AUDCHF_2024-08-29_loss.png](09_AUDCHF_2024-08-29_loss.png) | AUDCHF | short | D -> 2H | B / MEDIUM | 3/4 W D 4H | no | 11.5 | SL | -1.00 |
| 10 | [10_EURCAD_2024-09-19_loss.png](10_EURCAD_2024-09-19_loss.png) | EURCAD | short | D -> 4H | B / HIGH | 2/4 W 4H | yes | 3.7 | SL | -1.00 |
| 11 | [11_EURCHF_2024-10-22_win.png](11_EURCHF_2024-10-22_win.png) | EURCHF | short | D -> 2H | B / LOW | 3/4 W D 4H | no | 5.7 | TP | +5.74 |
| 12 | [12_EURNZD_2024-10-23_loss.png](12_EURNZD_2024-10-23_loss.png) | EURNZD | short | D -> 2H | A / LOW | 4/4 M W D 4H | no | 23.1 | SL | -1.00 |
| 13 | [13_USDJPY_2025-07-03_win.png](13_USDJPY_2025-07-03_win.png) | USDJPY | long | M -> 2H | B / LOW | 2/4 W 4H | no | 35.9 | TP | +54.20 |
| 14 | [14_GBPJPY_2025-08-04_loss.png](14_GBPJPY_2025-08-04_loss.png) | GBPJPY | long | M -> 2H | B / LOW | 3/4 M W D | no | 26.7 | SL | -1.00 |
| 15 | [15_NZDUSD_2025-08-13_win.png](15_NZDUSD_2025-08-13_win.png) | NZDUSD | long | D -> 2H | B / LOW | 3/4 W D 4H | no | 7.3 | TP | +7.25 |
| 16 | [16_NZDJPY_2025-09-25_win.png](16_NZDJPY_2025-09-25_win.png) | NZDJPY | short | D -> 2H | A+ / LOW | 4/4 M W D 4H | no | 3.8 | TP | +7.12 |
| 17 | [17_GBPUSD_2025-11-11_loss.png](17_GBPUSD_2025-11-11_loss.png) | GBPUSD | short | D -> 4H | A+ / HIGH | 4/4 M W D 4H | yes | 26.3 | SL | -1.00 |
| 18 | [18_EURGBP_2025-11-17_loss.png](18_EURGBP_2025-11-17_loss.png) | EURGBP | long | W -> 2H | A / LOW | 4/4 M W D 4H | no | 7.4 | SL | -1.00 |
| 19 | [19_AUDCAD_2026-02-09_win.png](19_AUDCAD_2026-02-09_win.png) | AUDCAD | long | W -> 2H | A / LOW | 4/4 M W D 4H | no | 3.8 | TP | +3.85 |
| 20 | [20_EURJPY_2026-07-06_loss.png](20_EURJPY_2026-07-06_loss.png) | EURJPY | short | W -> 4H | B / LOW | 2/4 W 4H | no | 34.9 | SL | -1.00 |
| 21 | [21_GBPCAD_2026-07-29_win.png](21_GBPCAD_2026-07-29_win.png) | GBPCAD | long | D -> 4H | A / LOW | 3/4 M W 4H | no | 6.9 | TP | +6.85 |
| 22 | [22_NZDCAD_2026-08-11_loss.png](22_NZDCAD_2026-08-11_loss.png) | NZDCAD | short | D -> 2H | B / LOW | 2/4 W 4H | no | 3.8 | SL | -1.00 |
| 23 | [23_EURAUD_2026-09-09_loss.png](23_EURAUD_2026-09-09_loss.png) | EURAUD | short | D -> 2H | A / LOW | 4/4 M W D 4H | no | 8.4 | SL | -1.00 |
| 24 | [24_GBPCHF_2026-09-11_win.png](24_GBPCHF_2026-09-11_win.png) | GBPCHF | long | D -> 2H | A / LOW | 4/4 M W D 4H | no | 8.2 | TP | +8.21 |
