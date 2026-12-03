"""Tests for Google ADK ParallelAgent Morning Briefing, AgentTool registration, and spending/anomaly guardrails."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from google.adk.agents import ParallelAgent
from google.adk.tools import AgentTool

import backend.main as main_module
import backend.memory.user_profile as user_profile_module
from backend.agents.orchestrator import (
    build_morning_briefing_parallel_agent,
    build_orchestrator,
)
from backend.guardrails.hitl_executor import request_tier2_approval
from backend.guardrails.policy_guardrail import evaluate_action_guardrails
from backend.memory import (
    ActionStatus,
    MemoryStore,
    SafetyLimits,
    parse_safety_limits,
    reset_user_snapshot_cache,
)


def test_orchestrator_has_agent_tools_and_parallel_agent(tmp_path: Path) -> None:
    store = MemoryStore(db_path=tmp_path / "adk_struct.db")
    orchestrator = build_orchestrator("Morning Briefing", store=store, mode="sandbox")

    agent_tools = [t for t in orchestrator.tools if isinstance(t, AgentTool)]
    agent_tool_names = {t.agent.name for t in agent_tools}
    assert agent_tool_names == {
        "inbox_calendar_agent",
        "errand_finance_agent",
        "web_research_agent",
    }

    sub_agent_names = {a.name for a in orchestrator.sub_agents}
    assert sub_agent_names == {
        "inbox_calendar_agent",
        "errand_finance_agent",
        "web_research_agent",
    }

    parallel_agent = build_morning_briefing_parallel_agent(store=store, mode="sandbox")
    assert isinstance(parallel_agent, ParallelAgent)
    assert parallel_agent.name == "morning_briefing_parallel_agent"
    assert [a.name for a in parallel_agent.sub_agents] == [
        "inbox_calendar_agent",
        "errand_finance_agent",
        "web_research_agent",
    ]


def test_policy_guardrails_flag_overspend_and_unverified_sender(tmp_path: Path) -> None:
    limits = SafetyLimits(
        max_single_payment_inr=5000.0,
        require_explicit_approval_for_external_emails=True,
        flag_unverified_senders=True,
    )

    # Normal trusted BESCOM bill under cap passes without alerts
    bescom_alerts = evaluate_action_guardrails(
        "pay_bill",
        {
            "vendor": "BESCOM Electricity",
            "amount": 1850.0,
            "currency": "INR",
            "sender": "ebill@bescom.example.org",
            "title": "Pay BESCOM Electricity bill (INR 1850.0)",
        },
        limits=limits,
    )
    assert bescom_alerts == []

    # Suspicious ₹18,500 Urgent Vendor Invoice triggers both spending cap & anomaly alerts
    suspicious_alerts = evaluate_action_guardrails(
        "pay_bill",
        {
            "vendor": "Urgent Vendor Invoice",
            "amount": 18500.0,
            "currency": "INR",
            "sender": "accounts@urgent-vendor-billing.example.net",
            "subject": "Urgent Vendor Invoice #INV-9981 — INR 18,500 Due Immediately",
            "title": "Pay Urgent Vendor Invoice bill (INR 18500.0)",
        },
        limits=limits,
    )
    codes = {a["code"] for a in suspicious_alerts}
    assert "SPENDING_LIMIT_EXCEEDED" in codes
    assert "ANOMALY_UNVERIFIED_SENDER" in codes

    # Tier 2 HITL queueing preserves guardrail_alerts on stored payload & returned card
    store = MemoryStore(db_path=tmp_path / "guardrail_hitl.db")
    card = request_tier2_approval(
        store,
        agent_name="errand_finance_agent",
        action_type="pay_bill",
        title="Pay Urgent Vendor Invoice bill (INR 18500.0)",
        payload={
            "bill_id": "bill-urgent-9981",
            "vendor": "Urgent Vendor Invoice",
            "amount": 18500.0,
            "currency": "INR",
            "sender": "accounts@urgent-vendor-billing.example.net",
        },
        idempotency_key="bill-pay:bill-urgent-9981:test",
    )
    assert card["status"] == ActionStatus.PENDING_APPROVAL.value
    card_codes = {a["code"] for a in card["guardrail_alerts"]}
    assert card_codes == {"SPENDING_LIMIT_EXCEEDED", "ANOMALY_UNVERIFIED_SENDER"}

    logged_rows = [row for row in store.list_action_log() if row["id"] == card["action_id"]]
    assert len(logged_rows) == 1
    assert len(logged_rows[0]["payload"]["guardrail_alerts"]) == 2


def test_morning_briefing_parallel_trace_and_suspicious_bill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = MemoryStore(db_path=tmp_path / "briefing.db")
    monkeypatch.setattr(main_module, "memory_store", store)

    client = TestClient(main_module.app)
    seed_res = client.post("/api/demo/seed")
    assert seed_res.status_code == 200

    res = client.post(
        "/api/chat",
        json={"message": "Morning Briefing", "session_id": "briefing-test", "mode": "sandbox"},
    )
    assert res.status_code == 200
    data = res.json()

    assert data["parallel_execution"] is True
    assert data["adk_parallel_agent_name"] == "morning_briefing_parallel_agent"
    assert isinstance(data["total_parallel_ms"], float)
    assert data["total_parallel_ms"] >= 0

    timings = data["agent_timings"]
    assert [t["agent"] for t in timings] == [
        "inbox_calendar_agent",
        "errand_finance_agent",
        "web_research_agent",
    ]
    for timing in timings:
        assert isinstance(timing["duration_ms"], float)
        assert timing["duration_ms"] >= 0
        assert timing["status"] == "completed"

    cards = data["approval_cards"]
    urgent_cards = [c for c in cards if "Urgent Vendor Invoice" in c["title"]]
    assert len(urgent_cards) == 1
    urgent_codes = {a["code"] for a in urgent_cards[0]["guardrail_alerts"]}
    assert urgent_codes == {"SPENDING_LIMIT_EXCEEDED", "ANOMALY_UNVERIFIED_SENDER"}

    normal_bill_cards = [
        c for c in cards if c["action_type"] == "pay_bill" and "Urgent Vendor Invoice" not in c["title"]
    ]
    assert normal_bill_cards
    for normal_card in normal_bill_cards:
        assert normal_card["guardrail_alerts"] == []


def test_configurable_safety_limits_endpoints_and_user_md_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    temp_user_md = tmp_path / "USER.md"
    temp_user_md.write_text(
        "# USER.md\n\n"
        "## Preferences\n- Primary city: Bengaluru\n\n"
        "## Safety Limits & Anomaly Guardrails\n"
        "- max_single_payment_inr: 5000\n"
        "- require_explicit_approval_for_external_emails: true\n"
        "- flag_unverified_senders: true\n"
        "- trusted_senders: support@horizonair.example.com, ebill@bescom.example.org\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(user_profile_module, "USER_MD_PATH", temp_user_md)
    reset_user_snapshot_cache()
    try:
        parsed_initial = parse_safety_limits(temp_user_md.read_text(encoding="utf-8"))
        assert parsed_initial.max_single_payment_inr == 5000.0
        assert parsed_initial.require_explicit_approval_for_external_emails is True

        store = MemoryStore(db_path=tmp_path / "limits.db")
        monkeypatch.setattr(main_module, "memory_store", store)
        client = TestClient(main_module.app)

        get_res = client.get("/api/guardrails/limits")
        assert get_res.status_code == 200
        assert get_res.json()["safety_limits"]["max_single_payment_inr"] == 5000.0

        put_res = client.put(
            "/api/guardrails/limits",
            json={
                "max_single_payment_inr": 2500.0,
                "require_explicit_approval_for_external_emails": False,
            },
        )
        assert put_res.status_code == 200
        updated = put_res.json()["safety_limits"]
        assert updated["max_single_payment_inr"] == 2500.0
        assert updated["require_explicit_approval_for_external_emails"] is False

        mem_res = client.get("/api/memory")
        assert mem_res.status_code == 200
        assert mem_res.json()["frozen_snapshot"]["safety_limits"]["max_single_payment_inr"] == 2500.0
        assert "max_single_payment_inr: 2500" in temp_user_md.read_text(encoding="utf-8")
    finally:
        reset_user_snapshot_cache()
