"""SQLite + FTS5 memory store, USER.md loader, and SKILL.md discovery."""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MEMORY_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = Path(os.getenv("SAATHI_DB_PATH", str(MEMORY_DIR / "saathi.db")))
USER_MD_PATH = MEMORY_DIR / "USER.md"
SKILLS_DIR = MEMORY_DIR / "skills"


class MemoryStore:
    """Manages long-term episodic/semantic memory with SQLite FTS5."""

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

    def search_memories(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        if not query.strip():
            return self.list_memories(limit=limit)
        with self._connect() as conn:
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
        return [dict(row) for row in rows]

    def list_memories(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, category, content, source, created_at FROM memories ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]


def load_user_profile() -> str:
    """Read USER.md personal context."""
    if USER_MD_PATH.exists():
        return USER_MD_PATH.read_text(encoding="utf-8")
    return ""


def list_skills() -> list[dict[str, str]]:
    """Discover SKILL.md files under backend/memory/skills/."""
    skills: list[dict[str, str]] = []
    if not SKILLS_DIR.exists():
        return skills
    for skill_file in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        skills.append(
            {
                "name": skill_file.parent.name,
                "path": str(skill_file.relative_to(MEMORY_DIR.parent.parent)),
                "content": skill_file.read_text(encoding="utf-8"),
            }
        )
    return skills
