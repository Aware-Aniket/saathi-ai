"""Official Olostep SDK integration with PII masking and TTL caching."""

from __future__ import annotations

import os
import threading
import time
from typing import Any

from olostep import Olostep, Olostep_BaseError

from backend.guardrails.pii_masker import pii_vault

DEFAULT_CACHE_MAX_AGE = 3600

_CACHE_LOCK = threading.Lock()
_SCRAPE_CACHE: dict[str, dict[str, Any]] = {}


def clear_olostep_cache() -> None:
    """Clear the local Olostep scrape cache (primarily for tests)."""
    with _CACHE_LOCK:
        _SCRAPE_CACHE.clear()


def _get_olostep_api_key() -> str:
    key = os.getenv("OLOSTEP_API_KEY", "").strip()
    if not key or key == "your_olostep_api_key_here":
        return ""
    return key


def scrape_policy_or_portal(
    url: str,
    *,
    max_age: int = DEFAULT_CACHE_MAX_AGE,
    session_id: str = "default",
) -> dict[str, Any]:
    """Scrape a vendor policy or support portal into markdown via Olostep.

    Masks any PII in ``url`` before sending externally and caches results for
    ``max_age`` seconds (default 3600s) to conserve Olostep credits.
    """
    masked = pii_vault.mask_text(url, session_id=session_id)
    safe_url = masked.masked_text

    if max_age > 0:
        with _CACHE_LOCK:
            cached_entry = _SCRAPE_CACHE.get(safe_url)
            if cached_entry and (time.monotonic() - cached_entry["cached_at"]) < max_age:
                payload = dict(cached_entry["data"])
                payload["cached"] = True
                payload["pii_redacted_count"] = len(masked.replacements)
                return payload

    api_key = _get_olostep_api_key()
    if not api_key:
        return {
            "status": "unconfigured",
            "url": safe_url,
            "masked_url": safe_url,
            "pii_redacted_count": len(masked.replacements),
            "cached": False,
            "message": "OLOSTEP_API_KEY is not set in .env. Returning mock summary.",
            "markdown": f"# Mock Scrape for {safe_url}\nConfigure `OLOSTEP_API_KEY` in `.env` for live scraping.",
        }

    try:
        client = Olostep(api_key=api_key)
        result = client.scrapes.create(url_to_scrape=safe_url, formats=["markdown"])
        markdown = getattr(result, "markdown_content", None) or str(result)
        response_data: dict[str, Any] = {
            "status": "ok",
            "url": safe_url,
            "masked_url": safe_url,
            "pii_redacted_count": len(masked.replacements),
            "cached": False,
            "scrape_id": getattr(result, "id", None),
            "credits_consumed": getattr(result, "credits_consumed", None),
            "markdown": markdown,
        }
        if max_age > 0:
            with _CACHE_LOCK:
                _SCRAPE_CACHE[safe_url] = {
                    "cached_at": time.monotonic(),
                    "data": dict(response_data),
                }
        return response_data
    except Olostep_BaseError as exc:
        return {
            "status": "error",
            "url": safe_url,
            "masked_url": safe_url,
            "pii_redacted_count": len(masked.replacements),
            "cached": False,
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
    except Exception as exc:  # pragma: no cover - defensive fallback
        return {
            "status": "error",
            "url": safe_url,
            "masked_url": safe_url,
            "pii_redacted_count": len(masked.replacements),
            "cached": False,
            "error": str(exc),
        }


def research_errand_answer(
    task_query: str,
    *,
    answer_id: str | None = None,
    session_id: str = "default",
) -> dict[str, Any]:
    """Look up refund rules, support contacts, or booking steps via Olostep Answers.

    Masks all PII in ``task_query`` before calling ``client.answers.create`` and
    ``client.answers.get``.
    """
    masked = pii_vault.mask_text(task_query, session_id=session_id)
    safe_query = masked.masked_text

    api_key = _get_olostep_api_key()
    if not api_key:
        return {
            "status": "unconfigured",
            "question": safe_query,
            "masked_query": safe_query,
            "pii_redacted_count": len(masked.replacements),
            "answer": (
                f"OLOSTEP_API_KEY is not configured. Masked query prepared safely: {safe_query}"
            ),
            "sources": [],
        }

    try:
        client = Olostep(api_key=api_key)
        if answer_id:
            result = client.answers.get(answer_id=answer_id)
        else:
            created = client.answers.create(task=safe_query)
            created_id = getattr(created, "id", None)
            if created_id:
                result = client.answers.get(answer_id=created_id)
            else:
                result = created

        answer_text = getattr(result, "answer", None)
        if not answer_text:
            answer_text = getattr(result, "json_content", None) or str(result)

        return {
            "status": "ok",
            "answer_id": getattr(result, "id", answer_id),
            "question": safe_query,
            "masked_query": safe_query,
            "pii_redacted_count": len(masked.replacements),
            "answer": answer_text,
            "sources": list(getattr(result, "sources", None) or []),
        }
    except Olostep_BaseError as exc:
        return {
            "status": "error",
            "question": safe_query,
            "masked_query": safe_query,
            "pii_redacted_count": len(masked.replacements),
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
    except Exception as exc:  # pragma: no cover - defensive fallback
        return {
            "status": "error",
            "question": safe_query,
            "masked_query": safe_query,
            "pii_redacted_count": len(masked.replacements),
            "error": str(exc),
        }


def scrape_url(url: str, session_id: str = "default") -> dict[str, Any]:
    """Backwards-compatible alias for ``scrape_policy_or_portal``."""
    return scrape_policy_or_portal(url=url, session_id=session_id)


def web_answer(question: str, session_id: str = "default") -> dict[str, Any]:
    """Backwards-compatible alias for ``research_errand_answer``."""
    return research_errand_answer(task_query=question, session_id=session_id)
