# Strategy demo accounts

The Practice `claude-kevin-king` branch now saves three authenticated, distinct cTrader demo account identities in the private setting `demo_strategy_accounts_v1`:

| Strategy | Actions secret |
| --- | --- |
| Kevin King continuation / QMR | `CTRADER_KK_ACCOUNT_ID` |
| Bishop standalone | `CTRADER_BISHOP_STANDALONE_ACCOUNT_ID` |
| Bishop aligned with KK | `CTRADER_BISHOP_ALIGNED_ACCOUNT_ID` |

The existing shared OAuth pair in PostgreSQL covers these accounts. Authentication resolves either login or ctid ID and stores the broker's ctid ID, after refusing live accounts and duplicate account assignments. Each route uses 1% of that account's actual balance, converted into its deposit currency and rounded down to the broker's volume step. $100,000 USD therefore supplies a $1,000 price-to-stop budget, excluding fees, gaps and slippage. The initial exposure cap is one open position or pending order per account; other existing account exposure counts toward the cap.

Installation submits no orders. It validates identities and enables the dedicated demo registry; source signals remain paper observations. The hourly live workflow calls the demo executor after the signal scans. The global kill switch and database recovery gate stop trading. Explicit installation releases the migration kill switch only after recovery completes, every configured account is broker-verified as demo, Drake contains demo accounts only, and general automatic trading is off. General automatic trading stays off. No live account is permitted. The old hardcoded login and unconditional paper-only return are replaced by explicit, durable demo configuration; without configuration the executor stays disabled.

Only pending signals created after each account's activation and within the last two hours are candidates. Limits that have already been passed are skipped. Bishop routing preserves the source payload's `notification_mode`; current new Bishop signals require the scanner's existing confirmed-web-bias gate, so the standalone account cannot invent missing standalone setups. Deriv signals are never sent to IC Markets. Installing accounts does not change strategy definitions.

Claims are recorded before sending, keyed by account, strategy and source signal. Ambiguous submissions block new exposure on that account until reconciled. Broker deals, rather than simulated paper outcomes, determine closed results. A new `demo_account_review_state` table keys state by user, account and broker position; the prior table is preserved for legacy evidence. The review UI groups results by strategy account plus entry model. Small-stop TP/SL classification uses the stored price tick; ambiguous exits remain Unknown or Other.

## Drake

`scripts/restore_drake_accounts.py` restores only a missing `drake_accounts` setting. It checks broker orders carrying the DRAKE label against the previously saved broker position IDs. It refuses ambiguity, live accounts, and the three new dedicated strategy accounts. Existing registry changes are preserved. Because old per-account overrides are unavailable, a restored demo account inherits the saved Drake bot risk and uses the executor's original default maximum of one lot. This does not claim to recover lost overrides. The recovery command opens no orders.

## Verification

`Strategy demo accounts and Drake recovery` runs routing, evidence, token-lock and real PostgreSQL contract checks against a disposable service before touching production account configuration. Its configuration step authenticates all three routes, recovers Drake, and runs reconciliation with new submissions disabled. Existing broker orders and positions remain governed by their broker SL/TP.
