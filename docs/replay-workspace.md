# Replay workspace — November 30, 2026

Reference: https://thefreechart.com/chart. Inspected desktop/mobile tool menus and favourites. Reference candles did not load during review. This change adapts the interaction patterns to the existing SLK engine, not the reference site's indicators, feed, simulator or account system.

Named grouped/searchable tools, local-browser favourite shortcuts, timeframe shortcuts, mobile bottom tool sheet, compact playback controls, portrait/landscape layout and rounded OHLC values. Existing alert/price replay, closed-candle rules, settings timezone and drawing handlers remain in app.js. Favourites are device/browser-local preferences (not server-synced).

Verification: with Playwright available and Chromium at /usr/bin/chromium, serve `python -m http.server 3000 --directory webapp`, then run `node tests/replay_workspace.cjs`. Test intercepts bootstrap only to render synthetic bars using production rendering/handlers; it makes no production API calls. Exercises touch vertical/trend placement, favourites, persistence on reload, tool search and viewport bounds at 320px, 390px, landscape 844x390 and desktop. Live data loading and real-device Telegram behaviour require deployment verification.
