"""Mock/Real Calendar tool for viewing and scheduling events."""

from __future__ import annotations

from typing import Any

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


def schedule_calendar_event(title: str, start: str, end: str, location: str = "TBD") -> dict[str, Any]:
    """Create a new calendar event in the mock store."""
    event = {
        "id": f"evt-{200 + len(_MOCK_EVENTS) + 1}",
        "title": title,
        "start": start,
        "end": end,
        "location": location,
    }
    _MOCK_EVENTS.append(event)
    return event
