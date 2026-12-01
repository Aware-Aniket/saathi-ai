"""Mock/Real Calendar tool for viewing events, checking conflicts, and scheduling."""

from __future__ import annotations

from typing import Any

from backend.guardrails.pii_masker import pii_vault

_MOCK_EVENTS = [
    {
        "id": "evt-201",
        "title": "Product Sync with Ananya",
        "start": "2026-12-02T10:00:00+05:30",
        "end": "2026-12-02T10:30:00+05:30",
        "location": "Google Meet",
    },
    {
        "id": "evt-202",
        "title": "Dentist Appointment",
        "start": "2026-12-02T17:00:00+05:30",
        "end": "2026-12-02T17:45:00+05:30",
        "location": "Indiranagar Clinic",
    },
    {
        "id": "evt-203",
        "title": "Weekly Bill & Budget Review",
        "start": "2026-12-03T19:00:00+05:30",
        "end": "2026-12-03T19:30:00+05:30",
        "location": "Home",
    },
]


def list_calendar_events(limit: int = 10) -> list[dict[str, Any]]:
    """List upcoming calendar events."""
    return _MOCK_EVENTS[:limit]


def seed_demo_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Replace mock calendar events with deterministic demo scenario events."""
    _MOCK_EVENTS.clear()
    _MOCK_EVENTS.extend(events)
    return list(_MOCK_EVENTS)


def check_calendar_conflicts(start: str, end: str) -> dict[str, Any]:
    """Check whether [start, end] overlaps any existing calendar event."""
    conflicts = [
        evt for evt in _MOCK_EVENTS if not (end <= evt["start"] or start >= evt["end"])
    ]
    return {"has_conflict": len(conflicts) > 0, "conflicts": conflicts}


def schedule_calendar_event(
    title: str, start: str, end: str, location: str = "TBD", *, session_id: str = "default"
) -> dict[str, Any]:
    """Create a new calendar event in the mock store (unmasking approved payload locally)."""
    unmasked = pii_vault.unmask_local(
        {"title": title, "start": start, "end": end, "location": location},
        session_id=session_id,
        approved=True,
    )
    event = {
        "id": f"evt-{200 + len(_MOCK_EVENTS) + 1}",
        "title": unmasked["title"],
        "start": unmasked["start"],
        "end": unmasked["end"],
        "location": unmasked["location"],
    }
    _MOCK_EVENTS.append(event)
    return event
