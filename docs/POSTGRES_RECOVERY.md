# Restore the platform with Aiven PostgreSQL

This creates fresh tables. It does not recover the lost MySQL rows. The existing
research archive remains in GitHub; do not load it into the free live database.
CISD work remains paused and is not part of this migration.

## Connection settings

Use the new Aiven **PostgreSQL service URI**, not the old MySQL address:

`postgresql://USER:PASSWORD@HOST:PORT/defaultdb?sslmode=require`

Copy Aiven's URI intact, including its port and URL-encoded password. Store it as
`DATABASE_URL` in **both Render Environment and GitHub Actions secrets**. Never
commit it, paste it into a workflow, or share it in chat.

Replace `DATABASE_CA` in both places with the CA certificate from the new service
(or remove the old value until you have the new CA). With a CA, connections use
`verify-full`; without one they use the URI's `sslmode` (default `require`). Never
use `sslmode=disable` for Aiven; that value is for localhost tests only.

Remove the old MySQL `DATABASE_PASSWORD` setting. PostgreSQL uses the password
inside its URI; the old override is deliberately ignored.

Keep Telegram and broker secrets unchanged. A lost database may have contained
newer rotated cTrader tokens than the secrets: if broker authentication fails,
reauthorize cTrader and update the token pair together. Do not assume old refresh
tokens are still usable.

## First startup

1. Deploy this revision to Render and use the same revision for Actions. Keep the
   existing Docker settings; the web requirements now include psycopg.
2. Run **Database recovery → init** on the migration branch/revision, or run
   `python -m slk.recovery init` in a secure shell with the new environment.
   Initialization is repeatable and keeps existing rows. It adds the core,
   tenant, browser, alert, journal, replay and optional paper-study tables.
3. Open the Telegram Mini App. Accounts register again through verified Telegram
   login. Set your pairs and preferences again. Starter pairs are EURUSD, GBPUSD,
   USDJPY and display timezone is Africa/Lagos. These are defaults, not recovered
   preferences. Browser/extension sessions must be paired again.
4. Verify chart data and save/read settings. Run **SLK live bias** once to rebuild
   current market state. Recovery suppresses signal/news/AI delivery; automatic
   trading stays off and the kill switch stays on.
5. Check that the live run completed successfully for your selected pairs. Then
   run **Database recovery → complete**. It refuses without a successful scan
   after initialization. Pending manual watches are expired and unsent Bishop
   messages discarded; queued AI reviews are suppressed so they cannot be delivered late. Recreate watches after
   this step. It does not enable automatic trading or clear the kill switch.
6. Resume the external cron timers. `/api/recovery` (authenticated) reports whether
   notifications remain paused. `python -m slk.recovery status` also checks it.

The separate alignment Telegram bot's subscriptions/webhook secret were managed
by its own runner and are not reconstructed from memory. Reinitialize that runner
separately if it was in use; this migration does not enable it or fabricate its
subscribers or webhook credentials.

## What was not recovered

Old journal entries, settings, alerts, browser sessions, delivery history and
live/paper trade rows were not found in a complete backup. Generated market
state is a rebuild, not restored history. No broker positions are reconstructed
or traded by database initialization. The 196,161 research records in GitHub
remain archived separately.

## Backups

The `Weekend PostgreSQL backup` workflow runs Sunday at 03:00 Africa/Lagos and
supports manual runs. It uploads an encrypted `pg_dump` artifact with a 90-day
retention window; set `DB_BACKUP_PASSPHRASE` in Actions secrets before the first
run. The dump includes private settings and may include broker tokens, so do not
upload a clear dump or commit it to this public repository. Download artifacts
to separate storage for longer retention. Restore and verification steps are in
[`POSTGRES_BACKUPS.md`](POSTGRES_BACKUPS.md). This does not bypass Aiven plan
limits or include PostgreSQL server roles.

## Validation

`SLK_TEST_POSTGRES` must refer to a disposable database. The PostgreSQL workflow
runs real transaction, tenant isolation, browser login, alert lifecycle, replay,
OAuth serialization, duplicate handling, JSON and recovery tests. MySQL support
and its existing workflow remain available for rollback.
