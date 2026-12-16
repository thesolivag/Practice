# Solivag Charts

Open **https://slk-backtest-viewer.onrender.com/charts** in Safari, Chrome or another modern browser. This is a separate full-page chart workspace on the existing Render service; it does not run inside Telegram or load the Telegram SDK.

## Connect

In Telegram Mini App → Browsers, generate a **Website browser** code. Enter it at `/charts`. The session uses the existing secure browser cookie and CSRF protection. Alerts, journals and account settings belong to the same user as in the Mini App. Use Browsers to sign out/revoke sessions.

## Chart workspace

- Click the symbol to search the IC Markets catalogue. Star markets for the chart watchlist.
- Use timeframe favourites and the interval picker; switch between candles and line.
- Draw trendlines, rays, horizontal/vertical lines, rectangles, paths, Fibonacci, text and risk/reward positions. Select a drawing to edit, lock or delete it.
- SMA 20 and EMA 50 are available under Indicators and use only displayed candles.
- Save layout saves the selected instrument/timeframe and per-instrument drawings **on this browser, scoped to the logged-in user**. They are not cloud-synced.
- Replay opens the existing historical replay with a chosen date, or use Select bar to start at a displayed candle. Higher timeframes keep the same replay clock.
- Alert opens separate Price and Confirmation controls, including Breakout, Engulfing and 4th man. Alerts are evaluated by the existing server scanner and delivered through Telegram.

## Feed behavior

The workspace accepts IC Markets instruments only and refuses a substituted provider. It preserves genuine gaps; it does not fabricate prices to join candle bodies. Completed candles and partial higher-timeframe candles come from the existing bounded broker-history loader/cache. Latest refreshes every 60 seconds while the page is visible. A separate timestamped quote sample uses the existing broker quote service. This is **not a streaming tick chart**; the quote is not substituted for a candle's OHLC, and the displayed source-bar timestamp shows the candle coverage.

Shared history loading honors existing broker locks, caching and request limits. A busy or missing feed is shown as unavailable. No new database tables or per-user candle copies are added. The endpoint requires the existing login. Cached replay cursors are keyed by user as well as instrument/timeframe.

## Validation

`node tests/ui/standalone.cjs` checks desktop/mobile login, market search, chart dimensions, indicators, confirmation alert payloads, drawing placement and saved-layout restoration using synthetic data and mocked API requests. It sends no real Telegram alerts.

`pytest tests/test_chart_site.py` checks authentication, user cursor isolation and provider restrictions. Existing Mini App UI tests remain in the same workflow. Production feed credentials and private account actions are not exercised by the browser fixtures.
