# Automatic mini-app RR recovery

Connected to existing cron-job.org -> Render /cron/tick -> SLK live bias workflow on claude-kevin-king. No new scheduler or default-branch change. Separate study-recovery job follows successful live job. Owner study only; no notifications or broker orders. Up to3 due records,180-second soft budget,240-second process limit,7-minute job cap. Continue-on-error isolates recovery failure.

Per-study retry fingerprint and attempt time saved in settings; ordinary unchanged failures retry after24hours, time-budget/interruption after1hour. Oldest attempt first prevents starvation. Validated minute files retained in separate Actions cache and checked against frozen H1 on reuse. If cache disappears, data is fetched and validated again. Temporary files/audits retained7days.

Only exact original H1 history hash, reproduced saved observation and a provable closed M1 outcome permit a DB update. Entry/SL/TP/cost/calendar immutable. Compare-and-swap prevents overwriting concurrently updated rows. Old observation and recovery events retained. Existing missing-history quarantine is not bypassed. Same-minute collisions remain unknown. This does not certify strategy profitability or apply annual-backtest refinements to unrelated records.

Local15 targeted tests passed, including cached minute validation, retry policy, fingerprint and outcome invariants. First automatic cron execution must be verified separately. User authorized integration into the regular cron workflow.
