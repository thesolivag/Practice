# PostgreSQL backup and restore

The `Weekend PostgreSQL backup` workflow runs every Sunday at 03:00 Africa/Lagos
time and can also be started manually. It takes a custom-format `pg_dump`, checks
the archive, encrypts it with GPG AES-256, decrypts it again on the runner, and
checks the restored archive before upload. The workflow uploads only the encrypted
dump and its SHA-256 checksum. The unencrypted dump is kept in a temporary folder
and removed when the job exits.

## One-time setup

1. In a password manager, generate a unique random passphrase of at least 24
   characters. Save it somewhere you can recover it even if GitHub is unavailable.
2. In GitHub, open **Settings → Secrets and variables → Actions → New repository
   secret**. Add `DB_BACKUP_PASSPHRASE` with that passphrase. Do not paste it into
   chat or commit it. The workflow also needs the existing `DATABASE_URL` and,
   when the provider requires its CA, `DATABASE_CA` secrets.
3. Run **Actions → Weekend PostgreSQL backup → Run workflow** once. Confirm the
   run succeeds and download its artifact. Keep the `.dump.gpg` and `.sha256`
   files in your own storage. GitHub deletes each artifact after 90 days, so the
   workflow provides a rolling set of roughly 13 weekly copies; it is not a
   permanent archive by itself.

The repo is public, so a database dump is never uploaded in clear text. Keep the
passphrase outside GitHub as well as in the Actions secret. Anyone with both an
artifact and the passphrase can read the full database, including private settings
and account records.

## Restore on PostgreSQL

Install PostgreSQL client tools and GPG on the restore computer. Download the
encrypted artifact and verify its checksum first:

```sh
sha256sum -c slk-postgres-YYYYMMDDTHHMMSSZ.dump.gpg.sha256
gpg --output slk-postgres.dump --decrypt slk-postgres-YYYYMMDDTHHMMSSZ.dump.gpg
pg_restore --list slk-postgres.dump
```

GPG prompts for `DB_BACKUP_PASSPHRASE`. Restore into a separate empty PostgreSQL
database first, then point the app at that restored database after reviewing it:

```sh
pg_restore --no-owner --no-acl --dbname "$DATABASE_URL" slk-postgres.dump
```

For Windows, use Gpg4win and PostgreSQL command-line tools; run `gpg --output
slk-postgres.dump --decrypt <backup-file>` and then `pg_restore --list
slk-postgres.dump` from PowerShell. Do not restore over the current database as a
first check.

The archive contains the database's schemas and rows. It does not include provider
account credentials, PostgreSQL server roles, or any database data created after
the backup timestamp.
