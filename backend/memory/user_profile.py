"""Frozen USER.md profile snapshot loader and safety-limits parser."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MEMORY_DIR = Path(__file__).resolve().parent
USER_MD_PATH = MEMORY_DIR / "USER.md"

DEFAULT_TRUSTED_SENDERS = (
    "support@horizonair.example.com",
    "ebill@bescom.example.org",
    "billing@cloudhost.example.com",
    "appointments@indiranagarclinic.example.org",
    "billing@actcorp.example.in",
)


@dataclass(frozen=True)
class SafetyLimits:
    """Configurable spending & communication guardrails parsed from USER.md."""

    max_single_payment_inr: float = 5000.0
    require_explicit_approval_for_external_emails: bool = True
    flag_unverified_senders: bool = True
    trusted_senders: tuple[str, ...] = DEFAULT_TRUSTED_SENDERS

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_single_payment_inr": self.max_single_payment_inr,
            "require_explicit_approval_for_external_emails": self.require_explicit_approval_for_external_emails,
            "flag_unverified_senders": self.flag_unverified_senders,
            "trusted_senders": list(self.trusted_senders),
        }


@dataclass(frozen=True)
class FrozenUserSnapshot:
    """Immutable snapshot of USER.md loaded once at session start."""

    summary: str
    raw_content: str
    raw_hash: str
    loaded_at: str
    source_path: str
    safety_limits: SafetyLimits = field(default_factory=SafetyLimits)


_CACHED_SNAPSHOT: FrozenUserSnapshot | None = None


def parse_safety_limits(content: str) -> SafetyLimits:
    """Extract safety limit fields from USER.md markdown."""
    max_payment = 5000.0
    require_email_approval = True
    flag_unverified = True
    trusted: tuple[str, ...] = DEFAULT_TRUSTED_SENDERS

    pay_match = re.search(
        r"`?max_single_payment_inr`?\s*:\s*([0-9]+(?:\.[0-9]+)?)", content, re.IGNORECASE
    )
    if pay_match:
        max_payment = float(pay_match.group(1))

    email_match = re.search(
        r"`?require_explicit_approval_for_external_emails`?\s*:\s*(true|false)",
        content,
        re.IGNORECASE,
    )
    if email_match:
        require_email_approval = email_match.group(1).lower() == "true"

    unverified_match = re.search(
        r"`?flag_unverified_senders`?\s*:\s*(true|false)",
        content,
        re.IGNORECASE,
    )
    if unverified_match:
        flag_unverified = unverified_match.group(1).lower() == "true"

    trusted_match = re.search(r"`?trusted_senders`?\s*:\s*(.+)$", content, re.IGNORECASE | re.MULTILINE)
    if trusted_match:
        items = [s.strip().lower() for s in trusted_match.group(1).split(",") if s.strip()]
        if items:
            trusted = tuple(items)

    return SafetyLimits(
        max_single_payment_inr=max_payment,
        require_explicit_approval_for_external_emails=require_email_approval,
        flag_unverified_senders=flag_unverified,
        trusted_senders=trusted,
    )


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
        safety_limits=parse_safety_limits(raw_content),
    )
    if user_md_path is None:
        _CACHED_SNAPSHOT = snapshot
    return snapshot


def update_user_safety_limits(
    *,
    max_single_payment_inr: float | None = None,
    require_explicit_approval_for_external_emails: bool | None = None,
    user_md_path: Path | str | None = None,
) -> FrozenUserSnapshot:
    """Update safety limits in USER.md and refresh the session snapshot."""
    target = Path(user_md_path) if user_md_path else USER_MD_PATH
    content = target.read_text(encoding="utf-8") if target.exists() else ""

    if max_single_payment_inr is not None:
        val_str = str(int(max_single_payment_inr) if float(max_single_payment_inr).is_integer() else max_single_payment_inr)
        if re.search(r"`?max_single_payment_inr`?\s*:", content, re.IGNORECASE):
            content = re.sub(
                r"(`?max_single_payment_inr`?\s*:\s*)[0-9]+(?:\.[0-9]+)?",
                rf"\g<1>{val_str}",
                content,
                flags=re.IGNORECASE,
            )
        else:
            content += f"\n- `max_single_payment_inr`: {val_str}\n"

    if require_explicit_approval_for_external_emails is not None:
        bool_str = "true" if require_explicit_approval_for_external_emails else "false"
        if re.search(r"`?require_explicit_approval_for_external_emails`?\s*:", content, re.IGNORECASE):
            content = re.sub(
                r"(`?require_explicit_approval_for_external_emails`?\s*:\s*)(true|false)",
                rf"\g<1>{bool_str}",
                content,
                flags=re.IGNORECASE,
            )
        else:
            content += f"\n- `require_explicit_approval_for_external_emails`: {bool_str}\n"

    target.write_text(content, encoding="utf-8")
    return load_frozen_user_snapshot(
        user_md_path=user_md_path,
        force_reload=True,
    )


def reset_user_snapshot_cache() -> None:
    """Clear the cached session snapshot (for tests or explicit session restart)."""
    global _CACHED_SNAPSHOT
    _CACHED_SNAPSHOT = None


def load_user_profile() -> str:
    """Return the raw USER.md content from the frozen session snapshot."""
    return load_frozen_user_snapshot().raw_content
