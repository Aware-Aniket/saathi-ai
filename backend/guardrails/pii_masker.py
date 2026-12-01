"""PII masker for redacting sensitive personal data before LLM calls or logging."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


_PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("PHONE", re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}|\b\d{10}\b)")),
    ("CARD", re.compile(r"\b(?:\d[ -]*?){13,16}\b")),
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("AADHAAR", re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b")),
]


@dataclass
class MaskResult:
    masked_text: str
    replacements: dict[str, str] = field(default_factory=dict)


def mask_pii(text: str) -> MaskResult:
    """Replace detected PII with deterministic placeholders like [EMAIL_1]."""
    masked = text
    replacements: dict[str, str] = {}
    counters: dict[str, int] = {}

    for label, pattern in _PII_PATTERNS:
        def _replace(match: re.Match[str], lbl: str = label) -> str:
            original = match.group(0)
            for token, val in replacements.items():
                if val == original:
                    return token
            counters[lbl] = counters.get(lbl, 0) + 1
            token = f"[{lbl}_{counters[lbl]}]"
            replacements[token] = original
            return token

        masked = pattern.sub(_replace, masked)

    return MaskResult(masked_text=masked, replacements=replacements)


def unmask_pii(text: str, replacements: dict[str, str]) -> str:
    """Restore masked placeholders back to original values."""
    restored = text
    for token, original in replacements.items():
        restored = restored.replace(token, original)
    return restored
