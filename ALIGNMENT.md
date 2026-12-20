# Standalone alignment subscriptions

The only Telegram secret is ALIGNMENT_BOT_TOKEN. Use a dedicated bot from BotFather. Sharing a token between polling workers interrupts delivery. No owner or fixed destination chat ID is required.

A private /start subscribes that chat to all supported instruments with weekly, daily and four-hour alignment. The first report is queued. Later alerts cover alignment changes. /menu opens individual settings, /pairs lists the watchlist and /scan requests a report. /pause and /resume retain preferences. /stop deletes that chat's subscription and preferences. Group updates are ignored. Telegram chat IDs and preferences are kept in the worker's local state file. Protect the persistent directory and backups.

Run one polling worker with Python 3.12. Install requirements.txt in the download or requirements-dev.txt with pandas==2.2.3 on the GitHub branch. Run python -m slk.alignment_bot with the dedicated token configured in the worker environment. Set ALIGNMENT_STATE to a new persistent file for subscriber state, separate from any legacy private state. Set SLK_STORE to a dedicated persistent candle directory. The public fallback uses Dukascopy. The GitHub branch includes the cTrader adapter, which requires separate broker and database settings for IC Markets.

The branch setup job tests the menu and registers commands if the dedicated secret is present. Rerun the job after adding the secret. A long-running worker is required for ongoing delivery. GitHub Actions secrets are not automatically shared with another hosting provider.

The scanner checks active watchlists every 15 minutes, sharing identical pair and timeframe calculations. It uses completed candles and prioritizes the outermost broken level among pivots formed within 20 bars, falling back to older levels. Weekend reopening gaps can qualify strict close-line reversals. The six chart examples are calibration evidence only. The worker places no trades.

## Docker host

Check out standalone/kk-alignment-telegram. Place the dedicated ALIGNMENT_BOT_TOKEN in a private environment file outside the checkout, readable only by the deployer. The GitHub secret is scoped to Actions and cannot be read back by Docker. Supply broker settings securely if using IC Markets. Set SLK_SOURCE=ctrader for IC Markets with the existing cTrader client configuration. The feed adapter may use public fallback data. Never put the KK30 bot token in this file.

    export ALIGNMENT_ENV_FILE=/etc/kk-alignment/worker.env
    docker compose -f compose.alignment.yaml up -d --build
    docker compose -f compose.alignment.yaml ps

Use only one polling instance. Verify /start in a private chat and check /pairs after the first data refresh. Use /stop to delete your subscription. The scanner-data volume holds preferences and candle history and must be kept private. Use docker compose -f compose.alignment.yaml stop to pause the worker. Keep the volume when upgrading.
