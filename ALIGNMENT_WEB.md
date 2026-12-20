# Live shared Render setup

The alignment bot uses the existing slk-backtest-viewer Render app on claude-kevin-king. No new Render service, bot polling process or additional cron is needed. Keep the standalone blueprint and polling container inactive.

Telegram sends private updates to /telegram/alignment on the shared app. The menu uses Telegram webhook responses. /start subscribes, /menu shows controls, /stop deletes the chat's preferences. Market reports and manual refresh requests are processed on the next scan. Keep both bot tokens distinct. The dedicated token stays in Actions. Only a digest of the webhook verification secret is stored in kk_alignment_hook_v1. The subscriber table is kk_alignment_subscribers_v1.

The existing hourly /cron/tick dispatches SLK live bias. The default branch workflow .github/workflows/kk-alignment-reports.yml follows its completion via workflow_run, limited to workflow_dispatch runs on claude-kevin-king. A manual bias dispatch on that branch also qualifies. No independent 15-minute timer remains. The alignment job has separate concurrency, its own candle cache, and a pinned scanner checkout. It verifies the deployment and webhook before processing subscribers.

For maintenance, run the alignment workflow manually on main for a standalone check. Do not trigger the bias worker for testing. Keep webapp/alignment_routes.py in sync with the menu when updating the scanner pin. Verify /healthz and /telegram/alignment/ready and check workflow logs. Do not register a competing webhook or run getUpdates against the active bot.
