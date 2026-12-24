# Gold paper signals

Alerts only: no broker login, no orders. Runs in GitHub Actions every weekday (`.github/workflows/gold-paper.yml`).

- **08:00 chart (07:00 UTC) morning read:** the 07:00 H1 structure-break direction (the filter), Asian range and ATR.
- **FILTER track (our lead):** one trade at most, only in the filter direction; his 50%-of-leg limit entry, SL at the leg start, 1:1 and 1:2 targets tracked together, flat 1R.
- **HIS track:** his full method (replica v2), up to 4 attempts, each sized to recover prior losses + 1 unit, stop at first win.
- **17:00 chart day summary** with running totals; every day is appended to `paper/ledger.csv`.

Prices are from Deriv's public gold feed, so levels can differ from your broker by a few tenths. Fill and exit alerts come 1–2 minutes after the candle.

- **Pre-fill SETUP alerts:** as soon as a setup is armed, `SETUP READY` gives the limit entry, SL, TP and lot, before price gets there. `UPDATE` follows when the leg extends and the 50% level moves 0.5 pt or more; `CANCEL` if it stops being valid without filling. Replay of 25 days (2 Nov – 4 Dec 2026, 37 fills): 33 were alerted at that level beforehand (5 only seconds before, 8 one minute before, 20 two or more minutes); 4 filled on a nearby leg instead, and the fill message then says so.

Check any past day offline: `python paper/gold_signals.py --replay 2026-11-04`.
Judge the FILTER track after ~3 months: in the backtest it had 49 trades in 2 years (65% win at 1:1, t≈1.8, not proven), and it did not hold on six other markets.
