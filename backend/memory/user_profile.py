"""Frozen USER.md profile snapshot loader for session-start context injection."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

MEMORY_DIR = Path(__file__).resolve().parent
USER_MD_PATH = MEMORY_DIR / "USER.md"


@dataclass(frozen=True)
class FrozenUserSnapshot:
    """Immutable snapshot of USER.md loaded once at session start."""

    summary: str
    raw_content: str
    raw_hash: str
    loaded_at: str
    source_path: str


_CACHED_SNAPSHOT: FrozenUserSnapshot | None = None


def summarize_user_md(content: str) -> str:
    """Summarize USER.md markdown into a compact, structured context block."""
    if not content.strip():
        return "No USER.md profile configured."

    sections: list[str] = []
    current_heading = "Profile"
    bullets: list[str] = []

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            if bullets:
                sections.append(f"[{current_heading}] " + "; ".join(bullets))
                bullets = []
            current_heading = line.lstrip("#").strip()
        elif line.startswith(("-", "*")):
            bullets.append(line.lstrip("-* ").strip())
        else:
            bullets.append(line)

    if bullets:
        sections.append(f"[{current_heading}] " + "; ".join(bullets))

    return "\n".join(sections)


def load_frozen_user_snapshot(
    user_md_path: Path | str | None = None,
    *,
    force_reload: bool = False,
) -> FrozenUserSnapshot:
    """Read and summarize USER.md once per session into an immutable snapshot."""
    global _CACHED_SNAPSHOT
    if _CACHED_SNAPSHOT is not None and not force_reload and user_md_path is None:
        return _CACHED_SNAPSHOT

    target = Path(user_md_path) if user_md_path else USER_MD_PATH
    raw_content = target.read_text(encoding="utf-8") if target.exists() else ""
    snapshot = FrozenUserSnapshot(
        summary=summarize_user_md(raw_content),
        raw_content=raw_content,
        raw_hash=hashlib.sha256(raw_content.encode("utf-8")).hexdigest()[:16],
        loaded_at=datetime.now(timezone.utc).isoformat(),
        source_path=str(target),
    )
    if user_md_path is None:
        _CACHED_SNAPSHOT = snapshot
    return snapshot


def reset_user_snapshot_cache() -> None:
    """Clear the cached session snapshot (for tests or explicit session restart)."""
    global _CACHED_SNAPSHOT
    _CACHED_SNAPSHOT = None


def load_user_profile() -> str:
    """Return the raw USER.md content from the frozen session snapshot."""
    return load_frozen_user_snapshot().raw_content
