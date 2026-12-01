"""Mock/Real Inbox tool with HITL approval for sending replies."""

from __future__ import annotations

from typing import Any

from backend.guardrails.approval_queue import ApprovalQueue

_MOCK_INBOX = [
    {
        "id": "msg-101",
        "sender": "ananya.sharma@example.com",
        "subject": "Quarterly Review Deck — Feedback Needed",
        "snippet": "Hi! Could you review slides 4–8 before tomorrow's 10 AM sync?",
        "urgency": "high",
        "received_at": "2026-12-01T09:15:00+05:30",
    },
    {
        "id": "msg-102",
        "sender": "billing@cloudhost.example.com",
        "subject": "Invoice #4821 due in 3 days",
        "snippet": "Your monthly compute invoice of $24.00 is due on Dec 4.",
        "urgency": "normal",
        "received_at": "2026-12-01T11:30:00+05:30",
    },
    {
        "id": "msg-103",
        "sender": "newsletter@devweekly.example.com",
        "subject": "DevWeekly #412: ADK Agents & SQLite FTS5",
        "snippet": "Top reads this week on personal AI staff architectures.",
        "urgency": "low",
        "received_at": "2026-12-01T14:05:00+05:30",
    },
]


def list_inbox_messages(limit: int = 10) -> list[dict[str, Any]]:
    """Return recent inbox messages."""
    return _MOCK_INBOX[:limit]


def queue_email_reply(recipient: str, subject: str, body: str) -> dict[str, Any]:
    """Queue an email reply in the HITL approval queue instead of sending immediately."""
    queue = ApprovalQueue()
    return queue.enqueue(
        action_type="send_email",
        title=f"Send email to {recipient}: {subject}",
        payload={"recipient": recipient, "subject": subject, "body": body},
    )
