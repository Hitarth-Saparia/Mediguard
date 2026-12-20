#!/usr/bin/env python3
"""
Lightweight versioned SQL migration runner for MediGuard AI.
Tracks applied migration files in the `schema_migrations` table.

Usage:
    cd backend
    python migrate.py
"""

from pathlib import Path
import sys
from config import get_db

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def _ensure_migrations_table(db):
    c = db.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version    VARCHAR(255) PRIMARY KEY,
            applied_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.commit()


def _get_applied_versions(db) -> set[str]:
    c = db.cursor()
    c.execute("SELECT version FROM schema_migrations")
    return {row[0] for row in c.fetchall()}


def _split_sql_statements(sql_text: str) -> list[str]:
    statements = []
    for raw in sql_text.split(";"):
        lines = [ln for ln in raw.splitlines() if not ln.strip().startswith("--")]
        stmt = "\n".join(lines).strip()
        if stmt:
            statements.append(stmt)
    return statements


def run_migrations(db=None) -> list[str]:
    """Apply all pending .sql files in backend/migrations/ in sorted order."""
    owns_db = db is None
    if owns_db:
        db = get_db()

    applied_now: list[str] = []
    try:
        _ensure_migrations_table(db)
        applied = _get_applied_versions(db)

        if not MIGRATIONS_DIR.exists():
            return applied_now

        sql_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
        c = db.cursor()
        for path in sql_files:
            version = path.name
            if version in applied:
                continue
            sql_text = path.read_text(encoding="utf-8")
            for stmt in _split_sql_statements(sql_text):
                c.execute(stmt)
            c.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
            db.commit()
            applied_now.append(version)
            print(f"✅ Applied migration: {version}")

        if not applied_now:
            print("ℹ️  No pending migrations.")
        return applied_now
    finally:
        if owns_db and db:
            db.close()


def main():
    try:
        run_migrations()
    except Exception as exc:
        print(f"❌ Migration failed: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
