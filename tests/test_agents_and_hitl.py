"""Unit tests for PII Masking Vault, ADK sub-agents, orchestrator, and Tier 0/1/2 HITL."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.main as main_module
from backend.agents.orchestrator import build_orchestrator, select_matching_skills
from backend.agents.sub_agents import build_ephemeral_subagents
from backend.guardrails.hitl_executor import (
    approve_and_execute_action,
    record_tier1_draft,
    reject_action,
    request_tier2_approval,
)
from backend.guardrails.pii_masker import PIIMaskingVault, pii_vault
from backend.memory import ActionStatus, MemoryStore
from backend.tools.inbox_tool import list_sent_emails
from backend.tools.olostep_tool import scrape_url, web_answer


def test_pii_masking_vault_and_external_web_masking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OLOSTEP_API_KEY", "")
    vault = PIIMaskingVault()
    raw = (
        "Check refund for Order ORD-99218, phone +91 98765 43210, "
        "card 4111 2222 3333 4444, address 42 MG Road, Bengaluru 560001."
    )
    masked = vault.mask_text(raw, session_id="s1")
    assert "{{ORDER_ID}}" in masked.masked_text
    assert "{{USER_PHONE}}" in masked.masked_text
    assert "{{USER_CARD}}" in masked.masked_text
    assert "{{USER_ADDRESS}}" in masked.masked_text
    assert "98765" not in masked.masked_text
    assert "4111" not in masked.masked_text
    assert "ORD-99218" not in masked.masked_text

    # Unapproved unmasking must be blocked
    with pytest.raises(PermissionError):
        vault.unmask_local(masked.masked_text, session_id="s1", approved=False)

    # Approved local execution unmasking restores values
    restored = vault.unmask_local(masked.masked_text, session_id="s1", approved=True)
    assert restored == raw

    # External Olostep tools automatically mask outbound queries
    pii_vault.clear_session("web-test")
    ans = web_answer(
        "What is the refund policy for order ORD-77412 with phone 9876543210?",
        session_id="web-test",
    )
    assert "ORD-77412" not in ans["masked_query"]
    assert "9876543210" not in ans["masked_query"]
    assert "{{ORDER_ID}}" in ans["masked_query"]
    assert "{{USER_PHONE}}" in ans["masked_query"]

    scr = scrape_url("https://vendor.example.com/status?order=ORD-77412", session_id="web-test")
    assert "ORD-77412" not in scr["masked_url"]
    assert "{{ORDER_ID}}" in scr["masked_url"]


def test_orchestrator_and_subagents_structure() -> None:
    agent = build_orchestrator(user_query="Chase my airline refund and check upcoming bills")
    assert agent.name == "saathi_orchestrator"
    assert "{" not in str(agent.instruction)
    assert "}" not in str(agent.instruction)
    sub_names = [sa.name for sa in agent.sub_agents]
    assert sub_names == [
        "inbox_calendar_agent",
        "errand_finance_agent",
        "web_research_agent",
    ]
    for sa in agent.sub_agents:
        assert "{" not in str(sa.instruction)
        assert "}" not in str(sa.instruction)

    matched = select_matching_skills("I need to track a pending refund for a cancelled order")
    assert any(s["name"] == "refund_chaser" for s in matched)

    # Verify sub-agents build cleanly standalone
    subs = build_ephemeral_subagents()
    assert len(subs) == 3


def test_tiered_hitl_enforcement_and_approve_endpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_path = tmp_path / "hitl_test.db"
    store = MemoryStore(db_path=db_path)
    monkeypatch.setattr(main_module, "memory_store", store)

    # Tier 1: Draft runs autonomously and logs DRAFTED
    draft = record_tier1_draft(
        store,
        agent_name="inbox_calendar_agent",
        action_type="draft_email",
        payload={"recipient": "ananya@example.com", "subject": "Slides", "body": "Looks great!"},
        idempotency_key="draft_email:msg-101:1",
    )
    assert draft["tier"] == "TIER_1"
    assert draft["status"] == ActionStatus.DRAFTED.value

    # Tier 2: Send Email NEVER executes directly; logs PENDING_APPROVAL and returns card
    pii_vault.clear_session("default")
    masked_res = pii_vault.mask_text("Please call +91 98765 43210 about ORD-55110", session_id="default")
    before_sent_count = len(list_sent_emails())

    card = request_tier2_approval(
        store,
        agent_name="inbox_calendar_agent",
        action_type="send_email",
        title="Send escalation email",
        payload={
            "recipient": "support@vendor.example.com",
            "subject": "Refund Escalation",
            "body": masked_res.masked_text,
        },
        idempotency_key="send_email:ORD-55110:1",
    )
    assert card["card_type"] == "approval_request"
    assert card["tier"] == "TIER_2"
    assert card["status"] == ActionStatus.PENDING_APPROVAL.value
    assert card["approve_endpoint"] == f"/api/actions/{card['action_id']}/approve"
    # Email was NOT sent before approval
    assert len(list_sent_emails()) == before_sent_count

    # Approve via FastAPI endpoint /api/actions/{id}/approve -> executes & unmasks locally
    client = TestClient(main_module.app)
    resp = client.post(f"/api/actions/{card['action_id']}/approve")
    assert resp.status_code == 200
    data = resp.json()
    assert data["action"]["status"] == ActionStatus.EXECUTED.value
    assert data["execution_result"]["status"] == "sent"
    assert "+91 98765 43210" in data["execution_result"]["body"]
    assert "ORD-55110" in data["execution_result"]["body"]
    assert len(list_sent_emails()) == before_sent_count + 1

    # Re-approving is idempotent and does not execute twice
    resp2 = client.post(f"/api/actions/{card['action_id']}/approve")
    assert resp2.status_code == 200
    assert resp2.json()["already_executed"] is True
    assert len(list_sent_emails()) == before_sent_count + 1


def test_tier2_reject_prevents_execution(tmp_path: Path) -> None:
    store = MemoryStore(db_path=tmp_path / "reject_test.db")
    card = request_tier2_approval(
        store,
        agent_name="errand_finance_agent",
        action_type="pay_bill",
        title="Pay BESCOM Electricity",
        payload={"bill_id": "bill-301", "vendor": "BESCOM Electricity", "amount": 1850.0, "currency": "INR"},
        idempotency_key="pay_bill:bill-301:test",
    )
    rejected = reject_action(store, card["action_id"])
    assert rejected["action"]["status"] == ActionStatus.REJECTED.value

    with pytest.raises(ValueError):
        approve_and_execute_action(store, card["action_id"])


def test_draft_promote_and_unmasked_preview(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = MemoryStore(db_path=tmp_path / "preview_test.db")
    monkeypatch.setattr(main_module, "memory_store", store)

    pii_vault.clear_session("dashboard")
    masked_msg = pii_vault.mask_text("Call +91 98765 43210 for Order ORD-88123", session_id="dashboard")
    draft = record_tier1_draft(
        store,
        agent_name="inbox_calendar_agent",
        action_type="draft_email",
        payload={"recipient": "help@vendor.example.com", "body": masked_msg.masked_text},
        idempotency_key="draft_email:preview-1",
    )
    assert draft["status"] == ActionStatus.DRAFTED.value

    client = TestClient(main_module.app)
    actions_res = client.get("/api/actions?include_preview=true&session_id=dashboard").json()
    item = actions_res["items"][0]
    assert "{{USER_PHONE}}" in item["payload"]["body"]
    assert "+91 98765 43210" in item["unmasked_preview"]["body"]
    assert "ORD-88123" in item["unmasked_preview"]["body"]

    # Promote DRAFTED -> PENDING_APPROVAL -> Approve & Execute
    promoted = client.post(f"/api/actions/{draft['id']}/submit")
    assert promoted.status_code == 200
    assert promoted.json()["action"]["status"] == ActionStatus.PENDING_APPROVAL.value

    approved = client.post(f"/api/actions/{draft['id']}/approve?session_id=dashboard")
    assert approved.status_code == 200
    assert approved.json()["action"]["status"] == ActionStatus.EXECUTED.value
    assert "+91 98765 43210" in approved.json()["execution_result"]["body"]
