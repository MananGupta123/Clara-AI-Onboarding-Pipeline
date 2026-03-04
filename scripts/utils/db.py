from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from .file_io import utc_now_iso

DEFAULT_DB_PATH = Path("db/clara.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS accounts (
    account_id TEXT PRIMARY KEY,
    company_name TEXT NOT NULL,
    current_version TEXT DEFAULT 'v1',
    status TEXT DEFAULT 'demo_processed',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS processing_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    pipeline TEXT NOT NULL,
    version TEXT NOT NULL,
    source_file TEXT NOT NULL,
    status TEXT NOT NULL,
    error_message TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id)
);

CREATE TABLE IF NOT EXISTS changelog (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    field_path TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    change_type TEXT NOT NULL,
    reason TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id)
);
"""


def _connect(db_path: str | Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | Path = DEFAULT_DB_PATH) -> None:
    with _connect(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.commit()


def upsert_account(
    account_id: str,
    company_name: str,
    *,
    current_version: str = "v1",
    status: str = "demo_processed",
    db_path: str | Path = DEFAULT_DB_PATH,
) -> None:
    now = utc_now_iso()
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO accounts (account_id, company_name, current_version, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(account_id) DO UPDATE SET
                company_name = excluded.company_name,
                current_version = excluded.current_version,
                status = excluded.status,
                updated_at = excluded.updated_at
            """,
            (account_id, company_name, current_version, status, now, now),
        )
        conn.commit()


def update_account_version(
    account_id: str,
    *,
    current_version: str,
    status: str,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> None:
    now = utc_now_iso()
    with _connect(db_path) as conn:
        conn.execute(
            """
            UPDATE accounts
            SET current_version = ?, status = ?, updated_at = ?
            WHERE account_id = ?
            """,
            (current_version, status, now, account_id),
        )
        conn.commit()


def log_processing_start(
    account_id: str,
    *,
    pipeline: str,
    version: str,
    source_file: str,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> int:
    started_at = utc_now_iso()
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO processing_log (account_id, pipeline, version, source_file, status, started_at)
            VALUES (?, ?, ?, ?, 'started', ?)
            """,
            (account_id, pipeline, version, source_file, started_at),
        )
        conn.commit()
        return int(cursor.lastrowid)


def log_processing_end(
    log_id: int,
    *,
    status: str,
    error_message: str | None = None,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            """
            UPDATE processing_log
            SET status = ?, error_message = ?, completed_at = ?
            WHERE id = ?
            """,
            (status, error_message, utc_now_iso(), log_id),
        )
        conn.commit()


def insert_changelog_entries(
    account_id: str,
    entries: list[dict[str, Any]],
    *,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> None:
    if not entries:
        return

    rows = [
        (
            account_id,
            str(item.get("field") or item.get("field_path")),
            _stringify(item.get("old_value")),
            _stringify(item.get("new_value")),
            str(item.get("change_type", "modified")),
            _stringify(item.get("reason")),
            utc_now_iso(),
        )
        for item in entries
    ]

    with _connect(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO changelog (account_id, field_path, old_value, new_value, change_type, reason, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()


def list_accounts(db_path: str | Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT account_id, company_name, current_version, status, created_at, updated_at
            FROM accounts
            ORDER BY updated_at DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def _stringify(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return str(value)
