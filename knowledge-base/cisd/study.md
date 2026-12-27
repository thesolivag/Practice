# CISD confirmation model

## Sources reviewed

Release: [Techriz CISD](https://github.com/thesolivag/Practice/releases/tag/CISD)

| Release asset | Duration | Native video | SHA-256 |
|---|---:|---:|---|
| `Easiest.SHORTCUT.To.Trading.With.Confirmation.mp4` | 2011.949524 s | 738 × 480, 30 fps | `c68a78f68e4356e5a168a6def945b2b04ba4c78f898354d2d803358ac724d7ec` |
| `Trading.with.Confirmations.CISD.mp4` | 2893.332562 s | 738 × 480, 30 fps | `ea67848bc0db263a74c42b289d0295cbdeb2ac05eba17c95d8786e44761eb66e` |

`transcripts/shortcut.txt` and `transcripts/confirmations.txt` are timestamped machine transcripts. The retained PNGs are exact 10-second source offsets: shortcut 380, 390 and 400 seconds; confirmations 450, 470, 500, 530, 550, 580 and 620 seconds.

## What the videos teach

- A key level is a liquidity pool/reference. The examples use order blocks, fair value gaps and old highs/lows. CISD is context dependent: bias and the intended draw on liquidity matter because similar looking shifts occur throughout a chart.
- The shortcut video recommends this key-level to confirmation-timeframe pairing: monthly → daily; weekly → H4; daily → H1; H4 → M15; H1 → M5. The main video also demonstrates H4 confirmation for a daily level. These are guides, not a requirement to subscribe to every timeframe.
- The confirmation examples identify a liquidity-seeking candle (LSC) that reaches the key level. Confirmation comes from a later candle closing through the relevant LSC boundary. A wick alone is not a close confirmation.
- The examples distinguish confirmation from entry. The presenter discusses separate entry criteria, stop placement around protected structure, bias, target liquidity and a minimum reward-to-risk filter. Those judgment calls are not inferred by this alert model.

## Executable v1 definition

`CISD · LSC close break` is a key-level-scoped confirmation alert:

1. A completed, bearish candle whose range touches the watched key level is the candidate LSC for a BUY confirmation. A completed, bullish candle touching the level is the candidate LSC for a SELL confirmation.
2. A later completed candle must close strictly above the BUY LSC high, or strictly below the SELL LSC low.
3. A wick through the boundary, a close equal to it, a source candle of the wrong colour, or a close which happened before the current candle does not trigger.
4. Candle gaps reset the local candidate search. Data before the alert was created cannot trigger it. The alert reports confirmation only; it does not place or recommend an order.

This conservative machine rule makes the source's LSC and close-through examples testable. The videos also discuss broader structural/substructure breaks and alternative confirmations; this v1 does not claim to automate every discretionary example.

## UI and chart flow

- The mini-app confirmation selector exposes CISD with the source-derived definition and timeframe guide. Choosing CISD requires a key level because an LSC is defined by its interaction with that reference.
- On the standalone chart, the price-axis `+` menu can start an `Add CISD confirmation` watch at the selected price, using the chart timeframe where supported. The saved watch is shown as a draggable alert level like other level-scoped alerts.
- The API, scanner and Telegram notification share the same model id (`cisd`). Existing retired `cisd_v1` watches remain expired and are not silently reinterpreted.
