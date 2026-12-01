"""Ephemeral Google ADK sub-agents with tiered HITL enforcement and Context state."""

from __future__ import annotations

from typing import Any

from google.adk.agents import Agent, Context

from backend.guardrails.hitl_executor import record_tier1_draft, request_tier2_approval
from backend.guardrails.pii_masker import pii_vault
from backend.memory.store import MemoryStore
from backend.tools.bill_tool import list_upcoming_bills
from backend.tools.calendar_tool import check_calendar_conflicts, list_calendar_events
from backend.tools.inbox_tool import list_inbox_messages
from backend.tools.olostep_tool import research_errand_answer, scrape_policy_or_portal

DEFAULT_MODEL = "gemini-2.5-flash"


def _session_id_from_ctx(tool_context: Context | None) -> str:
    if tool_context is None:
        return "default"
    return str(tool_context.state.get("session_id", "default"))


def _append_state_list(tool_context: Context | None, key: str, item: dict[str, Any]) -> None:
    if tool_context is None:
        return
    items = list(tool_context.state.get(key, []))
    items.append(item)
    tool_context.state[key] = items


def build_ephemeral_subagents(store: MemoryStore | None = None) -> list[Agent]:
    """Create the three ephemeral sub-agents: inbox_calendar, errand_finance, web_research."""
    active_store = store or MemoryStore()

    # ------------------------------------------------------------------
    # 1. inbox_calendar_agent (Tier 0 Reads + Tier 1 Drafts + Tier 2 Send)
    # ------------------------------------------------------------------
    def read_inbox(limit: int = 10, tool_context: Context | None = None) -> list[dict[str, Any]]:
        """Tier 0: Read recent inbox messages autonomously."""
        return list_inbox_messages(limit=limit)

    def read_calendar(limit: int = 10, tool_context: Context | None = None) -> list[dict[str, Any]]:
        """Tier 0: Read upcoming calendar events autonomously."""
        return list_calendar_events(limit=limit)

    def detect_calendar_conflicts(
        start: str, end: str, tool_context: Context | None = None
    ) -> dict[str, Any]:
        """Tier 0: Check for scheduling conflicts between start and end ISO timestamps."""
        return check_calendar_conflicts(start=start, end=end)

    def draft_email_reply(
        recipient: str,
        subject: str,
        body: str,
        idempotency_key: str,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 1: Draft an email reply autonomously and save to action_log as DRAFTED."""
        session_id = _session_id_from_ctx(tool_context)
        masked_payload, _ = pii_vault.mask_payload(
            {"recipient": recipient, "subject": subject, "body": body}, session_id=session_id
        )
        draft = record_tier1_draft(
            active_store,
            agent_name="inbox_calendar_agent",
            action_type="draft_email",
            payload=masked_payload,
            idempotency_key=idempotency_key,
        )
        _append_state_list(tool_context, "drafts", draft)
        return draft

    def draft_calendar_hold(
        title: str,
        start: str,
        end: str,
        location: str,
        idempotency_key: str,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 1: Create a tentative calendar hold autonomously and save as DRAFTED."""
        draft = record_tier1_draft(
            active_store,
            agent_name="inbox_calendar_agent",
            action_type="calendar_hold",
            payload={"title": title, "start": start, "end": end, "location": location},
            idempotency_key=idempotency_key,
        )
        _append_state_list(tool_context, "drafts", draft)
        return draft

    def request_send_email(
        recipient: str,
        subject: str,
        body: str,
        idempotency_key: str,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Tier 2: NEVER sends directly. Queues PENDING_APPROVAL and returns approval card."""
        session_id = _session_id_from_ctx(tool_context)
        masked_payload, _ = pii_vault.mask_payload(
            {"recipient": recipient, "subject": subject, "body": body}, session_id=session_id
        )
        card = request_tier2_approval(
            active_store,
            agent_name="inbox_calendar_agent",
            action_type="send_email",
            title=f"Send email to {masked_payload['recipient']}: {masked_payload['subject']}",
            payload=masked_payload,
            idempotency_key=idempotency_key,
        )
        _append_state_list(tool_context, "approval_cards", card)
        return card

    inbox_calendar_agent = Agent(
        name="inbox_calendar_agent",
        model=DEFAULT_MODEL,
        description="Reads emails, checks calendar conflicts, and drafts replies or calendar invites.",
        instruction=(
            "You are `inbox_calendar_agent`. Follow strict HITL tiers:\n"
            "- Tier 0 (`read_inbox`, `read_calendar`, `detect_calendar_conflicts`): run autonomously.\n"
            "- Tier 1 (`draft_email_reply`, `draft_calendar_hold`): draft autonomously (logged as DRAFTED).\n"
            "- Tier 2 (`request_send_email`): NEVER send directly; queue PENDING_APPROVAL and return the approval card."
        ),
        tools=[
            read_inbox,
            read_calendar,
            detect_calendar_conflicts,
            draft_email_reply,
            draft_calendar_hold,
            request_send_email,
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
        return research_errand_answer(task_query=question, session_id=session_id)

    def scrape_support_page(url: str, tool_context: Context | None = None) -> dict[str, Any]:
        """Tier 0: Scrape a vendor support or policy URL via Olostep (3600s cache, PII-masked)."""
        session_id = _session_id_from_ctx(tool_context)
        return scrape_policy_or_portal(url=url, session_id=session_id)

    web_research_agent = Agent(
        name="web_research_agent",
        model=DEFAULT_MODEL,
        description="Handles external policy lookups, vendor support pages, and live web checks.",
        instruction=(
            "You are `web_research_agent` (Tier 0). Use `research_web_policy` (`research_errand_answer`) "
            "and `scrape_support_page` (`scrape_policy_or_portal`) to look up vendor policies, refund steps, "
            "and appointment rules. All outbound queries are automatically PII-masked."
        ),
        tools=[research_web_policy, scrape_support_page],
    )

    return [inbox_calendar_agent, errand_finance_agent, web_research_agent]
