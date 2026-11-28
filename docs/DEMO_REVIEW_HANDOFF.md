# Verified operational status — 2026-11-28

- Hosted app verified at commit41016c38bfdfcba433d5a40abe62e12b1152df20 with demo_review=true; static review script served and API requires authentication.
- Enable workflow46074240705 succeeded:39CI tests passed, expected demo account verified, saved risk0.5%, maximum1open/pending, demo_execution_enabled=on.
- First subsequent production scan46074240807 succeeded. Its Reconcile and execute owner demo step completed at2026-11-27T22:06:25UTC with enabled=true, open=0,pending=0. It did not report waiting for a policy scan or a submitted order.
- Mobile browser test passed chart display, timeframe change, appended proposed-stop review and preservation of original SL.
- No demo fill is claimed. The normal hourly cron handles future eligible entries and reconciliation; FX market closure does not create a trade.
- Demo 20-pip cap is bypassed via explicit structural-stop policy; the legacy displayed max_stop_pips setting remains20 for other paths. Structural stop policy is provisional, not a declaration of complete source-model fidelity.
- Actual fills and closure data are still to be observed in this deployment. Deal-history bounds, CFD conversion availability, broker minimum volume and user kill switch can prevent trading; these are not automatically bypassed.

The deployment status paragraphs below are retained as chronological handoff history; this verified status supersedes their queued/staged statements.

# Deployment update — 2026-11-27

This section supersedes the staged status below. Implementation now includes `slk/demo_execution.py`, cron integration in `.github/workflows/live.yml`, and a gated bootstrap `.github/workflows/demo-enable.yml`. Hosted deployment confirmed at commit e269b42d085c1bf03d8e09fd9054f20b272a98e5 through `/version` (`demo_review:true`), `/static/demo_review.js` (200), and the protected API (403 without credentials). Enable workflow46073574709 is pending behind the serialized live run at the time of this update; verify its completion before claiming orders are enabled.

Read-only GitHub inspection46072894787 verified expected demo login, is_live=False, saved0.5%risk, no positions/pending orders, kill switch off. Max open/pending is conservatively1 (`demo_max_open`). Execution is owner-only, explicit `demo_execution_enabled=on`; existing `auto_trade=off` is not repurposed. Disable new demo orders with `demo_execution_enabled=off` or normal kill_switch=on. Existing pending broker orders expire after2hours; disabling new orders is NOT cancellation of already accepted orders.

No forced test trade: only fresh PENDING entries created after enable, confirmed eligible bias, valid limit on the correct side of current quote. Target is the existing story TP2. Order sizing uses broker volume constraints and verified quote-to-deposit conversion, rounding down. Structural risk excludes unknown slippage/fees. Missing conversion or below-minimum size means skip, not guessed sizing. Demo policy retains trigger formation extreme plus configured buffer and removes20pip cutoff/head-based substitution; it is provisional for chart review, not a source-validated universal Kevin rule. Direct QM remains disabled in favor of trigger route. Unsupported entry/trigger distinctions in the audit remain research work.

`demo_execution_orders` records durable pre-send claims, frozen plans and broker acknowledgements. Ambiguous sends block new exposure rather than retrying. `demo_review_state` stores latest broker state/charts, separate from original evidence and reviews. Reconciliation runs with hourly live workflow. Seven-day bounded broker deal history resolves full closes when complete; missing/truncated history is labeled unresolved, never manufactured. Chart history contains21days of closed H1/H2/H4/D candles; UI supports pan/zoom and timeframe switching. Actual candle capture and broker-reconciliation are implemented; earlier-history pagination beyond that window is not implemented. Reviews are append-only and never amend actual broker orders.

Validation:37tests passed,1existing test skipped locally; JS syntax checks passed. This is not an assertion that a demo fill has already occurred. First fill will appear after the next reconciliation. Source fixtures/QM enumeration tests remain under research/qm_validation.

## Historical handoff (pre-integration; retained for provenance)

# Kevin demo review handoff — 2026-11-27

## Status and user intent

User authorized preparing cTrader DEMO observation and mini-app chart reviews, notes, proposed entry/SL/TP adjustments, and durable handoff. No real-money trading is authorized. This package is staged, not deployed, and places no orders. The risk per trade and maximum simultaneous open trades were requested and remain unconfirmed. Never reuse the password posted in chat; use existing managed broker credentials.

The new Demo review tab is a review surface for broker-verified execution snapshots, not the existing paper entries. It must not relabel a paper result as a demo fill. No snapshots have been imported by this change. The current live.py inspection found entry alerts but no order-placement call; an execution/reconciliation adapter still needs inspection and wiring before enabling demo.

## Durable storage and implementation

- `webapp/demo_review.py`: authenticated per-user routes, snapshot capture contract, schema.
- `demo_review_trades` database table: immutable first execution snapshot keyed by user/account/broker position. Contains original entry, SL, TP, model and revision, optional decision reasons and chart candles.
- `demo_trade_reviews` database table: append-only reviews with timestamp, verdict, notes, proposed entry, proposed stop, proposed target. Never overwrites the execution snapshot. Proposed changes do not amend broker orders.
- `webapp/static/demo_review.js`: Demo review tab, captured candles by timeframe, original and suggested level overlays, review history.
- `tests/test_demo_review.py`: demo-only capture, duplicate preservation, user isolation, append-only review, malformed-price tests.
- `research/qm_validation/`: source evidence and isolated trigger enumeration regression fix. Not integrated into production strategy.

Both tables use explicit authenticated user IDs. The normal schema startup creates them. Do not store review notes or account secrets in GitHub. Export per-user records from the database for future analysis, retaining IDs, timestamps, original snapshot, model revision and all review versions. Review suggestions are hypotheses, not retrospectively improved historical executions.

## Broker adapter contract — not wired yet

Call `demo_review.capture(db, user_id, account, snapshot)` only after authenticated broker confirmation. `account` must include broker-derived `id` and boolean `is_live=False`; a configured string "demo" alone is not proof. Snapshot fields: pair, side, actual entry, original stop, target, opened_at (UTC), model, model_version (commit/config fingerprint), timeframe, broker_position_id. Optional: stop_reason, stop_candle_time, entry_reason, source_entry_id, price_basis and candles.

`candles` is a mapping of H1/H2/H4/D to chronological Lightweight Charts OHLC rows `{time: unix_seconds,open,high,low,close}`. Capture enough prior context for review. Without captured candles the UI explicitly says they are unavailable. This version displays a frozen execution snapshot, not continuously refreshed broker status. Continuous reconciliation, earlier-candle loading, pending-order lifecycle and broker amendments are still to be built/tested. Never label this scaffold a running demo.

## Strategy audit: known discrepancies, not resolved defaults

Three independent agents checked source frames/transcripts and code. Current production `slk/entry.py` was fetched and confirmed to contain the audited assumptions.

1. Entry-4 887.8–968.3s: shoulder and neck distinct; teacher explicitly selects shoulder. Direct code selects neck.
2. Entry-4 1662–1787s: preferred H4 QM reaction then H1 break; direct limit occasional. Weekly recap 1405–1483.9s supports H2 when H1 has no setup. Story ladder currently can clamp the trigger to H2/H4.
3. Head-first/fixed18 fallback is not supported by these sources. Entry3 247–385s discusses structural invalidation vs a particular rejection candle. Identifying that candle automatically remains unvalidated.
4. User rejects the arbitrary 20-pip cutoff. It is a software preference, not established universal Kevin teaching. Do NOT silently tighten a structural stop to pass a cap. For demo, retain an explicit structural stop, size volume to confirmed money risk, and reject only with a recorded broker/risk reason. This policy correction is NOT yet integrated; existing production max_stop_pips remains unchanged.
5. Candidate enumeration fix sorts triggers by completion time and continues after rejected setups. Original failed six of ten mirrored regressions; isolated candidate passed ten. These are control-flow checks, not validation of the strategy or stop rule.
6. Weekly-recap1340s position-tool labels are inconsistent during dragging. Do not treat that frame as an exact numerical fixture. EURAUD1320s shows entry1.67481/SL1.67668 (18.7pips). GBPAUD1440s demonstrates lower-timeframe confirmation in QM context, not proof of direct-QM stop placement.

## Previous experiment — do not confuse with demo performance

GitHub run45911127321: 28FX pairs H2/H4, Jan1–Nov7 2026, 17,247 structural opportunities. No Kevin bias/QM/portfolio constraints, no costs; fixed experimental target. Breakout-wick gross resolved-only result +870.28R with3031unknowns. This does not establish profitability or faithful full Kevin modeling.

## Required before enabling orders

1. Obtain risk per trade/max open count and verify OAuth-selected account is the user's DEMO account.
2. Select and name provisional entry/stop policy explicitly; remove unsupported cap-based substitution in the demo path; preserve source decision metadata.
3. Connect execution with broker volume/step constraints, structural stop risk sizing, idempotent order keys, one-active-setup deduplication, kill switch and reconciliation. Capture actual broker acknowledgements/fills and chart context.
4. Deploy review UI/API/schema and verify signed-in user isolation, mobile charts, writes, restart persistence and captured demo trade end-to-end.
5. Observe and annotate original trades. Do not change a historical trade to match a later user correction. Version future strategy changes and test separately.

No production deployment, broker order, Telegram message or account setting change was performed by this package.
