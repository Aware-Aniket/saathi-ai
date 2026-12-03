"""Unit and integration tests for Composio real-app tools, Mode Switcher, and SQLite web_cache."""

from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from olostep import Olostep_BaseError

import backend.main as main_module
import backend.tools.composio_tools as composio_tools
import backend.tools.olostep_tool as olostep_tool
from backend.guardrails.pii_masker import pii_vault
from backend.memory import ActionStatus, MemoryStore
from backend.tools.olostep_tool import (
    clear_olostep_cache,
    research_errand_answer,
    scrape_policy_or_portal,
)


def test_sqlite_web_cache_and_olostep_credit_saving_and_backoff(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = MemoryStore(db_path=tmp_path / "web_cache_test.db")
    clear_olostep_cache(store=store)
    pii_vault.clear_session("cache-s1")
    monkeypatch.setenv("OLOSTEP_API_KEY", "fake-live-key")

    sleep_calls: list[float] = []
    monkeypatch.setattr(olostep_tool.time, "sleep", lambda d: sleep_calls.append(d))

    # Simulate transient rate limit followed by success to test exponential backoff
    mock_client = MagicMock()
    mock_client.scrapes.create.side_effect = [
        Olostep_BaseError("429 rate limit exceeded"),
        Olostep_BaseError("429 temporary busy"),
        SimpleNamespace(
            id="scr-backoff-1",
            credits_consumed=1,
            markdown_content="# Airline Policy\nRefund within 5 business days.",
        ),
    ]
    monkeypatch.setattr(olostep_tool, "Olostep", MagicMock(return_value=mock_client))

    first = scrape_policy_or_portal(
        "https://airline.example.com/policy?order=ORD-77412",
        max_age=3600,
        session_id="cache-s1",
        store=store,
    )
    assert first["status"] == "ok"
    assert first["cached"] is False
    assert sleep_calls == [0.5, 1.0]  # Exponential backoff delays
    assert mock_client.scrapes.create.call_count == 3
    assert mock_client.scrapes.create.call_args.kwargs["formats"] == ["markdown"]

    # Second scrape hits persistent SQLite web_cache across a fresh MemoryStore instance
    store_reloaded = MemoryStore(db_path=tmp_path / "web_cache_test.db")
    second = scrape_policy_or_portal(
        "https://airline.example.com/policy?order=ORD-77412",
        max_age=3600,
        session_id="cache-s1",
        store=store_reloaded,
    )
    assert second["cached"] is True
    assert second["cache_source"] == "sqlite_web_cache"
    assert "Refund within 5 business days" in second["markdown"]
    assert mock_client.scrapes.create.call_count == 3

    # Verify memory pre-check avoids external Olostep call when web_policy memory exists
    store.add_memory(
        "Cached policy: Indigo offers full refund for >3h flight delay.",
        category="web_policy",
        source="olostep",
    )
    mem_hit = research_errand_answer("Indigo flight delay refund", session_id="cache-s1", store=store)
    assert mem_hit["cached"] is True
    assert mem_hit["cache_source"] == "sqlite_memory"
    assert mock_client.answers.create.call_count == 0


def test_sqlite_web_cache_ttl_expiration(tmp_path: Path) -> None:
    store = MemoryStore(db_path=tmp_path / "ttl_test.db")
    store.set_cached_web_response("k1", "https://example.com", "# Cached", ttl_seconds=1)
    assert store.get_cached_web_response("k1") is not None
    time.sleep(1.05)
    assert store.get_cached_web_response("k1") is None


def test_composio_integration_status_and_connect_endpoints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    composio_tools.clear_integrations_status_cache()
    monkeypatch.setenv("COMPOSIO_API_KEY", "fake-composio-key")

    mock_session = MagicMock()
    mock_session.toolkits.return_value = SimpleNamespace(
        items=[
            SimpleNamespace(slug="gmail", connection=SimpleNamespace(is_active=True)),
            SimpleNamespace(slug="googlecalendar", connection=SimpleNamespace(is_active=False)),
        ]
    )
    mock_session.authorize.return_value = SimpleNamespace(
        id="ca_test_123",
        status="INITIATED",
        redirect_url="https://connect.composio.dev/link/test-oauth",
    )

    mock_client = MagicMock()
    mock_client.create.return_value = mock_session
    mock_client.connected_accounts.list.return_value = SimpleNamespace(
        items=[SimpleNamespace(id="ca_gmail_active", toolkit=SimpleNamespace(slug="gmail"))]
    )
    monkeypatch.setattr(composio_tools, "Composio", MagicMock(return_value=mock_client))

    client = TestClient(main_module.app)
    status_res = client.get("/api/integrations/status")
    assert status_res.status_code == 200
    apps = status_res.json()["apps"]
    assert apps["gmail"]["connected"] is True
    assert apps["gmail"]["account_id"] == "ca_gmail_active"
    assert apps["googlecalendar"]["connected"] is False

    connect_res = client.post(
        "/api/integrations/connect/calendar",
        json={"callback_url": "http://127.0.0.1:5173"},
    )
    assert connect_res.status_code == 200
    assert connect_res.json()["app"] == "googlecalendar"
    assert connect_res.json()["redirect_url"] == "https://connect.composio.dev/link/test-oauth"


def test_composio_tiered_hitl_enforcement_and_live_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    composio_tools.clear_integrations_status_cache()
    store = MemoryStore(db_path=tmp_path / "composio_hitl.db")
    monkeypatch.setattr(main_module, "memory_store", store)
    monkeypatch.setenv("COMPOSIO_API_KEY", "fake-composio-key")
    pii_vault.clear_session("live-s1")

    mock_session = MagicMock()
    mock_session.toolkits.return_value = SimpleNamespace(
        items=[
            SimpleNamespace(slug="gmail", connection=SimpleNamespace(is_active=True)),
            SimpleNamespace(slug="googlecalendar", connection=SimpleNamespace(is_active=True)),
        ]
    )
    mock_client = MagicMock()
    mock_client.create.return_value = mock_session
    mock_client.connected_accounts.list.return_value = SimpleNamespace(items=[])

    def _fake_execute(slug: str, arguments: dict, **kwargs):
        if slug == "GMAIL_FETCH_EMAILS":
            return {
                "successful": True,
                "data": {
                    "messages": [
                        {
                            "messageId": "gm-1",
                            "sender": "billing@isp.example.com",
                            "subject": "Urgent: Invoice ORD-99210",
                            "snippet": "Call +91 98765 43210 for refund",
                            "messageTimestamp": "2026-12-03T08:00:00Z",
                        }
                    ]
                },
            }
        if slug == "GOOGLECALENDAR_EVENTS_LIST":
            return {
                "successful": True,
                "data": {
                    "items": [
                        {
                            "id": "gc-1",
                            "summary": "Live Standup",
                            "start": {"dateTime": "2026-12-03T10:00:00+05:30"},
                            "end": {"dateTime": "2026-12-03T10:30:00+05:30"},
                            "location": "Meet",
                        }
                    ]
                },
            }
        if slug == "GOOGLECALENDAR_FIND_FREE_SLOTS":
            return {"successful": True, "data": {"calendars": {"primary": {"busy": []}}}}
        if slug == "GMAIL_CREATE_EMAIL_DRAFT":
            return {"successful": True, "data": {"id": "draft-live-77"}}
        if slug == "GMAIL_SEND_EMAIL":
            return {"successful": True, "data": {"id": "sent-live-88"}}
        if slug == "GOOGLECALENDAR_CREATE_EVENT":
            return {"successful": True, "data": {"id": "evt-live-99"}}
        raise AssertionError(f"Unexpected slug: {slug}")

    mock_client.tools.execute.side_effect = _fake_execute
    monkeypatch.setattr(composio_tools, "Composio", MagicMock(return_value=mock_client))

    # Tier 0: Reads run autonomously in live mode
    emails = composio_tools.fetch_recent_emails(mode="live", session_id="live-s1")
    assert emails["source"] == "composio_gmail"
    assert len(emails["emails"]) == 1
    assert "{{USER_PHONE}}" in emails["emails"][0]["snippet"]

    events = composio_tools.list_upcoming_events(mode="live")
    assert events["source"] == "composio_googlecalendar"
    assert events["events"][0]["title"] == "Live Standup"

    free = composio_tools.find_free_slots(
        "2026-12-03T17:30:00+05:30", "2026-12-03T18:00:00+05:30", mode="live"
    )
    assert free["is_free"] is True

    # Tier 1: create_gmail_draft executes draft creation and logs DRAFTED
    draft = composio_tools.create_gmail_draft(
        recipient_email="support@isp.example.com",
        subject="Refund ORD-99210",
        body="Call +91 98765 43210",
        mode="live",
        session_id="live-s1",
        store=store,
    )
    assert draft["status"] == ActionStatus.DRAFTED.value
    assert draft["payload"]["gmail_draft_id"] == "draft-live-77"

    # Tier 2: send_gmail_message & create_calendar_event NEVER execute directly
    send_card = composio_tools.send_gmail_message(
        recipient_email="support@isp.example.com",
        subject="Send Refund ORD-99210",
        body="Call +91 98765 43210",
        mode="live",
        session_id="live-s1",
        store=store,
    )
    cal_card = composio_tools.create_calendar_event(
        summary="Clinic Visit",
        start_datetime="2026-12-03T17:30:00+05:30",
        end_datetime="2026-12-03T18:00:00+05:30",
        mode="live",
        session_id="live-s1",
        store=store,
    )
    assert send_card["status"] == ActionStatus.PENDING_APPROVAL.value
    assert cal_card["status"] == ActionStatus.PENDING_APPROVAL.value

    executed_slugs = [c.args[0] for c in mock_client.tools.execute.call_args_list]
    assert "GMAIL_SEND_EMAIL" not in executed_slugs
    assert "GOOGLECALENDAR_CREATE_EVENT" not in executed_slugs

    # Approve via FastAPI -> fires real Composio execution with unmasked PII
    client = TestClient(main_module.app)
    ws_live = client.get("/api/workspace", params={"mode": "live"}).json()
    assert ws_live["mode"] == "live"
    assert ws_live["calendar"][0]["title"] == "Live Standup"

    ws_sandbox = client.get("/api/workspace", params={"mode": "sandbox"}).json()
    assert ws_sandbox["mode"] == "sandbox"

    r_send = client.post(f"/api/actions/{send_card['action_id']}/approve", params={"session_id": "live-s1"})
    assert r_send.status_code == 200
    assert r_send.json()["execution_result"]["provider"] == "composio_gmail"

    r_cal = client.post(f"/api/actions/{cal_card['action_id']}/approve", params={"session_id": "live-s1"})
    assert r_cal.status_code == 200
    assert r_cal.json()["execution_result"]["provider"] == "composio_googlecalendar"

    executed_slugs_after = [c.args[0] for c in mock_client.tools.execute.call_args_list]
    assert "GMAIL_SEND_EMAIL" in executed_slugs_after
    assert "GOOGLECALENDAR_CREATE_EVENT" in executed_slugs_after
