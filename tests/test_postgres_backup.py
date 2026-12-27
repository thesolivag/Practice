import hashlib
import subprocess

import pytest

from scripts import postgres_backup as backup


def test_connection_environment_decodes_uri_and_verifies_ca(tmp_path):
    env, cleanup = backup.connection_environment({
        "DATABASE_URL": "postgresql://backup:p%40ss@db.example:5433/slk?sslmode=require",
        "DATABASE_CA": "-----BEGIN CERTIFICATE-----\nlocal-ca\n-----END CERTIFICATE-----",
    }, tmp_path)
    assert env["PGHOST"] == "db.example"
    assert env["PGPORT"] == "5433"
    assert env["PGDATABASE"] == "slk"
    assert env["PGUSER"] == "backup"
    assert env["PGPASSWORD"] == "p@ss"
    assert env["PGSSLMODE"] == "verify-full"
    assert env["PGSSLROOTCERT"] == str(cleanup[0])
    assert cleanup[0].read_text().startswith("-----BEGIN CERTIFICATE-----")


def test_connection_environment_rejects_non_postgres_and_unencrypted_urls(tmp_path):
    with pytest.raises(ValueError, match="PostgreSQL"):
        backup.connection_environment({"DATABASE_URL": "mysql://host/db"}, tmp_path)
    with pytest.raises(ValueError, match="encrypted"):
        backup.connection_environment({"DATABASE_URL": "postgresql://host/db?sslmode=disable"}, tmp_path)


def test_encrypted_backup_round_trips_and_keeps_plain_dump_temporary(tmp_path, monkeypatch):
    monkeypatch.setattr(backup.shutil, "which", lambda name: f"/usr/bin/{name}")
    seen = []

    def fake_run(args, *, env, input=None, stdout=None, stderr=None, check=False):
        args = list(args)
        seen.append((args, env.copy(), input))
        if args[0] == "pg_dump":
            destination = args[args.index("--file") + 1]
            open(destination, "wb").write(b"custom pg dump archive" * 20)
        elif args[0] == "gpg":
            destination = args[args.index("--output") + 1]
            if "--symmetric" in args:
                open(destination, "wb").write(b"encrypted" * 32)
            else:
                open(destination, "wb").write(b"custom pg dump archive" * 20)
        return subprocess.CompletedProcess(args, 0, b"", b"")

    monkeypatch.setattr(backup.subprocess, "run", fake_run)
    out = tmp_path / "artifact"
    created = backup.create_backup(out, {
        "DATABASE_URL": "postgresql://u:p%40ss@db.example:5432/slk?sslmode=require",
        "DB_BACKUP_PASSPHRASE": "random-password-manager-secret-123456",
    })
    assert created.suffix == ".gpg"
    assert created.read_bytes() == b"encrypted" * 32
    checksum = created.with_suffix(".gpg.sha256").read_text().split()
    assert checksum == [hashlib.sha256(b"encrypted" * 32).hexdigest(), created.name]
    assert sorted(p.name for p in out.iterdir()) == sorted([created.name, created.name + ".sha256"])
    assert len([x for x in seen if x[0][0] == "pg_restore"]) == 2
    assert all(x[2] == b"random-password-manager-secret-123456\n" for x in seen if x[0][0] == "gpg")
    assert all(x[1]["PGSSLMODE"] == "require" for x in seen)
    assert all("DB_BACKUP_PASSPHRASE" not in x[1] and "DATABASE_URL" not in x[1] for x in seen)


def test_backup_requires_a_long_encryption_secret_before_dump(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(backup.shutil, "which", lambda name: called.append(name) or "/bin/" + name)
    with pytest.raises(ValueError, match="DB_BACKUP_PASSPHRASE"):
        backup.create_backup(tmp_path, {"DATABASE_URL": "postgresql://host/db", "DB_BACKUP_PASSPHRASE": "short"})
    assert called == []
