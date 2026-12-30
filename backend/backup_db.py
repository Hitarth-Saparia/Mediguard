#!/usr/bin/env python3
"""
Automated MySQL backup script for MediGuard AI (Day 10).
Creates a timestamped gzipped SQL dump, optionally encrypts with GPG
if BACKUP_GPG_PASSPHRASE is set, and prunes backups older than BACKUP_RETENTION_DAYS.

Usage:
    cd backend
    python backup_db.py
"""

import datetime
import gzip
import os
import shutil
import subprocess
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "mediguard")
BACKUP_DIR = Path(os.getenv("BACKUP_DIR", Path(__file__).resolve().parent / "backups"))
RETENTION_DAYS = int(os.getenv("BACKUP_RETENTION_DAYS", "14"))
GPG_PASSPHRASE = os.getenv("BACKUP_GPG_PASSPHRASE", "").strip()


def prune_old_backups(backup_dir: Path, retention_days: int) -> int:
    cutoff = datetime.datetime.now(datetime.timezone.utc).timestamp() - (retention_days * 86400)
    removed = 0
    for f in backup_dir.glob(f"{DB_NAME}_*.sql.gz*"):
        if f.stat().st_mtime < cutoff:
            f.unlink(missing_ok=True)
            removed += 1
    return removed


def run_backup() -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
    gz_path = BACKUP_DIR / f"{DB_NAME}_{ts}.sql.gz"

    mysqldump = shutil.which("mysqldump") or "/usr/local/mysql/bin/mysqldump"
    if not Path(mysqldump).exists():
        raise FileNotFoundError("mysqldump binary not found. Install MySQL client tools.")

    env = os.environ.copy()
    if DB_PASSWORD:
        env["MYSQL_PWD"] = DB_PASSWORD

    cmd = [
        mysqldump,
        f"--host={DB_HOST}",
        f"--user={DB_USER}",
        "--single-transaction",
        "--quick",
        DB_NAME,
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    with gzip.open(gz_path, "wb") as out_f:
        assert proc.stdout is not None
        shutil.copyfileobj(proc.stdout, out_f)
    _, stderr = proc.communicate()
    if proc.returncode != 0:
        gz_path.unlink(missing_ok=True)
        raise RuntimeError(f"mysqldump failed: {stderr.decode(errors='replace').strip()}")

    final_path = gz_path
    if GPG_PASSPHRASE:
        gpg = shutil.which("gpg")
        if not gpg:
            raise FileNotFoundError("BACKUP_GPG_PASSPHRASE is set, but gpg is not installed.")
        enc_path = gz_path.with_suffix(gz_path.suffix + ".gpg")
        res = subprocess.run(
            [
                gpg, "--batch", "--yes", "--symmetric",
                "--cipher-algo", "AES256",
                "--passphrase-fd", "0",
                "--output", str(enc_path),
                str(gz_path),
            ],
            input=(GPG_PASSPHRASE + "\n").encode("utf-8"),
            capture_output=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"gpg encryption failed: {res.stderr.decode(errors='replace').strip()}")
        gz_path.unlink(missing_ok=True)
        final_path = enc_path

    pruned = prune_old_backups(BACKUP_DIR, RETENTION_DAYS)
    print(f"✅ Backup created: {final_path} (pruned {pruned} old backup(s))")
    return final_path


def main():
    try:
        run_backup()
    except Exception as exc:
        print(f"❌ Backup failed: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
