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

## Instant on-demand analysis, cTrader candles, no daily cap — 2026-12-07 (supersedes the limits above)
- **Bug fixed:** the first `/analyze` commit referenced an undefined `manual` variable in `run()` and never processed the requested pairs, so the command could only fail or stay silent. `tests/test_ai_review.py::test_manual_analyze_run_fetches_ctrader_and_delivers` now runs the whole manual path.
- **cTrader candles for explicit requests:** `/analyze PAIR` first calls `store.update(pair, days=60, source='ctrader')`, then reviews the latest completed D/H4/H2/H1 candles. The job gets the `CTRADER_*` secrets and `CTRADER_ENV=demo`, and uses market-data calls only. `test_reviewer_has_no_order_capability` fails if `ai_review.py` ever references an order, position or client class. Automatic hourly reviews still use the live scanner's cache and do not receive the cTrader secrets.
- **Pairs:** any 3-12 letter/digit symbol is accepted; if the broker does not have it, the owner gets a clear Telegram message. Explicit requests run even while FX is closed (latest completed candles), while paused, and repeatedly within one candle hour.
- **No daily cap.** Optional safety ceiling: set env `AI_REVIEW_DAILY_CAP=<n>` (0/unset = unlimited). It never blocks manual requests. NVIDIA's own rate limits still apply.
- **Instant commands:** the Render web service exposes `POST /telegram/ai-webhook` (secret `AI_REVIEW_WEBHOOK_SECRET`). It replies to the owner immediately, then starts `ai-review.yml` through `GH_DISPATCH_TOKEN` with the command as input (`AI_REVIEW_COMMAND`). Owner private chat only; only the five known commands pass a strict regex. Once this bot has a webhook, hourly `getUpdates` polling is skipped by design, because every command arrives through the webhook.
- **One-time setup (owner):** Render env `AI_REVIEW_WEBHOOK_SECRET` = random string; then `curl "https://api.telegram.org/bot<AI_REVIEW_TELEGRAM_BOT_TOKEN>/setWebhook" -d url=https://<service>.onrender.com/telegram/ai-webhook -d secret_token=<SECRET> -d 'allowed_updates=["message"]'`. Roll back with `deleteWebhook`; hourly polling resumes.
- **Not yet verified from live logs:** an end-to-end `/analyze` through Telegram. Record the result here once seen in Actions.

## Analyst mode — 2026-12-07 (supersedes the strict-validation and teaching-excerpt limits above)
- **Teaching:** the model now receives all four distilled study notes (`knowledge-base/study/notes_*.md`, 12.5k chars each max) plus the two worked "top-down" breakdown videos (`kevin-cadjpy-bd`, `kevin-eurgbp-bd`, de-duplicated transcript, 8k chars each) instead of 3k chars of three notes.
- **Own judgement:** the prompt asks for a discretionary-analyst read of Kevin's principles instead of literal pattern matching, and says not to default to WAIT when the principles are met.
- **Lenient validation:** `validate(..., lenient=True)` keeps the AI's call, entry/stop/target and its own reasoning/invalidation text. Candle claims that code cannot verify are dropped and counted; price-order, direction and in-context sanity checks still reject nonsense levels. Telegram shows "AI OPINION (shadow)", the AI reasoning labelled unverified, verified candle facts, and how many claims were dropped. The strict mode (default argument) is unchanged and still tested.
- **Not done yet:** outcome tracking (did entry/stop/target get hit) and chart-image examples from the video frames (`knowledge-base/frames/*/sheets`). Judge the AI by tracked results before trusting it; nothing here places orders.

## Results tracking — 2026-12-07
- Every delivered BUY/SELL proposal is stored in MySQL `ai_review_outcomes` (entry, stop, target, model, time). Each run (hourly and on demand) replays completed H1 bars after the proposal: entry = price touching the entry level; stop or target hit first decides WIN (+R) or LOSS (-1R). A candle that hits both stop and target counts as a LOSS (conservative). Never-triggered proposals expire after 5 days, running trades after 14.
- The owner gets a Telegram message when a proposal resolves. `/ai_stats` shows wins, losses, win rate and net R (also forwarded by the web service webhook). The hourly job now gets the CTRADER_* secrets only to refresh candles for open proposals (market data calls only).
- This is a simulation on candles, not execution: spreads, slippage and fills are not modelled. Judge the AI after 30+ resolved proposals, not before.

## Chain-driven scheduling — 2026-12-07 (replaces "4-hour reviews, hourly when watchlisted")
- The hourly job still starts every hour, but a pair is only sent to the AI when a new candle of its *focus timeframe* has closed since its last review (`focus()` / `review_due()` in `slk/ai_review.py`, zero token cost). Focus comes from the engine's own bias chain (`bias` + `entries` tables):
  - **IDLE** (no live story): the daily close, once a day.
  - **TAPPED** (higher timeframe tapped and rejected, waiting for confirmation): the close of the confirming timeframe (D story -> H4, W -> D, M -> W).
  - **CONFIRMED** (aligned): the close of the lowest timeframe an unfinished entry is being worked on (H4, H2 or H1); the confirming timeframe if no entry exists yet.
- Ended or no-trade stories are ignored. If the schedule check itself fails, it falls back to every 4 hours. `/analyze` and `/ai_review` always run immediately. `/ai_status` lists what each pair is waiting for.

## 28 FX pairs + gold — 2026-12-07
- `PAIRS` is now the engine's 28 FX pairs plus XAUUSD, so proposals accumulate faster. `plan_reviews()` picks what to review each run: most advanced stage first (CONFIRMED, then TAPPED), at most `AI_REVIEW_MAX_PER_RUN` (default 8) per run so the 15-minute job cannot overrun; the rest stay due for the next hour.
- Idle pairs outside `CORE` (GBPUSD, USDJPY, XAUUSD) are never reviewed — nothing is set up, so no tokens are spent. Core pairs keep the daily scan.
- Telegram noise: a non-core WAIT is saved to the database but not sent. Proposals (BUY/SELL), core pairs and manual `/analyze` requests are always sent.

## Independence from the engine — 2026-12-10 (supersedes every engine statement above)
- The AI no longer receives ANY trading-bot output: `packet()` carries only the pair, time and completed D/H4/H2/H1 candles. The prompts, the chat context, the study notes it reads and the Telegram message contain no engine bias, entries or agreement. `engine_alignment()`, the "Engine direction" line and the engine-disagreement trigger for the second model were removed; earlier automatic reviews are not fed back into chat either.
- The AI forms its own view from candles, the generated chart, Kevin's study notes, `knowledge-base/study/trader_corrections.md` (the trader's own corrections and worked example, read first) and, in chat, the trader's screenshots and words.
- Still engine-driven: only WHEN an automatic review runs (`focus()` / `plan_reviews()` read the bias chain to decide which pair is due). The AI never sees that. `/analyze` and `/ask` ignore it.
