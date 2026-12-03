"""SQLite + FTS5 memory store and idempotent action_log persistence."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

MEMORY_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = Path(os.getenv("SAATHI_DB_PATH", str(MEMORY_DIR / "saathi.db")))


class ActionStatus(str, Enum):
    """Valid lifecycle states for entries in action_log."""

    DRAFTED = "DRAFTED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXECUTED = "EXECUTED"


def _sanitize_fts_query(query: str) -> str:
    """Convert raw user query text into safe FTS5 terms joined by OR/space."""
    tokens = re.findall(r"[A-Za-z0-9_]+", query)
    return " ".join(tokens)


class MemoryStore:
    """Manages SQLite + FTS5 semantic/keyword memory and idempotent action_log."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL DEFAULT 'general',
                    content TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'user',
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts
                USING fts5(content, category, content='memories', content_rowid='id')
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
                    INSERT INTO memories_fts(rowid, content, category)
                    VALUES (new.id, new.content, new.category);
                END
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
                    INSERT INTO memories_fts(memories_fts, rowid, content, category)
                    VALUES ('delete', old.id, old.content, old.category);
                END
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
                    INSERT INTO memories_fts(memories_fts, rowid, content, category)
                    VALUES ('delete', old.id, old.content, old.category);
                    INSERT INTO memories_fts(rowid, content, category)
                    VALUES (new.id, new.content, new.category);
                END
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS action_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (
                        status IN ('DRAFTED', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'EXECUTED')
                    ),
                    idempotency_key TEXT NOT NULL UNIQUE
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_action_log_status
                ON action_log(status)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS approvals (
                    id TEXT PRIMARY KEY,
                    action_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    resolved_at TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS web_cache (
                    cache_key TEXT PRIMARY KEY,
                    url_or_query TEXT NOT NULL,
                    response_markdown TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    ttl_seconds INTEGER NOT NULL DEFAULT 3600
                )
                """
            )

    def add_memory(self, content: str, category: str = "general", source: str = "user") -> dict[str, Any]:
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO memories (category, content, source, created_at) VALUES (?, ?, ?, ?)",
                (category, content, source, created_at),
            )
            row_id = cur.lastrowid
        return {
            "id": row_id,
            "category": category,
            "content": content,
            "source": source,
            "created_at": created_at,
        }

    def delete_memory(self, memory_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            return cur.rowcount > 0

    def search_memories(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        if not query.strip():
            return self.list_memories(limit=limit)
        with self._connect() as conn:
            try:
                rows = conn.execute(
                    """
                    SELECT m.id, m.category, m.content, m.source, m.created_at
                    FROM memories_fts f
                    JOIN memories m ON m.id = f.rowid
                    WHERE memories_fts MATCH ?
                    ORDER BY rank
                    LIMIT ?
                    """,
                    (query, limit),
                ).fetchall()
            except sqlite3.OperationalError:
                sanitized = _sanitize_fts_query(query)
                if not sanitized:
                    return []
                rows = conn.execute(
                    """
                    SELECT m.id, m.category, m.content, m.source, m.created_at
                    FROM memories_fts f
                    JOIN memories m ON m.id = f.rowid
                    WHERE memories_fts MATCH ?
                    ORDER BY rank
                    LIMIT ?
                    """,
                    (sanitized, limit),
                ).fetchall()
        return [dict(row) for row in rows]

    def list_memories(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, category, content, source, created_at FROM memories ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def log_action(
        self,
        agent_name: str,
        action_type: str,
        tier: str,
        payload: dict[str, Any] | str,
        status: ActionStatus | str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        """Insert an action_log entry idempotently based on idempotency_key."""
        if not idempotency_key.strip():
            raise ValueError("idempotency_key must be a non-empty string")
        resolved_status = ActionStatus(status).value
        payload_json = payload if isinstance(payload, str) else json.dumps(payload, sort_keys=True)
        timestamp = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO action_log (
                    timestamp, agent_name, action_type, tier, payload_json, status, idempotency_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (timestamp, agent_name, action_type, tier, payload_json, resolved_status, idempotency_key),
            )
            created = cur.rowcount == 1
            row = conn.execute(
                "SELECT * FROM action_log WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()

        result = dict(row)
        result["payload"] = json.loads(result["payload_json"])
        result["created"] = created
        return result

    def update_action_status(self, idempotency_key: str, status: ActionStatus | str) -> dict[str, Any] | None:
        """Transition an existing action_log entry to a valid ActionStatus."""
        resolved_status = ActionStatus(status).value
        with self._connect() as conn:
            conn.execute(
                "UPDATE action_log SET status = ? WHERE idempotency_key = ?",
                (resolved_status, idempotency_key),
            )
            row = conn.execute(
                "SELECT * FROM action_log WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
        if not row:
            return None
        result = dict(row)
        result["payload"] = json.loads(result["payload_json"])
        return result

    def get_action_by_id(self, action_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM action_log WHERE id = ?",
                (action_id,),
            ).fetchone()
        if not row:
            return None
        result = dict(row)
        result["payload"] = json.loads(result["payload_json"])
        return result

    def update_action_by_id(
        self,
        action_id: int,
        status: ActionStatus | str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Transition an action_log entry by numeric ID and optionally update payload."""
        resolved_status = ActionStatus(status).value
        with self._connect() as conn:
            if payload is not None:
                conn.execute(
                    "UPDATE action_log SET status = ?, payload_json = ? WHERE id = ?",
                    (resolved_status, json.dumps(payload, sort_keys=True), action_id),
                )
            else:
                conn.execute(
                    "UPDATE action_log SET status = ? WHERE id = ?",
                    (resolved_status, action_id),
                )
            row = conn.execute("SELECT * FROM action_log WHERE id = ?", (action_id,)).fetchone()
        if not row:
            return None
        result = dict(row)
        result["payload"] = json.loads(result["payload_json"])
        return result

    def get_action_by_idempotency_key(self, idempotency_key: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM action_log WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
        if not row:
            return None
        result = dict(row)
        result["payload"] = json.loads(result["payload_json"])
        return result

    def list_action_log(self, status: ActionStatus | str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if status is not None:
                resolved_status = ActionStatus(status).value
                rows = conn.execute(
                    "SELECT * FROM action_log WHERE status = ? ORDER BY id DESC LIMIT ?",
                    (resolved_status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM action_log ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["payload"] = json.loads(item["payload_json"])
            results.append(item)
        return results

    def get_cached_web_response(self, cache_key: str) -> dict[str, Any] | None:
        """Return a fresh SQLite web_cache entry if within ttl_seconds, else None."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM web_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if not row:
                return None
            item = dict(row)
            created_at = datetime.fromisoformat(item["created_at"])
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            age_seconds = (datetime.now(timezone.utc) - created_at).total_seconds()
            if age_seconds >= int(item["ttl_seconds"]):
                conn.execute("DELETE FROM web_cache WHERE cache_key = ?", (cache_key,))
                return None
            item["age_seconds"] = age_seconds
            return item

    def set_cached_web_response(
        self,
        cache_key: str,
        url_or_query: str,
        response_markdown: str,
        ttl_seconds: int = 3600,
    ) -> dict[str, Any]:
        """Persist an Olostep response in SQLite web_cache to conserve credits."""
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO web_cache (cache_key, url_or_query, response_markdown, created_at, ttl_seconds)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    url_or_query = excluded.url_or_query,
                    response_markdown = excluded.response_markdown,
                    created_at = excluded.created_at,
                    ttl_seconds = excluded.ttl_seconds
                """,
                (cache_key, url_or_query, response_markdown, created_at, int(ttl_seconds)),
            )
        return {
            "cache_key": cache_key,
            "url_or_query": url_or_query,
            "response_markdown": response_markdown,
            "created_at": created_at,
            "ttl_seconds": int(ttl_seconds),
        }

    def list_web_cache(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM web_cache ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def clear_web_cache(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM web_cache")
