# Solivag NVIDIA shadow reviewer

Owner requested a separate AI reviewer using @Solivag_bot and NVIDIA inference. Never give this workflow broker credentials or order-placement capability.

## Files and state
- slk/ai_review.py: cached completed D/H4/H2/H1 candles, chart renderer, bounded teaching excerpts, engine snapshot, NVIDIA inference, proposal validation, Telegram delivery and owner commands.
- .github/workflows/ai-review.yml: standalone push/manual and reusable workflow. Reads live-candles-v1 cache. No candle downloading or trading calls.
- tests/test_ai_review.py: direction/price/evidence checks and closed-candle causality.
- MySQL ai_review_state: pause state, hourly command offset, review cadence, daily request counts.
- MySQL ai_review_runs: original packet, model identity, response, token usage, commit, errors and notification status. Production bias/entries/settings/orders are not modified.
- GitHub ai-review-* artifacts: JSON and chart PNG for each reviewed pair, 30-day retention. Database evidence is durable.

## Configuration
Secrets NVIDIA_API_KEY and AI_REVIEW_TELEGRAM_BOT_TOKEN, plus existing DATABASE_URL / DATABASE_PASSWORD / DATABASE_CA. Expected bot username solivag_bot. Destination is the existing verified owner id 1410229777, verified as a private chat through Telegram getChat before delivery. Never discover recipients by taking the latest arbitrary bot message.

Pairs GBPUSD, USDJPY, XAUUSD. Default four-hour review interval; hourly when model watch=true. Maximum 24 inference attempts per UTC day, reserved before requests, 4096 output/reasoning tokens/request. Errors also consume attempt budget. No claim of a dollar cost ceiling. The API model list is checked each run; only explicitly allowlisted vision and secondary reasoning models may be selected. Switching cannot bypass daily cap. Rate limits do not trigger uncontrolled retries.

Commands /ai_pause, /ai_resume, /ai_status, /ai_review are accepted only from the owner in the private owner chat, within one hour, when the next workflow polls. Existing webhook is never removed: if present, polling is disabled and commands need integration with its existing handler. Notifications can still operate. Workflow disabling is an immediate administrative stop.

## Limits
This is a prototype reviewer, not a validated profitable strategy or complete ingestion of all course videos. It supplies bounded source excerpts with original citations, not the whole video library or all teacher screenshots. The primary receives generated current charts and numeric OHLC; the secondary receives numeric data and source text. Independent secondary responses do not see the first model's answer. Validation checks schema, direction and price plausibility, not whether its chart interpretation is correct. Human review is required. No AI recommendation places or changes an order. Historical engine rows are context, not authorization for execution. Notifications distinguish shadow proposals from trades.

Startup/production integration status must be verified from Actions logs before claiming it is running. A green test alone is not evidence of successful API calls or delivery. Record integration results in this document when verified.

## Integration verification (2026-12-04 UTC)
GitHub verified both new secrets are populated. NVIDIA catalog authentication succeeds (31 models at verification). Telegram getMe matched solivag_bot and getChat verified the owner private chat. Initial setup message delivered. Initial inference exhausted its answer budget; empty responses now trigger bounded fallback, with low-effort reasoning and 4096 output/reasoning tokens. Full chart-review delivery must still be verified from ai-review artifacts and logs, not inferred from startup message.

The live workflow invokes the reviewer as a separate reusable job after successful live scanning, with only explicit NVIDIA, Telegram and database secrets. No broker credentials are passed. Shared reviewer concurrency serializes standalone and hourly executions. FX closures and stale/incomplete cached candles skip inference. No separate scheduler is installed.

## Verified delivery — 2026-12-04 08:30 UTC
Run 47297954638, job 144922359313 succeeded. Telegram recipient username The_Solivag verified. Connection receipt 15603, GBPUSD chart 15604, analysis 15605. NVIDIA multimodal model returned a validated answer: finish stop, 615 completion tokens, zero separate reasoning tokens. One GBPUSD review verified; profitability and other pairs are not established. Routine 24/day budget remains exhausted today; verification used a separate bounded max2/day allowance without resetting routine count. Delivery recovery selects valid records before LIMIT and respects pause. Photo/text receipts persist separately; network ambiguity can still prevent exactly-once guarantees.

## Factual claim validation v2 — 2026-12-05
The delivered Dec4 GBPUSD message incorrectly called 1.29651 a reclaim above 1.29927. Treat that statement and its engine-agreement assertion as invalid. New reviews require structured claims referring to exact provided candle timestamps. Code checks prior-reference timing, completed candles, sweep wick plus reclaim close, and closes beyond body/open/close references (not wick thresholds for breaks). Notification evidence is rendered from checked OHLC, not free-form model factual prose. Raw model output remains in the persisted record for audit. Engine direction agreement is calculated only from current CONFIRMED, non-NO_TRADE D/W rows; finished and missed stories cannot prove approval. Engine direction agreement is not entry authorization. Unverified invalidation prose is no longer sent: WAIT has no established invalidation; a proposed trade shows its proposed stop without claiming structural validity. Numerical consistency does not validate swing significance, strategy fidelity or profitability. Legacy outbox messages failing v2 validation are quarantined. Seventeen regression tests pass, including the exact false-reclaim example. New live inference remains to be verified during open FX hours.

## On-demand pair command — 2026-12-07
Owner can message `/analyze EURUSD` (slash/dot symbols such as EUR/USD normalize to EURUSD). Requests are accepted only from the verified owner private chat, consumed at next hourly poll, checked against the supported-symbol allowlist and cached-data freshness, and reviewed on latest completed candles. Manual requests do not reset or consume the recurring 24/day automatic-review allowance; they still use the independent bounded verification allowance today, maximum two attempts/day. The command replies queued, and no orders are placed. Existing webhook disables polling; no webhook is removed or changed. Pair universe exposed by command is an explicit allowlist (current bot pairs plus common FX and BTCUSD/ETHUSD); this is not proof cTrader/feed supports every listed symbol. Unsupported, stale or unconfigured symbols reply/fail safely without order placement.
