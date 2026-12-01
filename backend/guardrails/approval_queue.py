"""Human-in-the-Loop (HITL) approval queue backed by SQLite."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from backend.memory.store import DEFAULT_DB_PATH, MemoryStore


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ApprovalQueue:
    """Persists sensitive actions awaiting human confirmation."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        # Ensure tables exist via MemoryStore
        MemoryStore(self.db_path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def enqueue(self, action_type: str, title: str, payload: dict[str, Any]) -> dict[str, Any]:
        item_id = str(uuid.uuid4())[:8]
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO approvals (id, action_type, title, payload, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (item_id, action_type, title, json.dumps(payload), ApprovalStatus.PENDING.value, created_at),
            )
        return {
            "id": item_id,
            "action_type": action_type,
            "title": title,
            "payload": payload,
            "status": ApprovalStatus.PENDING.value,
            "created_at": created_at,
            "resolved_at": None,
        }

    def list_items(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM approvals WHERE status = ? ORDER BY created_at DESC",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM approvals ORDER BY created_at DESC").fetchall()
        results = []
        for row in rows:
            item = dict(row)
            item["payload"] = json.loads(item["payload"])
            results.append(item)
        return results

    def resolve(self, item_id: str, approve: bool) -> dict[str, Any] | None:
        new_status = ApprovalStatus.APPROVED.value if approve else ApprovalStatus.REJECTED.value
        resolved_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE approvals SET status = ?, resolved_at = ? WHERE id = ?",
                (new_status, resolved_at, item_id),
            )
            row = conn.execute("SELECT * FROM approvals WHERE id = ?", (item_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        item["payload"] = json.loads(item["payload"])
        return item
