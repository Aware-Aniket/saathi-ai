"""Official Olostep SDK integration with PII masking, persistent SQLite web_cache, and backoff."""

from __future__ import annotations

import hashlib
import os
import time
from typing import Any, Callable, TypeVar

from olostep import Olostep, Olostep_BaseError

from backend.guardrails.pii_masker import pii_vault
from backend.memory.store import MemoryStore
from backend.memory.user_profile import load_frozen_user_snapshot

DEFAULT_CACHE_MAX_AGE = 3600
T = TypeVar("T")


def _build_cache_key(kind: str, normalized_input: str) -> str:
    digest = hashlib.sha256(f"{kind}:{normalized_input.strip()}".encode("utf-8")).hexdigest()
    return f"{kind}:{digest[:24]}"


def clear_olostep_cache(store: MemoryStore | None = None) -> None:
    """Clear the persistent SQLite web_cache table (primarily for tests)."""
    active_store = store or MemoryStore()
    active_store.clear_web_cache()


def _get_olostep_api_key() -> str:
    key = os.getenv("OLOSTEP_API_KEY", "").strip()
    if not key or key == "your_olostep_api_key_here":
        return ""
    return key


def _is_retryable_olostep_error(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    retry_signals = ("rate", "limit", "429", "busy", "temporary", "timeout", "network", "connection")
    return any(sig in name or sig in msg for sig in retry_signals)


def _call_with_exponential_backoff(
    fn: Callable[[], T],
    *,
    max_retries: int = 3,
    base_delay: float = 0.5,
) -> T:
    """Invoke an Olostep SDK call with clean exponential backoff on rate limits / transient errors."""
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            return fn()
        except Olostep_BaseError as exc:
            last_exc = exc
            if not _is_retryable_olostep_error(exc) or attempt == max_retries - 1:
                raise
            delay = base_delay * (2**attempt)
            time.sleep(delay)
    assert last_exc is not None
    raise last_exc


def _check_local_context_before_web(
    safe_query: str,
    store: MemoryStore,
) -> dict[str, Any] | None:
    """Check USER.md snapshot & SQLite memories for cached web policies before spending credits."""
    _ = load_frozen_user_snapshot()
    try:
        matches = store.search_memories(safe_query, limit=3)
    except Exception:
        matches = []
    for match in matches:
        if match.get("category") == "web_policy" or match.get("source") in {"olostep", "web_policy"}:
            return match
    return None


def scrape_policy_or_portal(
    url: str,
    *,
    max_age: int = DEFAULT_CACHE_MAX_AGE,
    session_id: str = "default",
    store: MemoryStore | None = None,
) -> dict[str, Any]:
    """Scrape a vendor policy or support portal into markdown via Olostep.

    - Masks PII in ``url`` before any external call.
    - Checks persistent SQLite ``web_cache`` first to conserve Olostep credits.
    - Requests only ``formats=['markdown']`` (no heavy HTML/screenshot payloads).
    - Retries transient/rate-limit errors with exponential backoff.
    """
    active_store = store or MemoryStore()
    masked = pii_vault.mask_text(url, session_id=session_id)
    safe_url = masked.masked_text
    cache_key = _build_cache_key("scrape", safe_url)

    if max_age > 0:
        cached_row = active_store.get_cached_web_response(cache_key)
        if cached_row is not None:
            return {
                "status": "ok",
                "url": safe_url,
                "masked_url": safe_url,
                "pii_redacted_count": len(masked.replacements),
                "cached": True,
                "cache_source": "sqlite_web_cache",
                "cache_key": cache_key,
                "markdown": cached_row["response_markdown"],
            }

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
        result = _call_with_exponential_backoff(
            lambda: client.scrapes.create(url_to_scrape=safe_url, formats=["markdown"])
        )
        markdown = getattr(result, "markdown_content", None) or str(result)
        if max_age > 0:
            active_store.set_cached_web_response(
                cache_key=cache_key,
                url_or_query=safe_url,
                response_markdown=markdown,
                ttl_seconds=max_age,
            )
        return {
            "status": "ok",
            "url": safe_url,
            "masked_url": safe_url,
            "pii_redacted_count": len(masked.replacements),
            "cached": False,
            "cache_key": cache_key,
            "scrape_id": getattr(result, "id", None),
            "credits_consumed": getattr(result, "credits_consumed", None),
            "markdown": markdown,
        }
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
    max_age: int = DEFAULT_CACHE_MAX_AGE,
    session_id: str = "default",
    store: MemoryStore | None = None,
) -> dict[str, Any]:
    """Look up refund rules, support contacts, or booking steps via Olostep Answers.

    - Masks all PII before external lookup.
    - Checks USER.md / SQLite memory and persistent SQLite ``web_cache`` before calling Olostep.
    - Handles rate limits cleanly with exponential backoff.
    """
    active_store = store or MemoryStore()
    masked = pii_vault.mask_text(task_query, session_id=session_id)
    safe_query = masked.masked_text
    cache_key = _build_cache_key("answer", safe_query)

    if not answer_id:
        mem_hit = _check_local_context_before_web(safe_query, active_store)
        if mem_hit is not None:
            return {
                "status": "ok",
                "question": safe_query,
                "masked_query": safe_query,
                "pii_redacted_count": len(masked.replacements),
                "cached": True,
                "cache_source": "sqlite_memory",
                "answer": mem_hit["content"],
                "sources": [],
            }

        if max_age > 0:
            cached_row = active_store.get_cached_web_response(cache_key)
            if cached_row is not None:
                return {
                    "status": "ok",
                    "question": safe_query,
                    "masked_query": safe_query,
                    "pii_redacted_count": len(masked.replacements),
                    "cached": True,
                    "cache_source": "sqlite_web_cache",
                    "cache_key": cache_key,
                    "answer": cached_row["response_markdown"],
                    "sources": [],
                }

    api_key = _get_olostep_api_key()
    if not api_key:
        return {
            "status": "unconfigured",
            "question": safe_query,
            "masked_query": safe_query,
            "pii_redacted_count": len(masked.replacements),
            "cached": False,
            "answer": (
                f"OLOSTEP_API_KEY is not configured. Masked query prepared safely: {safe_query}"
            ),
            "sources": [],
        }

    try:
        client = Olostep(api_key=api_key)
        if answer_id:
            result = _call_with_exponential_backoff(
                lambda: client.answers.get(answer_id=answer_id)
            )
        else:
            created = _call_with_exponential_backoff(
                lambda: client.answers.create(task=safe_query)
            )
            created_id = getattr(created, "id", None)
            if created_id:
                result = _call_with_exponential_backoff(
                    lambda: client.answers.get(answer_id=created_id)
                )
            else:
                result = created

        answer_text = getattr(result, "answer", None)
        if not answer_text:
            answer_text = getattr(result, "json_content", None) or str(result)

        if not answer_id and max_age > 0 and isinstance(answer_text, str):
            active_store.set_cached_web_response(
                cache_key=cache_key,
                url_or_query=safe_query,
                response_markdown=answer_text,
                ttl_seconds=max_age,
            )

        return {
            "status": "ok",
            "answer_id": getattr(result, "id", answer_id),
            "question": safe_query,
            "masked_query": safe_query,
            "pii_redacted_count": len(masked.replacements),
            "cached": False,
            "cache_key": cache_key,
            "answer": answer_text,
            "sources": list(getattr(result, "sources", None) or []),
        }
    except Olostep_BaseError as exc:
        return {
            "status": "error",
            "question": safe_query,
            "masked_query": safe_query,
            "pii_redacted_count": len(masked.replacements),
            "cached": False,
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
    except Exception as exc:  # pragma: no cover - defensive fallback
        return {
            "status": "error",
            "question": safe_query,
            "masked_query": safe_query,
            "pii_redacted_count": len(masked.replacements),
            "cached": False,
            "error": str(exc),
        }


def scrape_url(url: str, session_id: str = "default", store: MemoryStore | None = None) -> dict[str, Any]:
    """Backwards-compatible alias for ``scrape_policy_or_portal``."""
    return scrape_policy_or_portal(url=url, session_id=session_id, store=store)


def web_answer(question: str, session_id: str = "default", store: MemoryStore | None = None) -> dict[str, Any]:
    """Backwards-compatible alias for ``research_errand_answer``."""
    return research_errand_answer(task_query=question, session_id=session_id, store=store)
