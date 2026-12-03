"""Ephemeral Google ADK sub-agents with Composio real-app tools and Tier 0/1/2 HITL."""

from __future__ import annotations

from typing import Any

from google.adk.agents import Agent, Context

from backend.guardrails.hitl_executor import record_tier1_draft, request_tier2_approval
from backend.guardrails.pii_masker import pii_vault
from backend.memory.store import MemoryStore
from backend.tools.bill_tool import list_upcoming_bills
from backend.tools.composio_tools import (
    create_calendar_event,
    create_gmail_draft,
    fetch_recent_emails,
    find_free_slots,
    list_upcoming_events,
    search_emails,
    send_gmail_message,
)
from backend.tools.olostep_tool import research_errand_answer, scrape_policy_or_portal

DEFAULT_MODEL = "gemini-2.5-flash"


def _session_id_from_ctx(tool_context: Context | None) -> str:
    if tool_context is None:
        return "default"
    return str(tool_context.state.get("session_id", "default"))


def _mode_from_ctx(tool_context: Context | None, default_mode: str) -> str:
    if tool_context is None:
        return default_mode
    return str(tool_context.state.get("app_mode", default_mode))


def _append_state_list(tool_context: Context | None, key: str, item: dict[str, Any]) -> None:
    if tool_context is None:
        return
    items = list(tool_context.state.get(key, []))
    items.append(item)
    tool_context.state[key] = items


def build_ephemeral_subagents(
    store: MemoryStore | None = None,
    mode: str = "sandbox",
) -> list[Agent]:
    """Create ephemeral sub-agents: inbox_calendar, errand_finance, web_research."""
    active_store = store or MemoryStore()

    # ------------------------------------------------------------------
    # 1. inbox_calendar_agent (Composio Gmail & Calendar + HITL Tiers)
    # ------------------------------------------------------------------
    def fetch_recent_emails_tool(
        max_results: int = 10,
        query: str = "",
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 0: Read recent emails from Gmail (Live) or Sample Sandbox."""
        return fetch_recent_emails(
            max_results=max_results,
            query=query,
            mode=_mode_from_ctx(tool_context, mode),
            session_id=_session_id_from_ctx(tool_context),
        )

    def search_emails_tool(
        query: str,
        max_results: int = 10,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 0: Search emails matching query in Gmail (Live) or Sample Sandbox."""
        return search_emails(
            query=query,
            max_results=max_results,
            mode=_mode_from_ctx(tool_context, mode),
            session_id=_session_id_from_ctx(tool_context),
        )

    def list_upcoming_events_tool(
        time_min: str = "",
        time_max: str = "",
        max_results: int = 10,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 0: List upcoming calendar events from Google Calendar (Live) or Sandbox."""
        return list_upcoming_events(
            time_min=time_min or None,
            time_max=time_max or None,
            max_results=max_results,
            mode=_mode_from_ctx(tool_context, mode),
        )

    def find_free_slots_tool(
        time_min: str,
        time_max: str,
        timezone_str: str = "Asia/Kolkata",
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 0: Check free/busy slots in Google Calendar (Live) or Sandbox."""
        return find_free_slots(
            time_min=time_min,
            time_max=time_max,
            timezone_str=timezone_str,
            mode=_mode_from_ctx(tool_context, mode),
        )

    def create_gmail_draft_tool(
        recipient_email: str,
        subject: str,
        body: str,
        idempotency_key: str,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 1: Create a real Gmail draft autonomously and log DRAFTED in SQLite action_log."""
        draft = create_gmail_draft(
            recipient_email=recipient_email,
            subject=subject,
            body=body,
            idempotency_key=idempotency_key,
            mode=_mode_from_ctx(tool_context, mode),
            session_id=_session_id_from_ctx(tool_context),
            store=active_store,
        )
        _append_state_list(tool_context, "drafts", draft)
        return draft

    def send_gmail_message_tool(
        recipient_email: str,
        subject: str,
        body: str,
        idempotency_key: str,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 2: NEVER sends directly. Queues PENDING_APPROVAL and returns approval card."""
        card = send_gmail_message(
            recipient_email=recipient_email,
            subject=subject,
            body=body,
            idempotency_key=idempotency_key,
            mode=_mode_from_ctx(tool_context, mode),
            session_id=_session_id_from_ctx(tool_context),
            store=active_store,
        )
        _append_state_list(tool_context, "approval_cards", card)
        return card

    def create_calendar_event_tool(
        summary: str,
        start_datetime: str,
        end_datetime: str,
        location: str = "",
        description: str = "",
        idempotency_key: str = "",
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 2: NEVER creates event directly. Queues PENDING_APPROVAL and returns card."""
        card = create_calendar_event(
            summary=summary,
            start_datetime=start_datetime,
            end_datetime=end_datetime,
            location=location,
            description=description,
            idempotency_key=idempotency_key or None,
            mode=_mode_from_ctx(tool_context, mode),
            session_id=_session_id_from_ctx(tool_context),
            store=active_store,
        )
        _append_state_list(tool_context, "approval_cards", card)
        return card

    inbox_calendar_agent = Agent(
        name="inbox_calendar_agent",
        model=DEFAULT_MODEL,
        description="Reads Gmail/Calendar, checks free slots, creates Gmail drafts, and queues sends/events.",
        instruction=(
            "You are `inbox_calendar_agent`. Follow strict HITL tiers:\n"
            "- Tier 0 (`fetch_recent_emails_tool`, `search_emails_tool`, `list_upcoming_events_tool`, "
            "`find_free_slots_tool`): run autonomously.\n"
            "- Tier 1 (`create_gmail_draft_tool`): create draft autonomously (logged as DRAFTED).\n"
            "- Tier 2 (`send_gmail_message_tool`, `create_calendar_event_tool`): NEVER execute directly; "
            "queue PENDING_APPROVAL and return the approval card."
        ),
        tools=[
            fetch_recent_emails_tool,
            search_emails_tool,
            list_upcoming_events_tool,
            find_free_slots_tool,
            create_gmail_draft_tool,
            send_gmail_message_tool,
            create_calendar_event_tool,
        ],
    )

    # ------------------------------------------------------------------
    # 2. errand_finance_agent (Bills, Refunds, Bookings, Form Payloads)
    # ------------------------------------------------------------------
    def check_upcoming_bills(tool_context: Context | None = None) -> list[dict[str, Any]]:
        """Tier 0: List upcoming bills autonomously."""
        return list_upcoming_bills()

    def draft_refund_claim(
        vendor: str,
        order_id: str,
        amount: float,
        reason: str,
        idempotency_key: str,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 1: Prepare a refund claim payload autonomously and save as DRAFTED."""
        session_id = _session_id_from_ctx(tool_context)
        masked_payload, _ = pii_vault.mask_payload(
            {"vendor": vendor, "order_id": order_id, "amount": amount, "reason": reason},
            session_id=session_id,
        )
        draft = record_tier1_draft(
            active_store,
            agent_name="errand_finance_agent",
            action_type="refund_claim_draft",
            payload=masked_payload,
            idempotency_key=idempotency_key,
        )
        _append_state_list(tool_context, "drafts", draft)
        return draft

    def draft_form_payload(
        form_name: str,
        fields: dict[str, Any],
        idempotency_key: str,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 1: Prepare a form-filling or appointment booking payload and save as DRAFTED."""
        session_id = _session_id_from_ctx(tool_context)
        masked_fields, _ = pii_vault.mask_payload(fields, session_id=session_id)
        draft = record_tier1_draft(
            active_store,
            agent_name="errand_finance_agent",
            action_type="form_draft",
            payload={"form_name": form_name, "fields": masked_fields},
            idempotency_key=idempotency_key,
        )
        _append_state_list(tool_context, "drafts", draft)
        return draft

    def request_bill_payment(
        bill_id: str,
        vendor: str,
        amount: float,
        currency: str,
        idempotency_key: str,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 2: NEVER pays directly. Writes PENDING_APPROVAL and returns approval card."""
        card = request_tier2_approval(
            active_store,
            agent_name="errand_finance_agent",
            action_type="pay_bill",
            title=f"Pay {vendor} ({currency} {amount:.2f})",
            payload={"bill_id": bill_id, "vendor": vendor, "amount": amount, "currency": currency},
            idempotency_key=idempotency_key,
        )
        _append_state_list(tool_context, "approval_cards", card)
        return card

    def request_form_submission(
        form_name: str,
        fields: dict[str, Any],
        idempotency_key: str,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 2: NEVER submits directly. Writes PENDING_APPROVAL and returns approval card."""
        session_id = _session_id_from_ctx(tool_context)
        masked_fields, _ = pii_vault.mask_payload(fields, session_id=session_id)
        card = request_tier2_approval(
            active_store,
            agent_name="errand_finance_agent",
            action_type="submit_form",
            title=f"Submit form: {form_name}",
            payload={"form_name": form_name, "fields": masked_fields},
            idempotency_key=idempotency_key,
        )
        _append_state_list(tool_context, "approval_cards", card)
        return card

    def request_booking_confirmation(
        provider: str,
        slot: str,
        booking_ref: str,
        idempotency_key: str,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 2: NEVER confirms booking directly. Writes PENDING_APPROVAL and returns approval card."""
        session_id = _session_id_from_ctx(tool_context)
        masked_payload, _ = pii_vault.mask_payload(
            {"provider": provider, "slot": slot, "booking_ref": booking_ref},
            session_id=session_id,
        )
        card = request_tier2_approval(
            active_store,
            agent_name="errand_finance_agent",
            action_type="confirm_booking",
            title=f"Confirm booking with {provider} at {slot}",
            payload=masked_payload,
            idempotency_key=idempotency_key,
        )
        _append_state_list(tool_context, "approval_cards", card)
        return card

    errand_finance_agent = Agent(
        name="errand_finance_agent",
        model=DEFAULT_MODEL,
        description="Handles bill checks, refund claims, appointment booking preparation, and form-filling payloads.",
        instruction=(
            "You are `errand_finance_agent`. Follow strict HITL tiers:\n"
            "- Tier 0 (`check_upcoming_bills`): run autonomously.\n"
            "- Tier 1 (`draft_refund_claim`, `draft_form_payload`): draft autonomously (logged as DRAFTED).\n"
            "- Tier 2 (`request_bill_payment`, `request_form_submission`, `request_booking_confirmation`): "
            "NEVER execute directly; write PENDING_APPROVAL and return the approval request card."
        ),
        tools=[
            check_upcoming_bills,
            draft_refund_claim,
            draft_form_payload,
            request_bill_payment,
            request_form_submission,
            request_booking_confirmation,
        ],
    )

    # ------------------------------------------------------------------
    # 3. web_research_agent (Tier 0 External Research with PII Masking)
    # ------------------------------------------------------------------
    def research_web_policy(question: str, tool_context: Context | None = None) -> dict[str, Any]:
        """Tier 0: Answer external policy/refund/appointment questions via Olostep with PII masking."""
        session_id = _session_id_from_ctx(tool_context)
        return research_errand_answer(
            task_query=question, session_id=session_id, store=active_store
        )

    def scrape_support_page(url: str, tool_context: Context | None = None) -> dict[str, Any]:
        """Tier 0: Scrape a vendor support or policy URL via Olostep (SQLite web_cache, PII-masked)."""
        session_id = _session_id_from_ctx(tool_context)
        return scrape_policy_or_portal(url=url, session_id=session_id, store=active_store)

    web_research_agent = Agent(
        name="web_research_agent",
        model=DEFAULT_MODEL,
        description="Handles external policy lookups, vendor support pages, and live web checks.",
        instruction=(
            "You are `web_research_agent` (Tier 0). Use `research_web_policy` (`research_errand_answer`) "
            "and `scrape_support_page` (`scrape_policy_or_portal`) to look up vendor policies, refund steps, "
            "and appointment rules. All outbound queries are automatically PII-masked and cached in SQLite."
        ),
        tools=[research_web_policy, scrape_support_page],
    )

    return [inbox_calendar_agent, errand_finance_agent, web_research_agent]
