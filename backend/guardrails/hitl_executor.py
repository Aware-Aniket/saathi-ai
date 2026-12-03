"""Tiered Human-in-the-Loop (HITL) enforcement and approved local execution."""

from __future__ import annotations

from typing import Any

from backend.guardrails.pii_masker import pii_vault
from backend.guardrails.policy_guardrail import evaluate_action_guardrails
from backend.memory.store import ActionStatus, MemoryStore
from backend.tools.bill_tool import (
    execute_confirm_booking,
    execute_pay_bill,
    execute_submit_form,
)
from backend.tools.calendar_tool import schedule_calendar_event
from backend.tools.inbox_tool import execute_send_email


def record_tier1_draft(
    store: MemoryStore,
    *,
    agent_name: str,
    action_type: str,
    payload: dict[str, Any],
    idempotency_key: str,
) -> dict[str, Any]:
    """Tier 1: Autonomous draft saved to action_log with status DRAFTED."""
    return store.log_action(
        agent_name=agent_name,
        action_type=action_type,
        tier="TIER_1",
        payload=payload,
        status=ActionStatus.DRAFTED,
        idempotency_key=idempotency_key,
    )


def request_tier2_approval(
    store: MemoryStore,
    *,
    agent_name: str,
    action_type: str,
    title: str,
    payload: dict[str, Any],
    idempotency_key: str,
) -> dict[str, Any]:
    """Tier 2: NEVER executes directly. Evaluates guardrails, logs PENDING_APPROVAL, returns card."""
    # Evaluate spending limits & sender/phishing anomalies BEFORE masking sender/vendor context
    guardrail_alerts = evaluate_action_guardrails(action_type, {**payload, "title": title})

    masked_payload, _ = pii_vault.mask_payload(payload)
    stored_payload = dict(masked_payload) if isinstance(masked_payload, dict) else {"data": masked_payload}
    stored_payload.setdefault("title", title)
    if guardrail_alerts:
        stored_payload["guardrail_alerts"] = guardrail_alerts

    row = store.log_action(
        agent_name=agent_name,
        action_type=action_type,
        tier="TIER_2",
        payload=stored_payload,
        status=ActionStatus.PENDING_APPROVAL,
        idempotency_key=idempotency_key,
    )

    return {
        "card_type": "approval_request",
        "action_id": row["id"],
        "idempotency_key": row["idempotency_key"],
        "agent_name": row["agent_name"],
        "action_type": row["action_type"],
        "tier": row["tier"],
        "title": title,
        "status": row["status"],
        "payload": row["payload"],
        "guardrail_alerts": guardrail_alerts,
        "created_at": row["timestamp"],
        "approve_endpoint": f"/api/actions/{row['id']}/approve",
        "reject_endpoint": f"/api/actions/{row['id']}/reject",
    }


def _dispatch_approved_execution(
    action_type: str, payload: dict[str, Any], *, session_id: str = "default"
) -> dict[str, Any]:
    """Execute a Tier 2 action locally (or via Composio in live mode) after explicit human approval."""
    if action_type in {"send_gmail_message", "send_email", "draft_email", "create_gmail_draft"}:
        from backend.tools.composio_tools import execute_composio_send_email

        return execute_composio_send_email(payload, session_id=session_id)
    if action_type == "pay_bill":
        return execute_pay_bill(payload, session_id=session_id)
    if action_type in {"submit_form", "form_draft", "refund_claim_draft"}:
        return execute_submit_form(payload, session_id=session_id)
    if action_type == "confirm_booking":
        return execute_confirm_booking(payload, session_id=session_id)
    if action_type in {"create_calendar_event", "confirm_calendar", "calendar_hold"}:
        from backend.tools.composio_tools import execute_composio_create_calendar_event

        return execute_composio_create_calendar_event(payload, session_id=session_id)
    return {
        "status": "executed",
        "action_type": action_type,
        "payload": pii_vault.unmask_local(payload, session_id=session_id, approved=True),
    }


def promote_draft_to_approval(store: MemoryStore, action_id: int) -> dict[str, Any]:
    """Promote a DRAFTED Tier 1 action into PENDING_APPROVAL for human sign-off."""
    record = store.get_action_by_id(action_id)
    if record is None:
        raise KeyError(f"Action {action_id} not found")
    if record["status"] != ActionStatus.DRAFTED.value:
        raise ValueError(f"Action {action_id} is '{record['status']}', expected DRAFTED")
    updated = store.update_action_by_id(action_id, ActionStatus.PENDING_APPROVAL)
    return {"action": updated}


def preview_action_unmasked(payload: dict[str, Any], *, session_id: str = "default") -> dict[str, Any]:
    """Generate a local-only unmasked preview for the human reviewer in the HITL UI."""
    result = pii_vault.unmask_local(payload, session_id=session_id, approved=True)
    return result if isinstance(result, dict) else {"value": result}


def approve_and_execute_action(
    store: MemoryStore, action_id: int, *, session_id: str = "default"
) -> dict[str, Any]:
    """Approve a PENDING_APPROVAL action and execute it locally with PII unmasking."""
    record = store.get_action_by_id(action_id)
    if record is None:
        raise KeyError(f"Action {action_id} not found")

    if record["status"] == ActionStatus.EXECUTED.value:
        return {"action": record, "execution_result": record["payload"].get("execution_result"), "already_executed": True}

    if record["status"] != ActionStatus.PENDING_APPROVAL.value:
        raise ValueError(f"Action {action_id} cannot be approved from status '{record['status']}'")

    store.update_action_by_id(action_id, ActionStatus.APPROVED)
    execution_result = _dispatch_approved_execution(
        record["action_type"], record["payload"], session_id=session_id
    )

    updated_payload = dict(record["payload"])
    updated_payload["execution_result"] = execution_result
    final_record = store.update_action_by_id(action_id, ActionStatus.EXECUTED, payload=updated_payload)
    return {"action": final_record, "execution_result": execution_result, "already_executed": False}


def reject_action(store: MemoryStore, action_id: int) -> dict[str, Any]:
    """Reject a DRAFTED or PENDING_APPROVAL action without executing it."""
    record = store.get_action_by_id(action_id)
    if record is None:
        raise KeyError(f"Action {action_id} not found")
    if record["status"] not in {ActionStatus.PENDING_APPROVAL.value, ActionStatus.DRAFTED.value}:
        raise ValueError(f"Action {action_id} cannot be rejected from status '{record['status']}'")
    updated = store.update_action_by_id(action_id, ActionStatus.REJECTED)
    return {"action": updated}
