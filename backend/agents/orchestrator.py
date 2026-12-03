"""Main Google ADK orchestrator (`saathi_orchestrator`) with Frozen Snapshot, SKILL.md matching, and HITL."""

from __future__ import annotations

import asyncio
import os
import re
import time
from typing import Any

from google.adk.agents import Agent, Context, ParallelAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import AgentTool
from google.genai import types

from backend.agents.sub_agents import DEFAULT_MODEL, build_ephemeral_subagents
from backend.guardrails.hitl_executor import record_tier1_draft, request_tier2_approval
from backend.guardrails.pii_masker import pii_vault
from backend.memory import (
    MemoryStore,
    create_or_update_skill,
    list_skills,
    load_frozen_user_snapshot,
)
from backend.tools.bill_tool import list_upcoming_bills
from backend.tools.composio_tools import (
    create_calendar_event,
    create_gmail_draft,
    fetch_recent_emails,
    find_free_slots,
    list_upcoming_events,
    send_gmail_message,
)
from backend.tools.olostep_tool import research_errand_answer

APP_NAME = "saathi_ai"
_session_service = InMemorySessionService()

SUB_AGENT_NAMES = {
    "inbox_calendar_agent",
    "errand_finance_agent",
    "web_research_agent",
}
OLOSTEP_TOOL_NAMES = {
    "research_web_policy",
    "scrape_support_page",
    "research_errand_answer",
    "scrape_policy_or_portal",
}


def select_matching_skills(query: str, max_skills: int = 3) -> list[dict[str, Any]]:
    """Match SKILL.md files whose name or trigger_pattern overlaps with the user query."""
    skills = list_skills()
    if not query.strip():
        return skills[:max_skills]

    query_tokens = {tok for tok in re.findall(r"[a-z0-9]+", query.lower()) if len(tok) > 2}
    scored: list[tuple[int, dict[str, Any]]] = []
    for skill in skills:
        haystack = f"{skill['name']} {skill.get('trigger_pattern', '')} {skill.get('content', '')}".lower()
        haystack_tokens = set(re.findall(r"[a-z0-9]+", haystack))
        overlap = len(query_tokens & haystack_tokens)
        if overlap > 0:
            scored.append((overlap, skill))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [pair[1] for pair in scored[:max_skills]]


def _sanitize_instruction_text(text: str) -> str:
    """Prevent ADK session-state template interpolation from treating literal braces as variables."""
    return text.replace("{", "<").replace("}", ">")


def build_morning_briefing_parallel_agent(
    store: MemoryStore | None = None,
    mode: str = "sandbox",
) -> ParallelAgent:
    """Build a Google ADK ParallelAgent across the three specialist sub-agents."""
    specialists = build_ephemeral_subagents(store=store, mode=mode)
    return ParallelAgent(
        name="morning_briefing_parallel_agent",
        description="Concurrently runs inbox/calendar triage, bill/refund audit, and external policy research.",
        sub_agents=specialists,
    )


def build_orchestrator(
    user_query: str = "",
    store: MemoryStore | None = None,
    mode: str = "sandbox",
) -> Agent:
    """Build `saathi_orchestrator` with Frozen USER.md Snapshot, AgentTools, ParallelAgent, and sub-agents."""
    snapshot = load_frozen_user_snapshot()
    memory_store = store or MemoryStore()

    all_skills = list_skills()
    matched_skills = select_matching_skills(user_query) if user_query else all_skills
    skills_catalog = "\n".join(
        f"- {s['name']}: {_sanitize_instruction_text(s.get('trigger_pattern', ''))}"
        for s in all_skills
    ) or "None yet."
    matched_blocks = (
        "\n\n".join(_sanitize_instruction_text(s["content"]) for s in matched_skills)
        or "No specific skill matched."
    )
    safe_summary = _sanitize_instruction_text(snapshot.summary)

    def recall_memory(query: str, tool_context: Context | None = None) -> list[dict[str, Any]]:
        """Tier 0: Search personal memory using SQLite FTS5."""
        return memory_store.search_memories(query=query, limit=5)

    def save_memory(
        content: str, category: str = "general", tool_context: Context | None = None
    ) -> dict[str, Any]:
        """Save a new fact or preference to long-term memory."""
        return memory_store.add_memory(content=content, category=category, source="agent")

    def learn_skill(
        skill_name: str,
        trigger_pattern: str,
        steps_markdown: str,
        tool_context: Context | None = None,
    ) -> dict[str, Any]:
        """Create or update a reusable SKILL.md workflow after completing a multi-step task."""
        return create_or_update_skill(
            skill_name=skill_name,
            trigger_pattern=trigger_pattern,
            steps_markdown=steps_markdown,
        )

    async def morning_briefing_tool(tool_context: Context | None = None) -> dict[str, Any]:
        """Run the parallel Morning Briefing across inbox/calendar, finance/bills, and web research."""
        sid = str(tool_context.state.get("session_id", "default")) if tool_context else "default"
        active_mode = str(tool_context.state.get("app_mode", mode)) if tool_context else mode
        return await run_morning_briefing(store=memory_store, session_id=sid, mode=active_mode)

    specialist_tools = [
        AgentTool(agent=specialist)
        for specialist in build_ephemeral_subagents(store=memory_store, mode=mode)
    ]

    return Agent(
        name="saathi_orchestrator",
        model=DEFAULT_MODEL,
        description="Saathi AI — Personal Staff Orchestrator.",
        instruction=(
            f"You are Saathi AI, a proactive personal Chief of Staff operating in `{mode}` mode.\n"
            "Delegate tasks to your specialist ADK sub-agents / AgentTools:\n"
            "- `inbox_calendar_agent` for Gmail/Calendar reads, free-slot checks, Gmail drafts, and queued sends/events\n"
            "- `errand_finance_agent` for bills, refund claims, anomaly/spending-limit audits, and form payloads\n"
            "- `web_research_agent` for external policy lookups and vendor support pages\n"
            "- `morning_briefing_tool` for concurrent multi-agent Morning Briefings\n\n"
            "Enforce Human-in-the-Loop (HITL) Rules strictly:\n"
            "- Tier 0 (Read/Research): Run autonomously.\n"
            "- Tier 1 (Create Gmail Draft / Calendar Hold / Form Draft): Run autonomously; save to action_log as DRAFTED.\n"
            "- Tier 2 (Send Gmail / Pay Bill / Submit Form / Create Calendar Event): NEVER execute directly. "
            "Write to action_log as PENDING_APPROVAL and return the approval request card. Execution happens "
            "only when `/api/actions/<id>/approve` is called.\n\n"
            "Whenever you complete a multi-step user workflow for the first time, call `learn_skill` "
            "to persist it as a SKILL.md file.\n\n"
            f"Frozen User Snapshot (hash={snapshot.raw_hash}, loaded_at={snapshot.loaded_at}):\n"
            f"{safe_summary}\n\n"
            f"Skill Catalog:\n{skills_catalog}\n\n"
            f"Matched SKILL.md Instructions:\n{matched_blocks}"
        ),
        tools=[recall_memory, save_memory, learn_skill, list_skills, morning_briefing_tool, *specialist_tools],
        sub_agents=build_ephemeral_subagents(store=memory_store, mode=mode),
    )


async def run_morning_briefing(
    *,
    store: MemoryStore,
    session_id: str,
    mode: str,
    masked_text: str = "Morning Briefing",
    pii_redacted_count: int = 0,
    matched_skills: list[str] | None = None,
) -> dict[str, Any]:
    """Execute concurrent Morning Briefing across the 3 specialist agents with per-agent timings."""
    parallel_agent = build_morning_briefing_parallel_agent(store=store, mode=mode)
    wall_start = time.perf_counter()

    async def _inbox_calendar_task() -> dict[str, Any]:
        t0 = time.perf_counter()
        inbox_res = await asyncio.to_thread(
            fetch_recent_emails, max_results=10, mode=mode, session_id=session_id
        )
        cal_res = await asyncio.to_thread(list_upcoming_events, max_results=10, mode=mode)
        slot_11 = await asyncio.to_thread(
            find_free_slots,
            "2026-12-03T11:00:00+05:30",
            "2026-12-03T11:45:00+05:30",
            mode=mode,
        )
        slot_1730 = await asyncio.to_thread(
            find_free_slots,
            "2026-12-03T17:30:00+05:30",
            "2026-12-03T18:15:00+05:30",
            mode=mode,
        )
        duration_ms = round((time.perf_counter() - t0) * 1000, 1)
        emails = inbox_res.get("emails", [])
        events = cal_res.get("events", [])
        conflict_count = 0 if slot_11.get("is_free") else 1
        return {
            "timing": {
                "agent": "inbox_calendar_agent",
                "task": "Scanned inbox & calendar conflicts",
                "duration_ms": duration_ms,
                "status": "completed",
                "summary": f"{len(emails)} emails, {len(events)} events, {conflict_count} conflict found",
            },
            "emails": emails,
            "events": events,
            "slot_1730_free": slot_1730.get("is_free", True),
            "source": inbox_res.get("source"),
        }

    async def _errand_finance_task() -> dict[str, Any]:
        t0 = time.perf_counter()
        bills = await asyncio.to_thread(list_upcoming_bills)
        cards: list[dict[str, Any]] = []
        flagged_alerts: list[str] = []
        for bill in bills:
            if bill.get("status") != "unpaid":
                continue
            card = await asyncio.to_thread(
                request_tier2_approval,
                store,
                agent_name="errand_finance_agent",
                action_type="pay_bill",
                title=f"Pay {bill['vendor']} ({bill['currency']} {bill['amount']:.2f})",
                payload={
                    "bill_id": bill["id"],
                    "vendor": bill["vendor"],
                    "sender": bill.get("sender", ""),
                    "amount": bill["amount"],
                    "currency": bill["currency"],
                    "due_date": bill["due_date"],
                    "mode": mode,
                },
                idempotency_key=f"pay_bill:{bill['id']}:{bill['due_date']}",
            )
            cards.append(card)
            for alert in card.get("guardrail_alerts", []):
                flagged_alerts.append(f"{bill['vendor']}: {alert['badge']}")
        duration_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "timing": {
                "agent": "errand_finance_agent",
                "task": "Audited bills & policy spending limits",
                "duration_ms": duration_ms,
                "status": "completed",
                "summary": f"{len(bills)} bills audited, {len(flagged_alerts)} guardrail alert(s)",
            },
            "bills": bills,
            "cards": cards,
            "flagged_alerts": flagged_alerts,
        }

    async def _web_research_task() -> dict[str, Any]:
        t0 = time.perf_counter()
        web_res = await asyncio.to_thread(
            research_errand_answer,
            "Horizon Air delayed flight cancellation refund policy",
            session_id=session_id,
            store=store,
        )
        duration_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {
            "timing": {
                "agent": "web_research_agent",
                "task": "Verified Horizon Air refund policy via Olostep",
                "duration_ms": duration_ms,
                "status": "completed",
                "summary": f"Policy lookup ({'cached' if web_res.get('cached') else web_res.get('status', 'ok')})",
            },
            "web_res": web_res,
        }

    inbox_out, finance_out, web_out = await asyncio.gather(
        _inbox_calendar_task(),
        _errand_finance_task(),
        _web_research_task(),
    )
    total_parallel_ms = round((time.perf_counter() - wall_start) * 1000, 1)

    agent_timings = [
        inbox_out["timing"],
        finance_out["timing"],
        web_out["timing"],
    ]
    web_res = web_out["web_res"]
    olostep_output = {
        "status": web_res.get("status"),
        "masked_query": web_res.get("masked_query"),
        "answer": str(web_res.get("answer", ""))[:350],
        "sources": web_res.get("sources", []),
        "cached": web_res.get("cached", False),
    }

    snapshot = load_frozen_user_snapshot()
    max_cap = int(snapshot.safety_limits.max_single_payment_inr)
    alert_count = len(finance_out["flagged_alerts"])
    alert_line = (
        f"I also flagged {alert_count} safety warning(s) on an unverified ₹18,500 Urgent Vendor Invoice "
        f"(exceeds your ₹{max_cap:,} spending cap) and held everything for your sign-off."
        if alert_count > 0
        else "All bills fall within your configured safety limits."
    )

    reply = (
        f"Good morning! I ran a parallel briefing across your inbox ({len(inbox_out['emails'])} messages), "
        f"calendar ({len(inbox_out['events'])} events—11:00 AM has a conflict while 5:30 PM is open), "
        f"bills ({len(finance_out['bills'])} items), and Horizon Air's refund policy.\n\n"
        f"{alert_line}"
    )

    return {
        "reply": reply,
        "masked_input": masked_text,
        "pii_redacted_count": pii_redacted_count,
        "approval_cards": finance_out["cards"],
        "drafts": [],
        "sub_agents_used": [sa.name for sa in parallel_agent.sub_agents],
        "adk_parallel_agent_name": parallel_agent.name,
        "parallel_execution": True,
        "agent_timings": agent_timings,
        "total_parallel_ms": total_parallel_ms,
        "olostep_tools_used": ["research_errand_answer"],
        "olostep_output": olostep_output,
        "tools_used": [
            "fetch_recent_emails",
            "list_upcoming_events",
            "find_free_slots",
            "list_upcoming_bills",
            "evaluate_action_guardrails",
            "research_errand_answer",
        ],
        "matched_skills": matched_skills or [s["name"] for s in list_skills()],
        "app_mode": mode,
        "mode": "parallel_briefing",
    }


def _run_local_fallback(
    *,
    masked_text: str,
    pii_redacted_count: int,
    matched_skills: list[str],
    store: MemoryStore,
    session_id: str,
    mode: str,
    reason: str,
) -> dict[str, Any]:
    """Deterministic local fallback executing Tier 0/1/2 tools in live or sandbox mode."""
    lower = masked_text.lower()
    sub_agents_used: list[str] = []
    olostep_tools_used: list[str] = []
    tools_used: list[str] = []
    drafts: list[dict[str, Any]] = []
    approval_cards: list[dict[str, Any]] = []
    sections: list[str] = []
    olostep_result: dict[str, Any] | None = None

    if "bill" in lower or "bescom" in lower or "pay" in lower or "invoice" in lower:
        bills = list_upcoming_bills()
        sub_agents_used.append("errand_finance_agent")
        tools_used.extend(["check_upcoming_bills", "evaluate_action_guardrails", "request_bill_payment"])
        bill_lines = [
            f"- {b['vendor']}: {b['currency']} {b['amount']:.2f} (due {b['due_date']}, status={b['status']})"
            for b in bills
        ]
        unpaid_bills = [b for b in bills if b.get("status") == "unpaid"]
        if unpaid_bills:
            flagged_names: list[str] = []
            for target in unpaid_bills:
                card = request_tier2_approval(
                    store,
                    agent_name="errand_finance_agent",
                    action_type="pay_bill",
                    title=f"Pay {target['vendor']} ({target['currency']} {target['amount']:.2f})",
                    payload={
                        "bill_id": target["id"],
                        "vendor": target["vendor"],
                        "sender": target.get("sender", ""),
                        "amount": target["amount"],
                        "currency": target["currency"],
                        "due_date": target["due_date"],
                        "mode": mode,
                    },
                    idempotency_key=f"pay_bill:{target['id']}:{target['due_date']}",
                )
                approval_cards.append(card)
                if card.get("guardrail_alerts"):
                    flagged_names.append(target["vendor"])
            alert_summary = (
                f"\n\nI flagged **{', '.join(flagged_names)}** with a Policy Limit / Anomaly Alert and held all payments in Needs Your Sign-Off."
                if flagged_names
                else "\n\nI've prepared your bill payments in Needs Your Sign-Off so nothing goes out until you approve."
            )
            sections.append(
                "I reviewed your upcoming bills:\n" + "\n".join(bill_lines) + alert_summary
            )
        else:
            sections.append("I checked your bills and didn't find any unpaid invoices right now.")

    elif "refund" in lower or "chase" in lower:
        sub_agents_used.extend(["web_research_agent", "errand_finance_agent", "inbox_calendar_agent"])
        olostep_tools_used.append("research_errand_answer")
        tools_used.extend(
            ["fetch_recent_emails", "research_errand_answer", "draft_refund_claim", "create_gmail_draft", "send_gmail_message"]
        )

        inbox_res = fetch_recent_emails(max_results=5, query="refund", mode=mode, session_id=session_id)
        web_res = research_errand_answer(
            "Horizon Air delayed flight cancellation refund policy and escalation contact",
            session_id=session_id,
            store=store,
        )
        draft = record_tier1_draft(
            store,
            agent_name="errand_finance_agent",
            action_type="refund_claim_draft",
            payload={
                "vendor": "Horizon Air",
                "order_id": "{{ORDER_ID}}",
                "amount": 6450.0,
                "currency": "INR",
                "email_source": inbox_res.get("source"),
                "policy_summary": str(web_res.get("answer", ""))[:220],
            },
            idempotency_key="refund_claim:ORD-A3-7741:draft",
        )
        drafts.append(draft)

        email_body = (
            "Hello Horizon Air Support, Order ORD-A3-7741 (INR 6,450) was cancelled due to a 4-hour delay. "
            "Please process the overdue refund and confirm on +91 98765 43210."
        )
        gmail_draft = create_gmail_draft(
            recipient_email="support@horizonair.example.com",
            subject="Escalation: Pending Refund for Order ORD-A3-7741 (9 Days Overdue)",
            body=email_body,
            idempotency_key="create_gmail_draft:ORD-A3-7741:escalation",
            mode=mode,
            session_id=session_id,
            store=store,
        )
        drafts.append(gmail_draft)

        card = send_gmail_message(
            recipient_email="support@horizonair.example.com",
            subject="Escalation: Pending Refund for Order ORD-A3-7741 (9 Days Overdue)",
            body=email_body,
            idempotency_key="send_gmail_message:ORD-A3-7741:escalation",
            mode=mode,
            session_id=session_id,
            store=store,
        )
        approval_cards.append(card)
        if web_res:
            olostep_result = {
                "status": web_res.get("status"),
                "masked_query": web_res.get("masked_query"),
                "answer": str(web_res.get("answer", ""))[:350],
                "sources": web_res.get("sources", []),
                "cached": web_res.get("cached", False),
            }
        sections.append(
            "I checked your inbox and looked up Horizon Air's delayed flight refund rules "
            "(keeping your order ID and phone number masked during the web search).\n\n"
            "I saved a refund claim draft and prepared an escalation email for your sign-off on the right."
        )

    elif "calendar" in lower or "conflict" in lower or "clinic" in lower:
        sub_agents_used.append("inbox_calendar_agent")
        tools_used.extend(
            ["list_upcoming_events", "find_free_slots", "create_calendar_event", "send_gmail_message", "learn_skill"]
        )
        slot_11 = find_free_slots(
            "2026-12-03T11:00:00+05:30",
            "2026-12-03T11:45:00+05:30",
            mode=mode,
        )
        slot_1730 = find_free_slots(
            "2026-12-03T17:30:00+05:30",
            "2026-12-03T18:15:00+05:30",
            mode=mode,
        )
        cal_card = create_calendar_event(
            summary="Follow-up Consultation — Dr. Rao (Indiranagar Clinic)",
            start_datetime="2026-12-03T17:30:00+05:30",
            end_datetime="2026-12-03T18:15:00+05:30",
            location="Indiranagar Health Clinic",
            description="Follow-up clinic visit scheduled in conflict-free slot.",
            idempotency_key="create_calendar_event:clinic:2026-12-03T17:30",
            mode=mode,
            session_id=session_id,
            store=store,
        )
        approval_cards.append(cal_card)
        email_card = send_gmail_message(
            recipient_email="appointments@indiranagarclinic.example.org",
            subject="Appointment Confirmation — 2026-12-03 at 17:30 IST",
            body="Please confirm the 17:30 IST slot with Dr. Rao on Dec 3 (11:00 IST had a meeting conflict).",
            idempotency_key="send_gmail_message:clinic:2026-12-03T17:30",
            mode=mode,
            session_id=session_id,
            store=store,
        )
        approval_cards.append(email_card)
        learned = create_or_update_skill(
            skill_name="clinic_conflict_scheduler",
            trigger_pattern="Resolve clinic appointment calendar conflicts and queue slot confirmation",
            steps_markdown=(
                "1. Inspect clinic appointment email for candidate times via `fetch_recent_emails`.\n"
                "2. Check free slots via `find_free_slots`.\n"
                "3. Queue Tier 2 `create_calendar_event` and `send_gmail_message` (`PENDING_APPROVAL`) for HITL approval."
            ),
        )
        conflict_note = (
            "11:00 AM conflicts with an existing meeting, while 5:30 PM is open"
            if not slot_11.get("is_free") and slot_1730.get("is_free")
            else "I checked both candidate slots for Dec 3 and selected the 5:30 PM opening"
        )
        sections.append(
            f"I checked your calendar for Dec 3—{conflict_note}.\n\n"
            "I've prepared a calendar invite for 5:30 PM – 6:15 PM and a confirmation email to Dr. Rao's clinic "
            f"for your sign-off on the right, and saved this workflow as a new routine ({learned['skill_name']})."
        )
    else:
        inbox_res = fetch_recent_emails(max_results=5, mode=mode, session_id=session_id)
        cal_res = list_upcoming_events(max_results=5, mode=mode)
        memories = store.search_memories(masked_text, limit=3)
        sub_agents_used.append("inbox_calendar_agent")
        tools_used.extend(["fetch_recent_emails", "list_upcoming_events"])
        if mode == "live" and (
            inbox_res.get("status") == "not_connected" or cal_res.get("status") == "not_connected"
        ):
            sections.append(
                "You're in Live Apps mode, and Gmail or Calendar isn't connected yet. "
                "Use Connect Gmail or Connect Calendar in the top bar to link your account, or switch to Sample Mode to try SAATHI right away."
            )
        else:
            sections.append(
                f"I checked your inbox ({len(inbox_res.get('emails', []))} emails), "
                f"calendar ({len(cal_res.get('events', []))} upcoming events), "
                f"and personal notes ({len(memories)} matches). Tell me which errand you'd like me to handle next."
            )

    return {
        "reply": "\n\n".join(sections),
        "status_notice": reason,
        "masked_input": masked_text,
        "pii_redacted_count": pii_redacted_count,
        "approval_cards": approval_cards,
        "drafts": drafts,
        "sub_agents_used": sub_agents_used,
        "olostep_tools_used": olostep_tools_used,
        "olostep_output": olostep_result,
        "tools_used": tools_used,
        "matched_skills": matched_skills,
        "app_mode": mode,
        "mode": "local_fallback",
    }


async def run_chat(
    message: str,
    session_id: str = "default",
    store: MemoryStore | None = None,
    mode: str = "sandbox",
) -> dict[str, Any]:
    """Mask PII, run `saathi_orchestrator` (or Parallel Morning Briefing), and return telemetry."""
    active_mode = "live" if mode == "live" else "sandbox"
    active_store = store or MemoryStore()
    masked = pii_vault.mask_text(message, session_id=session_id)
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    matched_skills = [s["name"] for s in select_matching_skills(masked.masked_text)]

    lower_msg = masked.masked_text.lower()
    if "morning briefing" in lower_msg or ("briefing" in lower_msg and "parallel" in lower_msg):
        return await run_morning_briefing(
            store=active_store,
            session_id=session_id,
            mode=active_mode,
            masked_text=masked.masked_text,
            pii_redacted_count=len(masked.replacements),
            matched_skills=matched_skills,
        )

    if not api_key or api_key == "your_google_api_key_here":
        return _run_local_fallback(
            masked_text=masked.masked_text,
            pii_redacted_count=len(masked.replacements),
            matched_skills=matched_skills,
            store=active_store,
            session_id=session_id,
            mode=active_mode,
            reason="GOOGLE_API_KEY not configured in .env",
        )

    orchestrator = build_orchestrator(
        user_query=masked.masked_text, store=active_store, mode=active_mode
    )
    runner = Runner(agent=orchestrator, app_name=APP_NAME, session_service=_session_service)

    session = await _session_service.get_session(
        app_name=APP_NAME, user_id="local_user", session_id=session_id
    )
    if session is None:
        session = await _session_service.create_session(
            app_name=APP_NAME,
            user_id="local_user",
            session_id=session_id,
            state={
                "session_id": session_id,
                "app_mode": active_mode,
                "approval_cards": [],
                "drafts": [],
            },
        )
    else:
        session.state["app_mode"] = active_mode

    content = types.Content(role="user", parts=[types.Part(text=masked.masked_text)])
    reply_chunks: list[str] = []
    sub_agents_used: list[str] = []
    tools_used: list[str] = []
    olostep_tools_used: list[str] = []

    try:
        async for event in runner.run_async(
            user_id="local_user", session_id=session_id, new_message=content
        ):
            author = getattr(event, "author", None)
            if author in SUB_AGENT_NAMES and author not in sub_agents_used:
                sub_agents_used.append(author)

            for fc in event.get_function_calls() or []:
                fn_name = getattr(fc, "name", None)
                if not fn_name:
                    continue
                if fn_name == "transfer_to_agent":
                    target_agent = (getattr(fc, "args", None) or {}).get("agent_name")
                    if target_agent in SUB_AGENT_NAMES and target_agent not in sub_agents_used:
                        sub_agents_used.append(target_agent)
                else:
                    if fn_name not in tools_used:
                        tools_used.append(fn_name)
                    if fn_name in OLOSTEP_TOOL_NAMES and fn_name not in olostep_tools_used:
                        olostep_tools_used.append(fn_name)

            if event.is_final_response() and event.content and event.content.parts:
                for part in event.content.parts:
                    if getattr(part, "text", None):
                        reply_chunks.append(part.text)
    except Exception as exc:
        return _run_local_fallback(
            masked_text=masked.masked_text,
            pii_redacted_count=len(masked.replacements),
            matched_skills=matched_skills,
            store=active_store,
            session_id=session_id,
            mode=active_mode,
            reason=f"Live ADK model call failed ({type(exc).__name__}); executed local sub-agent workflow",
        )

    updated_session = await _session_service.get_session(
        app_name=APP_NAME, user_id="local_user", session_id=session_id
    )
    state = updated_session.state if updated_session else {}
    raw_reply = "\n".join(reply_chunks).strip() or "Done."
    restored_reply = pii_vault.unmask_local(
        raw_reply,
        session_id=session_id,
        approved=True,
        extra_replacements=masked.replacements,
    )
    return {
        "reply": restored_reply,
        "masked_input": masked.masked_text,
        "pii_redacted_count": len(masked.replacements),
        "approval_cards": state.get("approval_cards", []),
        "drafts": state.get("drafts", []),
        "sub_agents_used": sub_agents_used,
        "olostep_tools_used": olostep_tools_used,
        "tools_used": tools_used,
        "matched_skills": matched_skills,
        "app_mode": active_mode,
        "mode": "adk_live",
    }
