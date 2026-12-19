# Standalone alignment subscriptions

The only Telegram secret is ALIGNMENT_BOT_TOKEN. Use a dedicated bot from BotFather. Sharing a token between polling workers interrupts delivery. No owner or fixed destination chat ID is required.

A private /start subscribes that chat to all supported instruments with weekly, daily and four-hour alignment. The first report is queued. Later alerts cover alignment changes. /menu opens individual settings, /pairs lists the watchlist and /scan requests a report. /pause and /resume retain preferences. /stop deletes that chat's subscription and preferences. Group updates are ignored. Telegram chat IDs and preferences are kept in the worker's local state file. Protect the persistent directory and backups.

Run one polling worker with Python 3.12. Install requirements.txt in the download or requirements-dev.txt with pandas==2.2.3 on the GitHub branch. Run python -m slk.alignment_bot with the dedicated token configured in the worker environment. Set ALIGNMENT_STATE to a new persistent file for subscriber state, separate from any legacy private state. Set SLK_STORE to a dedicated persistent candle directory. The public fallback uses Dukascopy. The GitHub branch includes the cTrader adapter, which requires separate broker and database settings for IC Markets.

The branch setup job tests the menu and registers commands if the dedicated secret is present. Rerun the job after adding the secret. A long-running worker is required for ongoing delivery. GitHub Actions secrets are not automatically shared with another hosting provider.

The scanner checks active watchlists every 15 minutes, sharing identical pair and timeframe calculations. It uses completed candles and prioritizes the outermost broken level among pivots formed within 20 bars, falling back to older levels. Weekend reopening gaps can qualify strict close-line reversals. The six chart examples are calibration evidence only. The worker places no trades.
