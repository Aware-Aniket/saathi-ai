"""Unit tests for Olostep SDK integration, PII masking, caching, and /api/demo/seed."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from olostep import Olostep_BaseError

import backend.main as main_module
import backend.tools.olostep_tool as olostep_tool
from backend.guardrails.pii_masker import pii_vault
from backend.memory import MemoryStore
from backend.tools.olostep_tool import (
    clear_olostep_cache,
    research_errand_answer,
    scrape_policy_or_portal,
)


def test_scrape_policy_or_portal_masks_caches_and_handles_error(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_olostep_cache()
    pii_vault.clear_session("olostep-s1")
    monkeypatch.setenv("OLOSTEP_API_KEY", "fake-live-key")

    mock_client = MagicMock()
    mock_client.scrapes.create.return_value = SimpleNamespace(
        id="scr-123",
        credits_consumed=1,
        markdown_content="# Refund Policy\nFull refund in 5 business days.",
    )
    monkeypatch.setattr(olostep_tool, "Olostep", MagicMock(return_value=mock_client))

    first = scrape_policy_or_portal(
        "https://airline.example.com/refund?order=ORD-77412&phone=9876543210",
        max_age=3600,
        session_id="olostep-s1",
    )
    assert first["status"] == "ok"
    assert first["cached"] is False
    assert "ORD-77412" not in first["masked_url"]
    assert "9876543210" not in first["masked_url"]
    assert "{{ORDER_ID}}" in first["masked_url"]
    assert "{{USER_PHONE}}" in first["masked_url"]
    assert "Full refund" in first["markdown"]
    assert mock_client.scrapes.create.call_count == 1
    called_kwargs = mock_client.scrapes.create.call_args.kwargs
    assert called_kwargs["formats"] == ["markdown"]
    assert "9876543210" not in called_kwargs["url_to_scrape"]

    # Second call hits 3600s cache without consuming another Olostep credit
    second = scrape_policy_or_portal(
        "https://airline.example.com/refund?order=ORD-77412&phone=9876543210",
        max_age=3600,
        session_id="olostep-s1",
    )
    assert second["cached"] is True
    assert mock_client.scrapes.create.call_count == 1

    # Olostep_BaseError is caught cleanly
    clear_olostep_cache()
    mock_client.scrapes.create.side_effect = Olostep_BaseError("rate limit exceeded")
    err = scrape_policy_or_portal("https://airline.example.com/help", session_id="olostep-s1")
    assert err["status"] == "error"
    assert err["error_type"] == "Olostep_BaseError"
    assert "rate limit" in err["error"]


def test_research_errand_answer_masks_and_uses_create_and_get(monkeypatch: pytest.MonkeyPatch) -> None:
    pii_vault.clear_session("olostep-s2")
    monkeypatch.setenv("OLOSTEP_API_KEY", "fake-live-key")

    mock_client = MagicMock()
    mock_client.answers.create.return_value = SimpleNamespace(id="ans-999")
    mock_client.answers.get.return_value = SimpleNamespace(
        id="ans-999",
        answer="Submit cancellation claim via support portal within 14 days.",
        sources=["https://horizonair.example.com/refund-policy"],
    )
    monkeypatch.setattr(olostep_tool, "Olostep", MagicMock(return_value=mock_client))

    res = research_errand_answer(
        "What are Horizon Air refund rules for Order ORD-A3-7741 and phone +91 98765 43210?",
        session_id="olostep-s2",
    )
    assert res["status"] == "ok"
    assert res["answer_id"] == "ans-999"
    assert "Submit cancellation claim" in res["answer"]
    assert res["sources"] == ["https://horizonair.example.com/refund-policy"]
    assert "ORD-A3-7741" not in res["masked_query"]
    assert "98765" not in res["masked_query"]
    assert "{{ORDER_ID}}" in res["masked_query"]
    assert "{{USER_PHONE}}" in res["masked_query"]

    mock_client.answers.create.assert_called_once()
    assert "98765" not in mock_client.answers.create.call_args.kwargs["task"]
    mock_client.answers.get.assert_called_once_with(answer_id="ans-999")

    # Olostep_BaseError handling on answers
    mock_client.answers.create.side_effect = Olostep_BaseError("upstream error")
    err = research_errand_answer("Check clinic hours", session_id="olostep-s2")
    assert err["status"] == "error"
    assert err["error_type"] == "Olostep_BaseError"


def test_demo_seed_endpoint_populates_realistic_a3_scenario(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = MemoryStore(db_path=tmp_path / "demo_seed.db")
    monkeypatch.setattr(main_module, "memory_store", store)

    client = TestClient(main_module.app)
    res = client.post("/api/demo/seed")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "seeded"
    assert data["inbox_count"] == 4
    subjects = " ".join(m["subject"] for m in data["inbox"])
    assert "Refund" in subjects
    assert "Utility Bill" in subjects
    assert "Clinic Appointment" in subjects
    assert "Urgent Vendor Invoice" in subjects
    assert data["memories_added"] == 3

    # Idempotent repeat seed does not duplicate memories
    res2 = client.post("/api/demo/seed")
    assert res2.status_code == 200
    assert res2.json()["memories_added"] == 0

    ws = client.get("/api/workspace").json()
    assert len(ws["inbox"]) == 4
    assert len(ws["calendar"]) == 3
    assert len(ws["bills"]) == 3
