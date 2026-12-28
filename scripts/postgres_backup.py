"""Create an encrypted, verified PostgreSQL custom-format backup for GitHub Actions.

Only the encrypted dump and its checksum are written to the requested output directory.
The clear dump stays inside a temporary directory and is removed on success or failure.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit


def connection_environment(source: dict[str, str], temp_dir: Path) -> tuple[dict[str, str], list[Path]]:
    """Translate DATABASE_URL and the optional CA into libpq environment values."""
    raw = (source.get("DATABASE_URL") or "").strip().strip("\"'")
    uri = urlsplit(raw)
    if uri.scheme not in {"postgres", "postgresql", "postgresql+psycopg"}:
        raise ValueError("DATABASE_URL must be a PostgreSQL connection URI")
    if not uri.hostname or not uri.path.strip("/"):
        raise ValueError("DATABASE_URL must include a host and database name")

    query = parse_qs(uri.query)
    env = os.environ.copy()
    for secret_name in ("DATABASE_URL", "DATABASE_PASSWORD", "DATABASE_CA", "DB_BACKUP_PASSPHRASE"):
        env.pop(secret_name, None)
    env.update({
        "PGHOST": uri.hostname,
        "PGPORT": str(uri.port or 5432),
        "PGDATABASE": unquote(uri.path.lstrip("/")),
        "PGUSER": unquote(uri.username or ""),
        "PGPASSWORD": source.get("DATABASE_PASSWORD") or unquote(uri.password or ""),
        "PGAPPNAME": "slk-weekly-postgres-backup",
        "PGCONNECT_TIMEOUT": "20",
    })
    sslmode = (query.get("sslmode") or ["require"])[-1]
    ca = (source.get("DATABASE_CA") or "").strip()
    cleanup: list[Path] = []
    if ca:
        if "-----BEGIN CERTIFICATE-----" in ca:
            cert = temp_dir / "database-ca.pem"
            cert.write_text(ca + ("\n" if not ca.endswith("\n") else ""), encoding="utf-8")
            cert.chmod(0o600)
            cleanup.append(cert)
        else:
            cert = Path(ca).expanduser()
            if not cert.is_file():
                raise ValueError("DATABASE_CA is neither a PEM certificate nor a readable certificate file")
        env["PGSSLROOTCERT"] = str(cert)
        env["PGSSLMODE"] = "verify-full"
    else:
        if sslmode not in {"require", "verify-ca", "verify-full"}:
            raise ValueError("DATABASE_URL must use encrypted PostgreSQL connections")
        env["PGSSLMODE"] = sslmode
        sslrootcert = (query.get("sslrootcert") or [""])[-1]
        if sslrootcert:
            env["PGSSLROOTCERT"] = sslrootcert
    return env, cleanup


def _run(args: list[str], *, env: dict[str, str], stdin: bytes | None = None) -> None:
    result = subprocess.run(args, env=env, input=stdin, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, check=False)
    if result.returncode:
        raise RuntimeError(f"{Path(args[0]).name} failed (exit {result.returncode})")


def create_backup(output_dir: Path, source: dict[str, str] | None = None) -> Path:
    source = os.environ if source is None else source
    passphrase = (source.get("DB_BACKUP_PASSPHRASE") or "").strip()
    if len(passphrase) < 24:
        raise ValueError("Set DB_BACKUP_PASSPHRASE to a password-manager generated secret of at least 24 characters")
    for program in ("pg_dump", "pg_restore", "gpg"):
        if not shutil.which(program):
            raise RuntimeError(f"Required backup program is not installed: {program}")

    output_dir.mkdir(parents=True, exist_ok=True)
    output_dir = output_dir.resolve()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    encrypted = output_dir / f"slk-postgres-{stamp}.dump.gpg"
    try:
        with tempfile.TemporaryDirectory(prefix="slk-pg-backup-") as temp:
            temp_path = Path(temp)
            env, _ = connection_environment(source, temp_path)
            clear_dump = temp_path / "database.dump"
            _run(["pg_dump", "--format=custom", "--no-owner", "--no-acl", "--file", str(clear_dump)], env=env)
            if not clear_dump.is_file() or clear_dump.stat().st_size < 128:
                raise RuntimeError("pg_dump produced an empty or incomplete archive")
            _run(["pg_restore", "--list", str(clear_dump)], env=env)

            gpg = ["gpg", "--batch", "--yes", "--pinentry-mode", "loopback", "--passphrase-fd", "0"]
            secret_input = passphrase.encode("utf-8") + b"\n"
            _run(gpg + ["--symmetric", "--cipher-algo", "AES256", "--output", str(encrypted), str(clear_dump)],
                 env=env, stdin=secret_input)
            if not encrypted.is_file() or encrypted.stat().st_size < 128:
                raise RuntimeError("GPG produced an empty encrypted backup")

            restored = temp_path / "verified.dump"
            _run(gpg + ["--decrypt", "--output", str(restored), str(encrypted)],
                 env=env, stdin=secret_input)
            _run(["pg_restore", "--list", str(restored)], env=env)
    except Exception:
        encrypted.unlink(missing_ok=True)
        raise

    digest = hashlib.sha256()
    with encrypted.open("rb") as cipher:
        for chunk in iter(lambda: cipher.read(1024 * 1024), b""):
            digest.update(chunk)
    digest = digest.hexdigest()
    checksum = encrypted.with_suffix(encrypted.suffix + ".sha256")
    checksum.write_text(f"{digest}  {encrypted.name}\n", encoding="ascii")
    checksum.chmod(0o600)
    encrypted.chmod(0o600)
    print(f"Encrypted PostgreSQL backup verified: {encrypted.name} ({encrypted.stat().st_size} bytes)")
    print(f"SHA-256: {digest}")
    return encrypted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("backup-output"))
    args = parser.parse_args()
    try:
        create_backup(args.output_dir)
    except Exception as exc:
        print(f"Backup failed: {type(exc).__name__}: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
