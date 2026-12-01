"""Mock/Real Bill tracking tool with HITL approval and approved local payment execution."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.guardrails.approval_queue import ApprovalQueue
from backend.guardrails.pii_masker import pii_vault

_MOCK_BILLS = [
    {
        "id": "bill-301",
        "vendor": "BESCOM Electricity",
        "amount": 1850.0,
        "currency": "INR",
        "due_date": "2026-12-05",
        "status": "unpaid",
    },
    {
        "id": "bill-302",
        "vendor": "CloudHost Compute",
        "amount": 24.0,
        "currency": "USD",
        "due_date": "2026-12-04",
        "status": "unpaid",
    },
    {
        "id": "bill-303",
        "vendor": "Fiber Broadband",
        "amount": 999.0,
        "currency": "INR",
        "due_date": "2026-12-12",
        "status": "autopay_off",
    },
]

_SUBMITTED_FORMS: list[dict[str, Any]] = []
_CONFIRMED_BOOKINGS: list[dict[str, Any]] = []


def list_upcoming_bills() -> list[dict[str, Any]]:
    """Return upcoming bills."""
    return _MOCK_BILLS


def seed_demo_bills(bills: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Replace mock bills with deterministic demo scenario bills."""
    _MOCK_BILLS.clear()
    _MOCK_BILLS.extend(bills)
    return list(_MOCK_BILLS)


def queue_bill_payment(bill_id: str, vendor: str, amount: float, currency: str = "INR") -> dict[str, Any]:
    """Queue a bill payment in the HITL approval queue."""
    queue = ApprovalQueue()
    return queue.enqueue(
        action_type="pay_bill",
        title=f"Pay {vendor} ({currency} {amount:.2f})",
        payload={"bill_id": bill_id, "vendor": vendor, "amount": amount, "currency": currency},
    )


def execute_pay_bill(payload: dict[str, Any], *, session_id: str = "default") -> dict[str, Any]:
    """Approved-only local execution tool: unmasks PII locally and marks the bill paid."""
    unmasked = pii_vault.unmask_local(payload, session_id=session_id, approved=True)
    bill_id = unmasked.get("bill_id")
    for bill in _MOCK_BILLS:
        if bill["id"] == bill_id:
            bill["status"] = "paid"
            break
    return {
        "status": "paid",
        "bill_id": bill_id,
        "vendor": unmasked.get("vendor", ""),
        "amount": unmasked.get("amount", 0.0),
        "currency": unmasked.get("currency", "INR"),
        "paid_at": datetime.now(timezone.utc).isoformat(),
    }


def execute_submit_form(payload: dict[str, Any], *, session_id: str = "default") -> dict[str, Any]:
    """Approved-only local execution tool: unmasks PII locally and submits a form payload."""
    unmasked = pii_vault.unmask_local(payload, session_id=session_id, approved=True)
    receipt = {
        "status": "submitted",
        "form_name": unmasked.get("form_name", "form"),
        "fields": unmasked.get("fields", unmasked),
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }
    _SUBMITTED_FORMS.append(receipt)
    return receipt


def execute_confirm_booking(payload: dict[str, Any], *, session_id: str = "default") -> dict[str, Any]:
    """Approved-only local execution tool: unmasks PII locally and confirms a booking."""
    unmasked = pii_vault.unmask_local(payload, session_id=session_id, approved=True)
    confirmation = {
        "status": "confirmed",
        "booking_ref": unmasked.get("booking_ref", "BOOK-CONFIRMED"),
        "details": unmasked,
        "confirmed_at": datetime.now(timezone.utc).isoformat(),
    }
    _CONFIRMED_BOOKINGS.append(confirmation)
    return confirmation
