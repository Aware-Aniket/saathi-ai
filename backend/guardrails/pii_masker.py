"""PII Masking Vault for redacting sensitive user fields before external queries.

Masks phone numbers, card/account numbers, order IDs, addresses, emails, and
government IDs into deterministic tokens such as ``{{USER_PHONE}}`` or
``{{ORDER_ID}}``. Unmasking is restricted to approved local execution tools.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from typing import Any

# Order matters: more specific identifiers (cards, order IDs, addresses) run
# before broader numeric patterns (account numbers, phones).
_PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "USER_EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "USER_CARD",
        re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
    ),
    (
        "USER_SSN",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    ),
    (
        "USER_AADHAAR",
        re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b"),
    ),
    (
        "ORDER_ID",
        re.compile(r"\b(?:ORD|INV|PNR|TXN|BOOK)[-_:#]?[A-Z0-9]{4,14}\b|#[A-Z]{2,5}-\d{3,10}\b", re.IGNORECASE),
    ),
    (
        "ORDER_ID",
        re.compile(r"(?<=\border\s)[A-Z0-9-]{4,16}\b|(?<=\border=)[A-Z0-9-]{4,16}\b", re.IGNORECASE),
    ),
    (
        "USER_ACCOUNT",
        re.compile(
            r"(?:\b(?:acct|account|a/c)\s*(?:no\.?|number|#)?\s*[:#]?\s*[A-Z0-9-]{6,18}\b"
            r"|\b[A-Z]{4}0[A-Z0-9]{6}\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "USER_ADDRESS",
        re.compile(
            r"\b\d{1,5}[A-Za-z]?\s+[A-Za-z0-9.\- ]{2,40}\s+"
            r"(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Boulevard|Blvd|Drive|Dr|Nagar|Layout|Sector|Block)\b"
            r"(?:,\s*[A-Za-z0-9.\- ]{2,35}){0,3}(?:\s*[-,]?\s*\d{5,6})?",
            re.IGNORECASE,
        ),
    ),
    (
        "USER_PHONE",
        re.compile(
            r"(?:\+\d{1,3}[\s.-]?)?(?:\d{5}[\s.-]?\d{5}|\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}|\b\d{10}\b)"
        ),
    ),
]


@dataclass
class MaskResult:
    masked_text: str
    replacements: dict[str, str] = field(default_factory=dict)


class PIIMaskingVault:
    """In-memory vault mapping masked ``{{TOKEN}}`` placeholders to raw values."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, dict[str, str]] = {}

    def _next_token(self, label: str, session_map: dict[str, str], original: str) -> str:
        for token, val in session_map.items():
            if val == original:
                return token
        base_token = f"{{{{{label}}}}}"
        if base_token not in session_map:
            session_map[base_token] = original
            return base_token
        idx = 2
        while f"{{{{{label}_{idx}}}}}" in session_map:
            idx += 1
        token = f"{{{{{label}_{idx}}}}}"
        session_map[token] = original
        return token

    def mask_text(self, text: str, session_id: str = "default") -> MaskResult:
        """Mask PII in ``text`` and store mappings under ``session_id``."""
        if not text:
            return MaskResult(masked_text=text, replacements={})

        with self._lock:
            session_map = self._sessions.setdefault(session_id, {})
            masked = text
            used_replacements: dict[str, str] = {}

            for label, pattern in _PII_PATTERNS:
                def _replace(match: re.Match[str], lbl: str = label) -> str:
                    original = match.group(0)
                    token = self._next_token(lbl, session_map, original)
                    used_replacements[token] = original
                    return token

                masked = pattern.sub(_replace, masked)

            return MaskResult(masked_text=masked, replacements=used_replacements)

    def mask_payload(self, payload: Any, session_id: str = "default") -> tuple[Any, dict[str, str]]:
        """Recursively mask all string leaves inside dicts/lists."""
        collected: dict[str, str] = {}

        def _walk(node: Any) -> Any:
            if isinstance(node, str):
                res = self.mask_text(node, session_id=session_id)
                collected.update(res.replacements)
                return res.masked_text
            if isinstance(node, list):
                return [_walk(item) for item in node]
            if isinstance(node, dict):
                return {k: _walk(v) for k, v in node.items()}
            return node

        return _walk(payload), collected

    def unmask_local(
        self,
        data: Any,
        *,
        session_id: str = "default",
        approved: bool = False,
        extra_replacements: dict[str, str] | None = None,
    ) -> Any:
        """Restore masked tokens ONLY inside approved local execution tools."""
        if not approved:
            raise PermissionError("PII unmasking is only permitted inside approved local execution tools.")

        with self._lock:
            mapping: dict[str, str] = {}
            for sid, smap in self._sessions.items():
                if sid != session_id:
                    mapping.update(smap)
            mapping.update(self._sessions.get(session_id, {}))
            if extra_replacements:
                mapping.update(extra_replacements)

        def _restore(node: Any) -> Any:
            if isinstance(node, str):
                restored = node
                for token, original in mapping.items():
                    restored = restored.replace(token, original)
                return restored
            if isinstance(node, list):
                return [_restore(item) for item in node]
            if isinstance(node, dict):
                return {k: _restore(v) for k, v in node.items()}
            return node

        return _restore(data)

    def get_session_tokens(self, session_id: str = "default") -> dict[str, str]:
        with self._lock:
            return dict(self._sessions.get(session_id, {}))

    def clear_session(self, session_id: str = "default") -> None:
        with self._lock:
            self._sessions.pop(session_id, None)


pii_vault = PIIMaskingVault()


def mask_pii(text: str, session_id: str = "default") -> MaskResult:
    """Mask PII in text using the shared PIIMaskingVault."""
    return pii_vault.mask_text(text, session_id=session_id)


def unmask_pii(text: str, replacements: dict[str, str] | None = None, *, session_id: str = "default") -> str:
    """Restore masked placeholders locally for approved responses."""
    return pii_vault.unmask_local(
        text,
        session_id=session_id,
        approved=True,
        extra_replacements=replacements,
    )
