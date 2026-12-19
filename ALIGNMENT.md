# Standalone KK alignment notifications

Use this branch only for the separate bot. Keep KK30's token, working directory and state separate.

1. Open a private conversation with the new bot and press Start. Add ALIGNMENT_BOT_TOKEN and ALIGNMENT_OWNER_ID (positive numeric Telegram user ID) as repository Actions secrets. Never commit values.
2. Rerun the latest Check standalone alignment bot job to test controls and verify the private command menu. This short setup job exits after verification.
3. Run a single persistent worker with Python 3.12, requirements-dev.txt and pandas==2.2.3. Use python -m slk.alignment_bot with the same two environment variables supplied securely on that host. Set ALIGNMENT_STATE to a persistent JSON file and SLK_STORE to a separate persistent folder. The host does not automatically inherit GitHub Actions secrets. The default public feed is Dukascopy without broker credentials. IC Markets requires the repository's cTrader and database environment settings.
4. Send /menu, add pairs, then choose default timeframes or per-pair overrides. Test /scan before enabling routine use.

No order submission or KK30 worker is needed.