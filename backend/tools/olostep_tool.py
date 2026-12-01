"""Olostep web scraper & answer tool with mandatory outbound PII masking."""

from __future__ import annotations

import os
from typing import Any

from backend.guardrails.pii_masker import pii_vault


def scrape_url(url: str, session_id: str = "default") -> dict[str, Any]:
    """Scrape a webpage into markdown after masking any PII in the URL."""
    masked = pii_vault.mask_text(url, session_id=session_id)
    safe_url = masked.masked_text

    api_key = os.getenv("OLOSTEP_API_KEY", "").strip()
    if not api_key or api_key == "your_olostep_api_key_here":
        return {
            "status": "unconfigured",
            "url": safe_url,
            "masked_url": safe_url,
            "pii_redacted_count": len(masked.replacements),
            "message": "OLOSTEP_API_KEY is not set in .env. Returning mock summary.",
            "markdown": f"# Mock Scrape for {safe_url}\nConfigure `OLOSTEP_API_KEY` in `.env` for live scraping.",
        }

    try:
        from olostep import Olostep  # type: ignore

        client = Olostep(api_key=api_key)
        result = client.scrapes.create(url_to_scrape=safe_url, formats=["markdown"])
        return {
            "status": "ok",
            "url": safe_url,
            "masked_url": safe_url,
            "pii_redacted_count": len(masked.replacements),
            "markdown": getattr(result, "markdown_content", None) or str(result),
        }
    except Exception as exc:  # pragma: no cover - network/API error
        return {
            "status": "error",
            "url": safe_url,
            "masked_url": safe_url,
            "pii_redacted_count": len(masked.replacements),
            "error": str(exc),
        }


def web_answer(question: str, session_id: str = "default") -> dict[str, Any]:
    """Answer a web-grounded question via Olostep after masking all PII."""
    masked = pii_vault.mask_text(question, session_id=session_id)
    safe_question = masked.masked_text

    api_key = os.getenv("OLOSTEP_API_KEY", "").strip()
    if not api_key or api_key == "your_olostep_api_key_here":
        return {
            "status": "unconfigured",
            "question": safe_question,
            "masked_query": safe_question,
            "pii_redacted_count": len(masked.replacements),
            "answer": (
                f"OLOSTEP_API_KEY is not configured. Masked query prepared safely: {safe_question}"
            ),
        }

    try:
        from olostep import Olostep  # type: ignore

        client = Olostep(api_key=api_key)
        result = client.answers.create(task=safe_question)
        return {
            "status": "ok",
            "question": safe_question,
            "masked_query": safe_question,
            "pii_redacted_count": len(masked.replacements),
            "answer": str(result),
        }
    except Exception as exc:  # pragma: no cover - network/API error
        return {
            "status": "error",
            "question": safe_question,
            "masked_query": safe_question,
            "pii_redacted_count": len(masked.replacements),
            "error": str(exc),
        }
