"""Mock/Real Inbox tool with HITL approval and approved local execution."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.guardrails.approval_queue import ApprovalQueue
from backend.guardrails.pii_masker import pii_vault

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

_SENT_EMAILS: list[dict[str, Any]] = []


def list_inbox_messages(limit: int = 10) -> list[dict[str, Any]]:
    """Return recent inbox messages."""
    return _MOCK_INBOX[:limit]


def seed_demo_inbox(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Replace mock inbox messages with deterministic demo scenario messages."""
    _MOCK_INBOX.clear()
    _MOCK_INBOX.extend(messages)
    return list(_MOCK_INBOX)


def queue_email_reply(recipient: str, subject: str, body: str) -> dict[str, Any]:
    """Queue an email reply in the HITL approval queue instead of sending immediately."""
    queue = ApprovalQueue()
    return queue.enqueue(
        action_type="send_email",
        title=f"Send email to {recipient}: {subject}",
        payload={"recipient": recipient, "subject": subject, "body": body},
    )


def execute_send_email(payload: dict[str, Any], *, session_id: str = "default") -> dict[str, Any]:
    """Approved-only local execution tool: unmasks PII tokens and sends the email."""
    unmasked = pii_vault.unmask_local(payload, session_id=session_id, approved=True)
    record = {
        "status": "sent",
        "recipient": unmasked.get("recipient", ""),
        "subject": unmasked.get("subject", ""),
        "body": unmasked.get("body", ""),
        "sent_at": datetime.now(timezone.utc).isoformat(),
    }
    _SENT_EMAILS.append(record)
    return record


def list_sent_emails() -> list[dict[str, Any]]:
    """Return emails sent via approved local execution."""
    return list(_SENT_EMAILS)
