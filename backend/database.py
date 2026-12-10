"""SQLite persistence layer for code history and non-secret app preferences."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import get_settings
from schemas import HistoryEntry


def _get_connection() -> sqlite3.Connection:
    settings = get_settings()
    db_path = Path(settings.sqlite_db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create tables if they do not exist."""
    with _get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS code_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                language TEXT NOT NULL,
                code TEXT NOT NULL,
                summary TEXT NOT NULL,
                analysis_payload TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_preferences (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.commit()


def check_db_ready() -> bool:
    try:
        init_db()
        with _get_connection() as conn:
            conn.execute("SELECT 1").fetchone()
        return True
    except sqlite3.Error:
        return False


def create_history_entry(
    language: str,
    code: str,
    summary: str,
    title: Optional[str] = None,
    analysis_payload: Optional[Dict[str, Any]] = None,
) -> HistoryEntry:
    init_db()
    created_at = datetime.now(timezone.utc).isoformat()
    resolved_title = (title or "").strip() or _derive_title(code, language)
    payload_json = json.dumps(analysis_payload) if analysis_payload is not None else None

    with _get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO code_history (title, language, code, summary, analysis_payload, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (resolved_title, language, code, summary, payload_json, created_at),
        )
        conn.commit()
        entry_id = int(cursor.lastrowid)

    return HistoryEntry(
        id=entry_id,
        title=resolved_title,
        language=language,  # type: ignore[arg-type]
        code=code,
        summary=summary,
        analysis_payload=analysis_payload,
        created_at=created_at,
    )


def list_history_entries(limit: int = 50) -> List[HistoryEntry]:
    init_db()
    with _get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, title, language, code, summary, analysis_payload, created_at
            FROM code_history
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    results: List[HistoryEntry] = []
    for row in rows:
        payload = None
        if row["analysis_payload"]:
            try:
                payload = json.loads(row["analysis_payload"])
            except json.JSONDecodeError:
                payload = None
        results.append(
            HistoryEntry(
                id=row["id"],
                title=row["title"],
                language=row["language"],
                code=row["code"],
                summary=row["summary"],
                analysis_payload=payload,
                created_at=row["created_at"],
            )
        )
    return results


def delete_history_entry(entry_id: int) -> bool:
    init_db()
    with _get_connection() as conn:
        cursor = conn.execute("DELETE FROM code_history WHERE id = ?", (entry_id,))
        conn.commit()
        return cursor.rowcount > 0


def get_preferences() -> Dict[str, Any]:
    init_db()
    defaults: Dict[str, Any] = {
        "ai_provider": get_settings().ai_provider,
        "model": get_settings().active_model_for(),
        "auto_save_history": True,
        "execution_speed_ms": 800,
        "show_line_numbers": True,
        "reduced_motion": False,
    }
    with _get_connection() as conn:
        rows = conn.execute("SELECT key, value FROM app_preferences").fetchall()
    for row in rows:
        try:
            defaults[row["key"]] = json.loads(row["value"])
        except json.JSONDecodeError:
            defaults[row["key"]] = row["value"]
    return defaults


def update_preferences(updates: Dict[str, Any]) -> Dict[str, Any]:
    init_db()
    with _get_connection() as conn:
        for key, value in updates.items():
            if value is None:
                continue
            conn.execute(
                """
                INSERT INTO app_preferences (key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, json.dumps(value)),
            )
        conn.commit()
    return get_preferences()


def _derive_title(code: str, language: str) -> str:
    for line in code.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith(("#", "//", "/*", "*")):
            snippet = stripped[:48] + ("..." if len(stripped) > 48 else "")
            return f"{language.upper()}: {snippet}"
    return f"{language.upper()} Snippet"
