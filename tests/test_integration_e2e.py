"""End-to-end pytest integration tests for Saathi AI (Problem Statement A3)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import backend.main as main_module
import backend.memory.skills_manager as skills_manager
import backend.memory.user_profile as user_profile
import backend.tools.olostep_tool as olostep_tool
from backend.agents.orchestrator import build_orchestrator, select_matching_skills
from backend.guardrails.hitl_executor import request_tier2_approval
from backend.guardrails.pii_masker import pii_vault
from backend.memory import (
    ActionStatus,
    MemoryStore,
    create_or_update_skill,
    load_frozen_user_snapshot,
    reset_user_snapshot_cache,
)
from backend.tools.bill_tool import list_upcoming_bills
from backend.tools.inbox_tool import list_sent_emails
from backend.tools.olostep_tool import clear_olostep_cache


def test_integration_frozen_user_snapshot_and_fts5_retrieval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify Frozen USER.md snapshot loading and SQLite + FTS5 memory retrieval via API."""
    user_md = tmp_path / "USER.md"
    user_md.write_text(
        "# Profile\n- Name: Aniket\n- Timezone: Asia/Kolkata\n- Guardrail: Require HITL for Tier 2\n",
        encoding="utf-8",
    )
    reset_user_snapshot_cache()
    monkeypatch.setattr(user_profile, "USER_MD_PATH", user_md)

    store = MemoryStore(db_path=tmp_path / "e2e_mem.db")
    monkeypatch.setattr(main_module, "memory_store", store)
    client = TestClient(main_module.app)

    # Initial frozen snapshot loaded
    snap = load_frozen_user_snapshot()
    assert "Name: Aniket" in snap.summary
    with pytest.raises(FrozenInstanceError):
        snap.summary = "tampered"  # type: ignore[misc]

    # Mutating USER.md mid-session does not affect the frozen snapshot
    user_md.write_text("# Profile\n- Name: MutatedUser\n", encoding="utf-8")

    # Add memories and query via FTS5 endpoint
    r1 = client.post(
        "/api/memory",
        json={"content": "BESCOM electricity meter #MTR-901 due on 5th", "category": "bills"},
    )
    assert r1.status_code == 200
    r2 = client.post(
        "/api/memory",
        json={"content": "Horizon Air flight ORD-A3-7741 delayed by 4 hours", "category": "refunds"},
    )
    assert r2.status_code == 200

    res = client.get("/api/memory", params={"q": "Horizon delayed"})
    assert res.status_code == 200
    body = res.json()
    assert len(body["items"]) == 1
    assert "ORD-A3-7741" in body["items"][0]["content"]
    assert "Name: Aniket" in body["frozen_snapshot"]["summary"]
    assert "MutatedUser" not in body["frozen_snapshot"]["summary"]

    reset_user_snapshot_cache()


def test_integration_self_learning_skill_creation_and_matching(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify self-learning SKILL.md creation, /api/skills flagging, and orchestrator matching."""
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir(parents=True, exist_ok=True)
    # Seed starter skill in isolated dir alongside a newly learned skill
    (skills_dir / "bill_manager.md").write_text(
        "---\nname: bill_manager\ntrigger_pattern: \"pay upcoming utility bill\"\n---\n# Bill Manager\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(skills_manager, "SKILLS_DIR", skills_dir)

    created = create_or_update_skill(
        skill_name="Clinic Conflict Scheduler",
        trigger_pattern="Resolve clinic appointment calendar conflicts and queue confirmation",
        steps_markdown="1. Check calendar conflicts.\n2. Draft hold (Tier 1).\n3. Queue email (Tier 2).",
        skills_dir=skills_dir,
    )
    assert created["status"] == "created"

    client = TestClient(main_module.app)
    skills_resp = client.get("/api/skills")
    assert skills_resp.status_code == 200
    skills_by_name = {s["name"]: s for s in skills_resp.json()["skills"]}
    assert skills_by_name["bill_manager"]["is_starter"] is True
    assert skills_by_name["clinic_conflict_scheduler"]["is_newly_learned"] is True

    matched = select_matching_skills("Please resolve my clinic appointment calendar conflict")
    assert any(s["name"] == "clinic_conflict_scheduler" for s in matched)

    orchestrator = build_orchestrator(user_query="Resolve clinic appointment calendar conflict")
    assert "clinic_conflict_scheduler" in str(orchestrator.instruction)


def test_integration_hitl_tier2_gating_and_idempotency_across_action_types(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify pay_bill, submit_form, and send_email stay PENDING_APPROVAL and cannot double-execute."""
    store = MemoryStore(db_path=tmp_path / "e2e_hitl.db")
    monkeypatch.setattr(main_module, "memory_store", store)
    client = TestClient(main_module.app)
    pii_vault.clear_session("e2e")

    # 1. Bill payment Tier 2 gating
    bill_card = request_tier2_approval(
        store,
        agent_name="errand_finance_agent",
        action_type="pay_bill",
        title="Pay BESCOM Electricity (INR 1850.00)",
        payload={"bill_id": "bill-bescom-dec", "vendor": "BESCOM Electricity", "amount": 1850.0, "currency": "INR"},
        idempotency_key="pay_bill:bill-bescom-dec:2026-12-05",
    )
    # Duplicate request with same idempotency_key must deduplicate to the same action_id
    bill_card_dup = request_tier2_approval(
        store,
        agent_name="errand_finance_agent",
        action_type="pay_bill",
        title="Pay BESCOM Electricity (INR 1850.00)",
        payload={"bill_id": "bill-bescom-dec", "vendor": "BESCOM Electricity", "amount": 1850.0, "currency": "INR"},
        idempotency_key="pay_bill:bill-bescom-dec:2026-12-05",
    )
    assert bill_card_dup["action_id"] == bill_card["action_id"]

    # 2. Form submission Tier 2 gating (with masked phone & address)
    masked_form, _ = pii_vault.mask_payload(
        {
            "form_name": "Clinic Intake Form",
            "fields": {"phone": "+91 98765 43210", "address": "42 MG Road, Bengaluru 560001"},
        },
        session_id="e2e",
    )
    form_card = request_tier2_approval(
        store,
        agent_name="errand_finance_agent",
        action_type="submit_form",
        title="Submit Clinic Intake Form",
        payload=masked_form,
        idempotency_key="submit_form:clinic-intake:2026-12-03",
    )

    # 3. Outbound email Tier 2 gating
    before_sent = len(list_sent_emails())
    masked_email, _ = pii_vault.mask_payload(
        {
            "recipient": "support@horizonair.example.com",
            "subject": "Refund Escalation",
            "body": "Ref Order ORD-A3-7741, callback +91 98765 43210",
        },
        session_id="e2e",
    )
    email_card = request_tier2_approval(
        store,
        agent_name="inbox_calendar_agent",
        action_type="send_email",
        title="Send refund escalation email",
        payload=masked_email,
        idempotency_key="send_email:ORD-A3-7741:e2e",
    )

    # None of the 3 Tier 2 actions have executed yet
    pending = client.get("/api/actions", params={"status": "PENDING_APPROVAL"}).json()["items"]
    assert len(pending) == 3
    assert len(list_sent_emails()) == before_sent

    # Approve bill payment once -> executes; second approve -> already_executed=True
    a1 = client.post(f"/api/actions/{bill_card['action_id']}/approve", params={"session_id": "e2e"})
    assert a1.status_code == 200
    assert a1.json()["action"]["status"] == ActionStatus.EXECUTED.value
    assert a1.json()["execution_result"]["status"] == "paid"

    a1_again = client.post(f"/api/actions/{bill_card['action_id']}/approve", params={"session_id": "e2e"})
    assert a1_again.status_code == 200
    assert a1_again.json()["already_executed"] is True

    # Approve form submission -> executes with local PII unmasking
    a2 = client.post(f"/api/actions/{form_card['action_id']}/approve", params={"session_id": "e2e"})
    assert a2.status_code == 200
    assert a2.json()["execution_result"]["status"] == "submitted"
    assert "+91 98765 43210" in str(a2.json()["execution_result"]["fields"])

    # Approve outbound email -> sends once with local PII unmasking; repeat does not resend
    a3 = client.post(f"/api/actions/{email_card['action_id']}/approve", params={"session_id": "e2e"})
    assert a3.status_code == 200
    assert a3.json()["execution_result"]["status"] == "sent"
    assert "ORD-A3-7741" in a3.json()["execution_result"]["body"]
    assert len(list_sent_emails()) == before_sent + 1

    a3_again = client.post(f"/api/actions/{email_card['action_id']}/approve", params={"session_id": "e2e"})
    assert a3_again.json()["already_executed"] is True
    assert len(list_sent_emails()) == before_sent + 1

    # Confirm all 3 action_log rows are EXECUTED and no duplicates exist
    all_actions = client.get("/api/actions").json()["items"]
    assert len(all_actions) == 3
    assert all(row["status"] == ActionStatus.EXECUTED.value for row in all_actions)
    assert isinstance(list_upcoming_bills(), list)


def test_integration_olostep_and_pii_masking_before_external_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify end-to-end /api/demo/seed + refund errand masks PII before Olostep external calls."""
    clear_olostep_cache()
    pii_vault.clear_session("e2e-web")
    store = MemoryStore(db_path=tmp_path / "e2e_olostep.db")
    monkeypatch.setattr(main_module, "memory_store", store)
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setenv("OLOSTEP_API_KEY", "fake-olostep-key")

    mock_client = MagicMock()
    mock_client.answers.create.return_value = SimpleNamespace(id="ans-e2e-1")
    mock_client.answers.get.return_value = SimpleNamespace(
        id="ans-e2e-1",
        answer="Horizon Air refunds delayed flights over 3h within 5 business days.",
        sources=["https://horizonair.example.com/refunds"],
    )
    monkeypatch.setattr(olostep_tool, "Olostep", MagicMock(return_value=mock_client))

    client = TestClient(main_module.app)
    seed_res = client.post("/api/demo/seed")
    assert seed_res.status_code == 200

    chat_res = client.post(
        "/api/chat",
        json={
            "message": "Chase my refund for Order ORD-A3-7741 and call +91 98765 43210 if needed",
            "session_id": "e2e-web",
        },
    )
    assert chat_res.status_code == 200
    payload = chat_res.json()
    assert payload["pii_redacted_count"] >= 2
    assert "ORD-A3-7741" not in payload["masked_input"]
    assert "98765" not in payload["masked_input"]
    assert "web_research_agent" in payload["sub_agents_used"]
    assert "research_errand_answer" in payload["olostep_tools_used"]

    # Confirm Olostep was invoked with zero raw PII
    sent_task = mock_client.answers.create.call_args.kwargs["task"]
    assert "98765" not in sent_task
    assert "ORD-A3-7741" not in sent_task

    # Confirm Tier 1 draft + Tier 2 pending approval were logged
    actions = client.get("/api/actions").json()["items"]
    statuses = {a["status"] for a in actions}
    assert {"DRAFTED", "PENDING_APPROVAL"}.issubset(statuses)
