"""Unit tests for Saathi AI Memory & Self-Learning layer."""

from __future__ import annotations

import sqlite3
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from backend.agents.orchestrator import build_orchestrator
from backend.memory import (
    ActionStatus,
    MemoryStore,
    create_or_update_skill,
    get_skill,
    list_skills,
    load_frozen_user_snapshot,
    reset_user_snapshot_cache,
)


def test_fts5_search_and_delete_sync(tmp_path: Path) -> None:
    db_path = tmp_path / "saathi_test.db"
    store = MemoryStore(db_path=db_path)

    m1 = store.add_memory("IndiGo airline refund #IND-991 is pending 4200 INR", category="finance")
    store.add_memory("Dentist appointment at Indiranagar Clinic on Tuesday", category="calendar")
    store.add_memory("Prefers concise bullet summaries for morning inbox triage", category="preferences")

    hits = store.search_memories("airline refund")
    assert len(hits) == 1
    assert hits[0]["id"] == m1["id"]
    assert "IND-991" in hits[0]["content"]

    # Punctuation-heavy query should safely fall back to sanitized FTS tokens
    punct_hits = store.search_memories("Dentist? Indiranagar!")
    assert len(punct_hits) == 1
    assert "Indiranagar" in punct_hits[0]["content"]

    # Empty query returns recent memories
    assert len(store.search_memories("   ")) == 3

    # Delete trigger removes row from FTS5 index
    assert store.delete_memory(m1["id"]) is True
    assert store.search_memories("airline refund") == []


def test_action_log_schema_and_idempotency(tmp_path: Path) -> None:
    db_path = tmp_path / "saathi_actions.db"
    store = MemoryStore(db_path=db_path)

    with sqlite3.connect(db_path) as conn:
        cols = [row[1] for row in conn.execute("PRAGMA table_info(action_log)").fetchall()]
    assert cols == [
        "id",
        "timestamp",
        "agent_name",
        "action_type",
        "tier",
        "payload_json",
        "status",
        "idempotency_key",
    ]

    key = "pay_bill:bill-301:2026-12-05"
    first = store.log_action(
        agent_name="finance_subagent",
        action_type="pay_bill",
        tier="hitl_required",
        payload={"bill_id": "bill-301", "amount": 1850.0},
        status=ActionStatus.PENDING_APPROVAL,
        idempotency_key=key,
    )
    assert first["created"] is True
    assert first["status"] == "PENDING_APPROVAL"

    # Duplicate write with same idempotency_key must not create a second row
    duplicate = store.log_action(
        agent_name="finance_subagent",
        action_type="pay_bill",
        tier="hitl_required",
        payload={"bill_id": "bill-301", "amount": 1850.0},
        status=ActionStatus.EXECUTED,
        idempotency_key=key,
    )
    assert duplicate["created"] is False
    assert duplicate["id"] == first["id"]
    assert duplicate["status"] == "PENDING_APPROVAL"
    assert len(store.list_action_log()) == 1

    # Valid lifecycle status transitions
    for next_status in (
        ActionStatus.APPROVED,
        ActionStatus.EXECUTED,
        ActionStatus.DRAFTED,
        ActionStatus.REJECTED,
    ):
        updated = store.update_action_status(key, next_status)
        assert updated is not None
        assert updated["status"] == next_status.value

    # Invalid status must be rejected
    with pytest.raises(ValueError):
        store.log_action(
            agent_name="comms_subagent",
            action_type="send_email",
            tier="hitl_required",
            payload={"to": "a@example.com"},
            status="INVALID_STATUS",
            idempotency_key="send_email:1",
        )


def test_frozen_user_snapshot_is_immutable_and_cached(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    user_md = tmp_path / "USER.md"
    user_md.write_text("# Profile\n- Name: Aniket\n- Timezone: IST\n", encoding="utf-8")

    import backend.memory.user_profile as up

    reset_user_snapshot_cache()
    monkeypatch.setattr(up, "USER_MD_PATH", user_md)

    snap1 = load_frozen_user_snapshot()
    assert "Name: Aniket" in snap1.summary

    # Immutable dataclass prevents mutation
    with pytest.raises(FrozenInstanceError):
        snap1.summary = "mutated"  # type: ignore[misc]

    # Mid-session edit to USER.md does not mutate frozen session snapshot
    user_md.write_text("# Profile\n- Name: Changed\n", encoding="utf-8")
    snap2 = load_frozen_user_snapshot()
    assert snap2 is snap1
    assert "Name: Aniket" in snap2.summary

    # Force reload picks up changes on explicit restart
    snap3 = load_frozen_user_snapshot(force_reload=True)
    assert "Name: Changed" in snap3.summary

    reset_user_snapshot_cache()


def test_starter_skills_and_dynamic_skill_creation(tmp_path: Path) -> None:
    starter_skills = list_skills()
    starter_names = {s["name"] for s in starter_skills}
    assert {"refund_chaser", "bill_manager"}.issubset(starter_names)

    # Create a new learned skill in temp dir
    created = create_or_update_skill(
        skill_name="Flight Delay Claim",
        trigger_pattern="User asks to file compensation for a delayed flight",
        steps_markdown="1. Fetch booking PNR from inbox.\n2. Draft compensation email for HITL approval.",
        skills_dir=tmp_path,
    )
    assert created["status"] == "created"
    assert created["skill_name"] == "flight_delay_claim"
    skill_path = Path(created["file_path"])
    assert skill_path.exists()

    fetched = get_skill("Flight Delay Claim", skills_dir=tmp_path)
    assert fetched is not None
    assert "Fetch booking PNR" in fetched["content"]

    # Update existing skill preserves created_at and updates steps
    updated = create_or_update_skill(
        skill_name="Flight Delay Claim",
        trigger_pattern="User asks to file DGCA or airline delay compensation",
        steps_markdown="1. Fetch PNR.\n2. Verify delay > 2h.\n3. Queue HITL claim email.",
        skills_dir=tmp_path,
    )
    assert updated["status"] == "updated"
    assert "Verify delay > 2h" in updated["content"]
    assert len(list_skills(skills_dir=tmp_path)) == 1


def test_orchestrator_injects_frozen_snapshot_and_skill_tool() -> None:
    reset_user_snapshot_cache()
    agent = build_orchestrator()
    assert "Frozen User Snapshot" in str(agent.instruction)
    assert "refund_chaser" in str(agent.instruction)
    tool_names = {getattr(t, "__name__", str(t)) for t in agent.tools}
    assert {"recall_memory", "save_memory", "learn_skill", "list_skills"}.issubset(tool_names)
