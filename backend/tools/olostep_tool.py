"""Olostep web scraper & answer tool."""

from __future__ import annotations

import os
from typing import Any


def scrape_url(url: str) -> dict[str, Any]:
    """Scrape a webpage into markdown using Olostep if OLOSTEP_API_KEY is configured."""
    api_key = os.getenv("OLOSTEP_API_KEY", "").strip()
    if not api_key or api_key == "your_olostep_api_key_here":
        return {
            "status": "unconfigured",
            "url": url,
            "message": "OLOSTEP_API_KEY is not set in .env. Returning mock summary.",
            "markdown": f"# Mock Scrape for {url}\nConfigure `OLOSTEP_API_KEY` in `.env` for live scraping.",
        }

    try:
        from olostep import Olostep  # type: ignore

        client = Olostep(api_key=api_key)
        result = client.scrapes.create(url_to_scrape=url, formats=["markdown"])
        return {
            "status": "ok",
            "url": url,
            "markdown": getattr(result, "markdown_content", None) or str(result),
        }
    except Exception as exc:  # pragma: no cover - network/API error
        return {"status": "error", "url": url, "error": str(exc)}


def web_answer(question: str) -> dict[str, Any]:
    """Answer a web-grounded question using Olostep Answers API."""
    api_key = os.getenv("OLOSTEP_API_KEY", "").strip()
    if not api_key or api_key == "your_olostep_api_key_here":
        return {
            "status": "unconfigured",
            "question": question,
            "answer": "OLOSTEP_API_KEY is not configured. Set it in .env to enable live web answers.",
        }

    try:
        from olostep import Olostep  # type: ignore

        client = Olostep(api_key=api_key)
        result = client.answers.create(task=question)
        return {"status": "ok", "question": question, "answer": str(result)}
    except Exception as exc:  # pragma: no cover - network/API error
        return {"status": "error", "question": question, "error": str(exc)}
