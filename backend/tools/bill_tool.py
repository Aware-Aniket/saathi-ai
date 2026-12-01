"""Mock/Real Bill tracking tool with HITL approval for payments."""

from __future__ import annotations

from typing import Any

from backend.guardrails.approval_queue import ApprovalQueue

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


def list_upcoming_bills() -> list[dict[str, Any]]:
    """Return upcoming bills."""
    return _MOCK_BILLS


def queue_bill_payment(bill_id: str, vendor: str, amount: float, currency: str = "INR") -> dict[str, Any]:
    """Queue a bill payment in the HITL approval queue."""
    queue = ApprovalQueue()
    return queue.enqueue(
        action_type="pay_bill",
        title=f"Pay {vendor} ({currency} {amount:.2f})",
        payload={"bill_id": bill_id, "vendor": vendor, "amount": amount, "currency": currency},
    )
