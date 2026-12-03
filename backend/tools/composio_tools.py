"""Composio real-app integration for Gmail and Google Calendar with Tier 0/1/2 HITL guardrails."""

from __future__ import annotations

import hashlib
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any

from composio import Composio
from composio_google_adk import GoogleAdkProvider

from backend.guardrails.pii_masker import pii_vault
from backend.memory.store import ActionStatus, MemoryStore
from backend.tools.calendar_tool import (
    check_calendar_conflicts,
    list_calendar_events,
    schedule_calendar_event,
)
from backend.tools.inbox_tool import execute_send_email, list_inbox_messages

SUPPORTED_TOOLKITS = ("gmail", "googlecalendar")
_STATUS_CACHE_TTL = 30.0
_STATUS_CACHE_LOCK = threading.Lock()
_STATUS_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def clear_integrations_status_cache() -> None:
    """Clear the cached Composio integration status (primarily for tests)."""
    with _STATUS_CACHE_LOCK:
        _STATUS_CACHE.clear()


def _get_composio_api_key() -> str:
    key = os.getenv("COMPOSIO_API_KEY", "").strip()
    if not key or key == "your_composio_api_key_here":
        return ""
    return key


def _get_composio_user_id(user_id: str | None = None) -> str:
    return (user_id or os.getenv("COMPOSIO_USER_ID", "") or "local_user").strip()


def normalize_app_name(app_name: str) -> str:
    """Normalize friendly app names (gmail, calendar) into Composio toolkit slugs."""
    slug = app_name.strip().lower().replace("-", "").replace("_", "")
    if slug in {"gmail", "googlemail", "mail"}:
        return "gmail"
    if slug in {"calendar", "googlecalendar", "gcal"}:
        return "googlecalendar"
    raise ValueError(f"Unsupported integration app '{app_name}'. Supported: gmail, googlecalendar")


def _get_composio_client(*, with_adk_provider: bool = False) -> Composio:
    api_key = _get_composio_api_key()
    if not api_key:
        raise RuntimeError("COMPOSIO_API_KEY is not configured in .env")
    if with_adk_provider:
        return Composio(api_key=api_key, provider=GoogleAdkProvider())
    return Composio(api_key=api_key)


def get_composio_adk_tools(
    toolkits: list[str] | None = None,
    user_id: str | None = None,
) -> list[Any]:
    """Wrap raw Composio tools via GoogleAdkProvider when Composio is configured."""
    if not _get_composio_api_key():
        return []
    client = _get_composio_client(with_adk_provider=True)
    session = client.create(user_id=_get_composio_user_id(user_id), toolkits=toolkits or list(SUPPORTED_TOOLKITS))
    return list(session.tools())


def get_integrations_status(
    user_id: str | None = None,
    *,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Inspect whether Gmail and Google Calendar are connected in Composio."""
    uid = _get_composio_user_id(user_id)
    api_key = _get_composio_api_key()
    default_apps = {
        "gmail": {"toolkit": "gmail", "connected": False, "status": "DISCONNECTED", "account_id": None},
        "googlecalendar": {
            "toolkit": "googlecalendar",
            "connected": False,
            "status": "DISCONNECTED",
            "account_id": None,
        },
    }
    if not api_key:
        return {
            "composio_configured": False,
            "user_id": uid,
            "apps": default_apps,
            "error": "COMPOSIO_API_KEY not configured",
        }

    if not force_refresh:
        with _STATUS_CACHE_LOCK:
            cached = _STATUS_CACHE.get(uid)
            if cached and (time.monotonic() - cached[0]) < _STATUS_CACHE_TTL:
                return dict(cached[1])

    try:
        client = _get_composio_client()
        session = client.create(user_id=uid)
        toolkit_resp = session.toolkits(toolkits=list(SUPPORTED_TOOLKITS))
        accounts_resp = client.connected_accounts.list(
            user_ids=[uid],
            toolkit_slugs=list(SUPPORTED_TOOLKITS),
            statuses=["ACTIVE"],
        )

        active_account_by_toolkit: dict[str, str] = {}
        for acct in getattr(accounts_resp, "items", []) or []:
            toolkit_obj = getattr(acct, "toolkit", None)
            slug = getattr(toolkit_obj, "slug", None)
            if slug and slug not in active_account_by_toolkit:
                active_account_by_toolkit[slug] = getattr(acct, "id", None)

        apps = dict(default_apps)
        for item in getattr(toolkit_resp, "items", []) or []:
            slug = getattr(item, "slug", "")
            if slug not in apps:
                continue
            conn = getattr(item, "connection", None)
            is_active = bool(getattr(conn, "is_active", False)) or (slug in active_account_by_toolkit)
            apps[slug] = {
                "toolkit": slug,
                "connected": is_active,
                "status": "ACTIVE" if is_active else "DISCONNECTED",
                "account_id": active_account_by_toolkit.get(slug),
            }

        result = {"composio_configured": True, "user_id": uid, "apps": apps}
        with _STATUS_CACHE_LOCK:
            _STATUS_CACHE[uid] = (time.monotonic(), dict(result))
        return result
    except Exception as exc:
        return {
            "composio_configured": True,
            "user_id": uid,
            "apps": default_apps,
            "error": str(exc),
        }


def initiate_app_connection(
    app_name: str,
    *,
    user_id: str | None = None,
    callback_url: str | None = None,
) -> dict[str, Any]:
    """Generate a Composio OAuth connection URL for Gmail or Google Calendar."""
    toolkit = normalize_app_name(app_name)
    uid = _get_composio_user_id(user_id)
    with _STATUS_CACHE_LOCK:
        _STATUS_CACHE.pop(uid, None)
    client = _get_composio_client()
    session = client.create(user_id=uid)
    conn_req = session.authorize(toolkit, callback_url=callback_url)
    return {
        "app": toolkit,
        "user_id": uid,
        "connection_id": getattr(conn_req, "id", None),
        "status": getattr(conn_req, "status", "INITIATED"),
        "redirect_url": getattr(conn_req, "redirect_url", None),
    }


def _extract_execution_data(resp: Any) -> dict[str, Any]:
    if isinstance(resp, dict):
        return resp
    if hasattr(resp, "model_dump"):
        return resp.model_dump()
    if hasattr(resp, "data"):
        return {"successful": getattr(resp, "successful", True), "data": getattr(resp, "data", {}), "error": getattr(resp, "error", None)}
    return {"successful": True, "data": str(resp)}


def _normalize_gmail_messages(raw_data: Any) -> list[dict[str, Any]]:
    data = raw_data.get("data", raw_data) if isinstance(raw_data, dict) else {}
    messages = data.get("messages") or data.get("emails") or []
    if isinstance(data, list):
        messages = data

    normalized: list[dict[str, Any]] = []
    for idx, msg in enumerate(messages):
        if not isinstance(msg, dict):
            continue
        payload_headers = {}
        for h in (msg.get("payload") or {}).get("headers", []) or []:
            if isinstance(h, dict) and "name" in h:
                payload_headers[h["name"].lower()] = h.get("value", "")

        sender = msg.get("sender") or msg.get("from") or payload_headers.get("from", "unknown")
        subject = msg.get("subject") or payload_headers.get("subject", "(No Subject)")
        snippet = msg.get("snippet") or msg.get("messageText") or msg.get("preview", {}).get("body", "")
        received_at = msg.get("messageTimestamp") or payload_headers.get("date", "")
        normalized.append(
            {
                "id": msg.get("messageId") or msg.get("id") or f"gmail-{idx + 1}",
                "sender": sender,
                "subject": subject,
                "snippet": str(snippet)[:280],
                "received_at": received_at,
                "urgency": "high" if any(k in str(subject).lower() for k in ("urgent", "invoice", "refund", "due")) else "normal",
            }
        )
    return normalized


def _normalize_calendar_events(raw_data: Any) -> list[dict[str, Any]]:
    data = raw_data.get("data", raw_data) if isinstance(raw_data, dict) else {}
    items = data.get("items") or data.get("events") or []
    if isinstance(data, list):
        items = data

    normalized: list[dict[str, Any]] = []
    for idx, evt in enumerate(items):
        if not isinstance(evt, dict):
            continue
        start_obj = evt.get("start")
        end_obj = evt.get("end")
        start_str = start_obj.get("dateTime") or start_obj.get("date") if isinstance(start_obj, dict) else str(start_obj or "")
        end_str = end_obj.get("dateTime") or end_obj.get("date") if isinstance(end_obj, dict) else str(end_obj or "")
        normalized.append(
            {
                "id": evt.get("id") or f"gcal-{idx + 1}",
                "title": evt.get("summary") or evt.get("title") or "(Untitled Event)",
                "start": start_str,
                "end": end_str,
                "location": evt.get("location") or "Google Calendar",
            }
        )
    return normalized


# ======================================================================
# TIER 0: Autonomous Read Tools (Gmail & Google Calendar)
# ======================================================================


def fetch_recent_emails(
    max_results: int = 10,
    query: str = "",
    *,
    mode: str = "live",
    user_id: str | None = None,
    session_id: str = "default",
) -> dict[str, Any]:
    """Tier 0: Fetch recent emails from real Gmail (via Composio) or Sample Sandbox."""
    if mode != "live":
        return {
            "status": "ok",
            "tier": "TIER_0",
            "source": "sample_sandbox",
            "emails": list_inbox_messages(limit=max_results),
        }

    status = get_integrations_status(user_id=user_id)
    if not status["apps"]["gmail"]["connected"]:
        return {
            "status": "not_connected",
            "tier": "TIER_0",
            "source": "composio_gmail",
            "message": "Gmail is not connected yet. Click 'Connect Gmail' in the top bar.",
            "emails": [],
        }

    uid = _get_composio_user_id(user_id)
    client = _get_composio_client()
    args: dict[str, Any] = {"user_id": "me", "max_results": max_results}
    if query.strip():
        args["query"] = pii_vault.mask_text(query, session_id=session_id).masked_text

    resp = client.tools.execute(
        "GMAIL_FETCH_EMAILS",
        args,
        user_id=uid,
        dangerously_skip_version_check=True,
    )
    payload = _extract_execution_data(resp)
    emails = _normalize_gmail_messages(payload)
    masked_emails, _ = pii_vault.mask_payload(emails, session_id=session_id)
    return {
        "status": "ok",
        "tier": "TIER_0",
        "source": "composio_gmail",
        "emails": masked_emails,
    }


def search_emails(
    query: str,
    max_results: int = 10,
    *,
    mode: str = "live",
    user_id: str | None = None,
    session_id: str = "default",
) -> dict[str, Any]:
    """Tier 0: Search Gmail messages matching ``query`` via Composio or Sample Sandbox."""
    if mode != "live":
        q = query.strip().lower()
        matches = [
            m
            for m in list_inbox_messages(limit=50)
            if not q or q in f"{m['sender']} {m['subject']} {m['snippet']}".lower()
        ][:max_results]
        return {
            "status": "ok",
            "tier": "TIER_0",
            "source": "sample_sandbox",
            "query": query,
            "emails": matches,
        }

    result = fetch_recent_emails(
        max_results=max_results,
        query=query,
        mode="live",
        user_id=user_id,
        session_id=session_id,
    )
    result["query"] = query
    return result


def list_upcoming_events(
    time_min: str | None = None,
    time_max: str | None = None,
    max_results: int = 10,
    *,
    mode: str = "live",
    user_id: str | None = None,
) -> dict[str, Any]:
    """Tier 0: List upcoming Google Calendar events via Composio or Sample Sandbox."""
    if mode != "live":
        return {
            "status": "ok",
            "tier": "TIER_0",
            "source": "sample_sandbox",
            "events": list_calendar_events(limit=max_results),
        }

    status = get_integrations_status(user_id=user_id)
    if not status["apps"]["googlecalendar"]["connected"]:
        return {
            "status": "not_connected",
            "tier": "TIER_0",
            "source": "composio_googlecalendar",
            "message": "Google Calendar is not connected yet. Click 'Connect Calendar' in the top bar.",
            "events": [],
        }

    uid = _get_composio_user_id(user_id)
    client = _get_composio_client()
    args: dict[str, Any] = {
        "calendarId": "primary",
        "maxResults": max_results,
        "singleEvents": True,
        "orderBy": "startTime",
        "timeMin": time_min or datetime.now(timezone.utc).isoformat(),
    }
    if time_max:
        args["timeMax"] = time_max

    resp = client.tools.execute(
        "GOOGLECALENDAR_EVENTS_LIST",
        args,
        user_id=uid,
        dangerously_skip_version_check=True,
    )
    payload = _extract_execution_data(resp)
    return {
        "status": "ok",
        "tier": "TIER_0",
        "source": "composio_googlecalendar",
        "events": _normalize_calendar_events(payload),
    }


def find_free_slots(
    time_min: str,
    time_max: str,
    timezone_str: str = "Asia/Kolkata",
    *,
    mode: str = "live",
    user_id: str | None = None,
) -> dict[str, Any]:
    """Tier 0: Check free/busy slots in Google Calendar via Composio or Sample Sandbox."""
    if mode != "live":
        conflict_info = check_calendar_conflicts(start=time_min, end=time_max)
        return {
            "status": "ok",
            "tier": "TIER_0",
            "source": "sample_sandbox",
            "is_free": not conflict_info["has_conflict"],
            "conflicts": conflict_info["conflicts"],
        }

    status = get_integrations_status(user_id=user_id)
    if not status["apps"]["googlecalendar"]["connected"]:
        return {
            "status": "not_connected",
            "tier": "TIER_0",
            "source": "composio_googlecalendar",
            "message": "Google Calendar is not connected yet.",
            "is_free": False,
            "conflicts": [],
        }

    uid = _get_composio_user_id(user_id)
    client = _get_composio_client()
    resp = client.tools.execute(
        "GOOGLECALENDAR_FIND_FREE_SLOTS",
        {
            "time_min": time_min,
            "time_max": time_max,
            "timezone": timezone_str,
            "items": [{"id": "primary"}],
        },
        user_id=uid,
        dangerously_skip_version_check=True,
    )
    payload = _extract_execution_data(resp)
    data = payload.get("data", payload) if isinstance(payload, dict) else {}
    busy = ((data.get("calendars") or {}).get("primary") or {}).get("busy", []) if isinstance(data, dict) else []
    return {
        "status": "ok",
        "tier": "TIER_0",
        "source": "composio_googlecalendar",
        "is_free": len(busy) == 0,
        "busy_slots": busy,
        "raw": payload,
    }


# ======================================================================
# TIER 1: Autonomous Drafts (Real Gmail Draft + SQLite ACTION_LOG)
# ======================================================================


def create_gmail_draft(
    recipient_email: str,
    subject: str,
    body: str,
    *,
    idempotency_key: str | None = None,
    mode: str = "live",
    user_id: str | None = None,
    session_id: str = "default",
    store: MemoryStore | None = None,
) -> dict[str, Any]:
    """Tier 1: Create a Gmail draft autonomously and log DRAFTED in SQLite action_log."""
    active_store = store or MemoryStore()
    masked_payload, _ = pii_vault.mask_payload(
        {"recipient_email": recipient_email, "subject": subject, "body": body, "mode": mode},
        session_id=session_id,
    )
    key = idempotency_key or (
        "create_gmail_draft:"
        + hashlib.sha256(f"{recipient_email}:{subject}".encode("utf-8")).hexdigest()[:16]
    )

    draft_id: str | None = None
    source = "sample_sandbox"
    if mode == "live":
        status = get_integrations_status(user_id=user_id)
        if status["apps"]["gmail"]["connected"]:
            uid = _get_composio_user_id(user_id)
            client = _get_composio_client()
            unmasked = pii_vault.unmask_local(
                {"recipient_email": recipient_email, "subject": subject, "body": body},
                session_id=session_id,
                approved=True,
            )
            resp = client.tools.execute(
                "GMAIL_CREATE_EMAIL_DRAFT",
                {
                    "user_id": "me",
                    "recipient_email": unmasked["recipient_email"],
                    "subject": unmasked["subject"],
                    "body": unmasked["body"],
                },
                user_id=uid,
                dangerously_skip_version_check=True,
            )
            exec_data = _extract_execution_data(resp)
            inner = exec_data.get("data", {}) if isinstance(exec_data, dict) else {}
            draft_id = inner.get("id") or (inner.get("draft") or {}).get("id")
            source = "composio_gmail"

    stored_payload = dict(masked_payload)
    stored_payload["source"] = source
    if draft_id:
        stored_payload["gmail_draft_id"] = draft_id

    return active_store.log_action(
        agent_name="inbox_calendar_agent",
        action_type="create_gmail_draft",
        tier="TIER_1",
        payload=stored_payload,
        status=ActionStatus.DRAFTED,
        idempotency_key=key,
    )


# ======================================================================
# TIER 2: Queued Actions (NEVER Execute Directly; PENDING_APPROVAL Only)
# ======================================================================


def send_gmail_message(
    recipient_email: str,
    subject: str,
    body: str,
    *,
    idempotency_key: str | None = None,
    mode: str = "live",
    session_id: str = "default",
    store: MemoryStore | None = None,
) -> dict[str, Any]:
    """Tier 2: NEVER sends directly. Queues PENDING_APPROVAL in SQLite action_log."""
    from backend.guardrails.hitl_executor import request_tier2_approval

    active_store = store or MemoryStore()
    masked_payload, _ = pii_vault.mask_payload(
        {
            "recipient_email": recipient_email,
            "recipient": recipient_email,
            "subject": subject,
            "body": body,
            "mode": mode,
        },
        session_id=session_id,
    )
    key = idempotency_key or (
        "send_gmail_message:"
        + hashlib.sha256(f"{recipient_email}:{subject}:{body[:80]}".encode("utf-8")).hexdigest()[:16]
    )
    return request_tier2_approval(
        active_store,
        agent_name="inbox_calendar_agent",
        action_type="send_gmail_message",
        title=f"Send Gmail to {masked_payload['recipient_email']}: {masked_payload['subject']}",
        payload=masked_payload,
        idempotency_key=key,
    )


def create_calendar_event(
    summary: str,
    start_datetime: str,
    end_datetime: str,
    *,
    location: str = "",
    description: str = "",
    attendees: list[str] | None = None,
    timezone_str: str = "Asia/Kolkata",
    idempotency_key: str | None = None,
    mode: str = "live",
    session_id: str = "default",
    store: MemoryStore | None = None,
) -> dict[str, Any]:
    """Tier 2: NEVER creates directly. Queues PENDING_APPROVAL in SQLite action_log."""
    from backend.guardrails.hitl_executor import request_tier2_approval

    active_store = store or MemoryStore()
    masked_payload, _ = pii_vault.mask_payload(
        {
            "summary": summary,
            "title": summary,
            "start_datetime": start_datetime,
            "end_datetime": end_datetime,
            "location": location,
            "description": description,
            "attendees": attendees or [],
            "timezone": timezone_str,
            "mode": mode,
        },
        session_id=session_id,
    )
    key = idempotency_key or (
        "create_calendar_event:"
        + hashlib.sha256(f"{summary}:{start_datetime}:{end_datetime}".encode("utf-8")).hexdigest()[:16]
    )
    return request_tier2_approval(
        active_store,
        agent_name="inbox_calendar_agent",
        action_type="create_calendar_event",
        title=f"Create Calendar Event: {masked_payload['summary']} ({start_datetime})",
        payload=masked_payload,
        idempotency_key=key,
    )


# ======================================================================
# Approved-Only Composio Execution Handlers (Triggered by Approve Endpoint)
# ======================================================================


def execute_composio_send_email(
    payload: dict[str, Any],
    *,
    session_id: str = "default",
    user_id: str | None = None,
) -> dict[str, Any]:
    """Execute GMAIL_SEND_EMAIL via Composio (in live mode) or local sandbox after HITL approval."""
    unmasked = pii_vault.unmask_local(payload, session_id=session_id, approved=True)
    recipient = unmasked.get("recipient_email") or unmasked.get("recipient") or ""
    subject = unmasked.get("subject", "")
    body = unmasked.get("body", "")

    if payload.get("mode") == "live" and _get_composio_api_key():
        status = get_integrations_status(user_id=user_id)
        if status["apps"]["gmail"]["connected"]:
            uid = _get_composio_user_id(user_id)
            client = _get_composio_client()
            resp = client.tools.execute(
                "GMAIL_SEND_EMAIL",
                {
                    "user_id": "me",
                    "recipient_email": recipient,
                    "subject": subject,
                    "body": body,
                },
                user_id=uid,
                dangerously_skip_version_check=True,
            )
            exec_data = _extract_execution_data(resp)
            return {
                "status": "sent",
                "provider": "composio_gmail",
                "recipient": recipient,
                "subject": subject,
                "composio_response": exec_data,
                "sent_at": datetime.now(timezone.utc).isoformat(),
            }

    return execute_send_email(
        {"recipient": recipient, "subject": subject, "body": body},
        session_id=session_id,
    )


def execute_composio_create_calendar_event(
    payload: dict[str, Any],
    *,
    session_id: str = "default",
    user_id: str | None = None,
) -> dict[str, Any]:
    """Execute GOOGLECALENDAR_CREATE_EVENT via Composio (in live mode) or local sandbox after approval."""
    unmasked = pii_vault.unmask_local(payload, session_id=session_id, approved=True)
    summary = unmasked.get("summary") or unmasked.get("title") or "Calendar Event"
    start_dt = unmasked.get("start_datetime") or unmasked.get("start") or ""
    end_dt = unmasked.get("end_datetime") or unmasked.get("end") or ""
    location = unmasked.get("location", "")
    description = unmasked.get("description", "")
    attendees = unmasked.get("attendees") or []
    tz = unmasked.get("timezone", "Asia/Kolkata")

    if payload.get("mode") == "live" and _get_composio_api_key():
        status = get_integrations_status(user_id=user_id)
        if status["apps"]["googlecalendar"]["connected"]:
            uid = _get_composio_user_id(user_id)
            client = _get_composio_client()
            args: dict[str, Any] = {
                "calendar_id": "primary",
                "summary": summary,
                "start_datetime": start_dt,
                "end_datetime": end_dt,
                "timezone": tz,
            }
            if location:
                args["location"] = location
            if description:
                args["description"] = description
            if attendees:
                args["attendees"] = attendees

            resp = client.tools.execute(
                "GOOGLECALENDAR_CREATE_EVENT",
                args,
                user_id=uid,
                dangerously_skip_version_check=True,
            )
            exec_data = _extract_execution_data(resp)
            return {
                "status": "created",
                "provider": "composio_googlecalendar",
                "summary": summary,
                "start_datetime": start_dt,
                "end_datetime": end_dt,
                "composio_response": exec_data,
            }

    return schedule_calendar_event(
        title=summary,
        start=start_dt,
        end=end_dt,
        location=location or "TBD",
        session_id=session_id,
    )
