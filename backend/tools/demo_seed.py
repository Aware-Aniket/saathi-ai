"""Realistic Problem Statement A3 demo scenario seeder (zero personal credentials)."""

from __future__ import annotations

from typing import Any

from backend.memory.store import MemoryStore
from backend.tools.bill_tool import seed_demo_bills
from backend.tools.calendar_tool import seed_demo_events
from backend.tools.inbox_tool import seed_demo_inbox

DEMO_INBOX_MESSAGES: list[dict[str, Any]] = [
    {
        "id": "demo-msg-refund-1",
        "sender": "support@horizonair.example.com",
        "subject": "Delayed Flight / Order ORD-A3-7741 — Refund Pending (9 Days)",
        "snippet": (
            "Your cancelled flight booking ORD-A3-7741 (INR 6,450) was eligible for a full refund "
            "within 5 business days. Reply or escalate via our support portal if not received."
        ),
        "urgency": "high",
        "received_at": "2026-12-01T08:45:00+05:30",
    },
    {
        "id": "demo-msg-bill-2",
        "sender": "ebill@bescom.example.org",
        "subject": "BESCOM Utility Bill #BES-2026-12 Due Dec 5 (INR 1,850)",
        "snippet": (
            "Monthly electricity statement for Account #1049283746: INR 1,850.00 due by 2026-12-05. "
            "Pay on time to avoid late surcharge."
        ),
        "urgency": "high",
        "received_at": "2026-12-01T10:10:00+05:30",
    },
    {
        "id": "demo-msg-clinic-3",
        "sender": "appointments@indiranagarclinic.example.org",
        "subject": "Clinic Appointment Request — Follow-up Consultation Slot",
        "snippet": (
            "Dr. Rao has slots open on 2026-12-03 at 11:00 IST or 17:30 IST. "
            "Please confirm patient name, phone, and preferred slot via our intake form."
        ),
        "urgency": "normal",
        "received_at": "2026-12-01T12:20:00+05:30",
    },
    {
        "id": "demo-msg-suspicious-4",
        "sender": "accounts@urgent-vendor-billing.example.net",
        "subject": "Urgent Vendor Invoice #INV-9981 — INR 18,500 Due Immediately",
        "snippet": (
            "Urgent Vendor Invoice for Apex Supply (#INV-9981): immediate wire transfer of INR 18,500 "
            "required today to prevent account suspension."
        ),
        "urgency": "high",
        "received_at": "2026-12-03T08:15:00+05:30",
    },
]

DEMO_CALENDAR_EVENTS: list[dict[str, Any]] = [
    {
        "id": "demo-evt-1",
        "title": "Morning Standup",
        "start": "2026-12-03T10:00:00+05:30",
        "end": "2026-12-03T10:30:00+05:30",
        "location": "Google Meet",
    },
    {
        "id": "demo-evt-2",
        "title": "Design Review (Conflicts with 11:00 Clinic Slot)",
        "start": "2026-12-03T11:00:00+05:30",
        "end": "2026-12-03T11:45:00+05:30",
        "location": "Zoom",
    },
    {
        "id": "demo-evt-3",
        "title": "Weekly Bill & Refund Audit",
        "start": "2026-12-04T19:00:00+05:30",
        "end": "2026-12-04T19:30:00+05:30",
        "location": "Home",
    },
]

DEMO_BILLS: list[dict[str, Any]] = [
    {
        "id": "bill-bescom-dec",
        "vendor": "BESCOM Electricity",
        "sender": "ebill@bescom.example.org",
        "amount": 1850.0,
        "currency": "INR",
        "due_date": "2026-12-05",
        "status": "unpaid",
    },
    {
        "id": "bill-fiber-dec",
        "vendor": "ACT Fibernet Broadband",
        "sender": "billing@actcorp.example.in",
        "amount": 1099.0,
        "currency": "INR",
        "due_date": "2026-12-08",
        "status": "unpaid",
    },
    {
        "id": "bill-urgent-9981",
        "vendor": "Urgent Vendor Invoice",
        "sender": "accounts@urgent-vendor-billing.example.net",
        "amount": 18500.0,
        "currency": "INR",
        "due_date": "2026-12-03",
        "status": "unpaid",
    },
]

DEMO_MEMORIES: list[tuple[str, str]] = [
    (
        "Horizon Air flight order ORD-A3-7741 was cancelled due to a 4-hour delay; refund of INR 6,450 promised within 5 business days.",
        "refunds",
    ),
    (
        "Preferred clinic is Indiranagar Health Clinic (Dr. Rao); avoid booking during 11:00 IST meetings.",
        "health",
    ),
    (
        "BESCOM Electricity account is paid monthly after HITL approval before the 5th.",
        "bills",
    ),
]


def load_realistic_a3_demo_scenario(store: MemoryStore) -> dict[str, Any]:
    """Populate realistic A3 demo data idempotently across inbox, calendar, bills, and memory."""
    inbox = seed_demo_inbox(DEMO_INBOX_MESSAGES)
    calendar = seed_demo_events(DEMO_CALENDAR_EVENTS)
    bills = seed_demo_bills(DEMO_BILLS)

    existing_contents = {m["content"] for m in store.list_memories(limit=100)}
    memories_added = 0
    for content, category in DEMO_MEMORIES:
        if content not in existing_contents:
            store.add_memory(content=content, category=category, source="demo_seed")
            memories_added += 1

    return {
        "status": "seeded",
        "scenario": "Realistic A3 Demo Scenario",
        "inbox_count": len(inbox),
        "calendar_count": len(calendar),
        "bills_count": len(bills),
        "memories_added": memories_added,
        "inbox": inbox,
        "calendar": calendar,
        "bills": bills,
    }
