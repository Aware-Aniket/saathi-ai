"""Google ADK orchestrator and ephemeral sub-agents for Saathi AI."""

from __future__ import annotations

import os
from typing import Any

from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from backend.guardrails.pii_masker import mask_pii, unmask_pii
from backend.memory import (
    MemoryStore,
    create_or_update_skill,
    list_skills,
    load_frozen_user_snapshot,
)
from backend.tools.bill_tool import list_upcoming_bills, queue_bill_payment
from backend.tools.calendar_tool import list_calendar_events, schedule_calendar_event
from backend.tools.inbox_tool import list_inbox_messages, queue_email_reply
from backend.tools.olostep_tool import scrape_url, web_answer

APP_NAME = "saathi_ai"
DEFAULT_MODEL = "gemini-2.5-flash"

_session_service = InMemorySessionService()


def build_ephemeral_subagents() -> list[Agent]:
    """Create specialized ephemeral sub-agents delegated by the orchestrator."""
    research_agent = Agent(
        name="research_subagent",
        model=DEFAULT_MODEL,
        description="Researches web pages and live information using Olostep.",
        instruction=(
            "You are an ephemeral web research assistant. Use `web_answer` or `scrape_url` "
            "to gather concise, factual answers and return them to the orchestrator."
        ),
        tools=[web_answer, scrape_url],
    )

    comms_agent = Agent(
        name="comms_subagent",
        model=DEFAULT_MODEL,
        description="Handles inbox triage, email reply drafting, and calendar scheduling.",
        instruction=(
            "You manage inbox and calendar tasks. Always use `queue_email_reply` so the user "
            "can approve any outbound email before it is sent."
        ),
        tools=[list_inbox_messages, queue_email_reply, list_calendar_events, schedule_calendar_event],
    )

    finance_agent = Agent(
        name="finance_subagent",
        model=DEFAULT_MODEL,
        description="Tracks upcoming bills and queues bill payments for HITL approval.",
        instruction=(
            "You manage bills and expenses. Never auto-pay; always call `queue_bill_payment` "
            "to place payments into the Human-in-the-Loop approval queue."
        ),
        tools=[list_upcoming_bills, queue_bill_payment],
    )

    return [research_agent, comms_agent, finance_agent]


def build_orchestrator() -> Agent:
    """Build the root Saathi AI orchestrator agent with frozen USER.md snapshot and skill learning."""
    snapshot = load_frozen_user_snapshot()
    memory_store = MemoryStore()
    known_skills = [f"- {s['name']}: {s['trigger_pattern']}" for s in list_skills()]
    skills_summary = "\n".join(known_skills) if known_skills else "None yet."

    def recall_memory(query: str) -> list[dict[str, Any]]:
        """Search personal memory using SQLite FTS5."""
        return memory_store.search_memories(query=query, limit=5)

    def save_memory(content: str, category: str = "general") -> dict[str, Any]:
        """Save a new fact or preference to long-term memory."""
        return memory_store.add_memory(content=content, category=category, source="agent")

    def learn_skill(skill_name: str, trigger_pattern: str, steps_markdown: str) -> dict[str, Any]:
        """Create or update a reusable SKILL.md workflow after completing a multi-step task."""
        return create_or_update_skill(
            skill_name=skill_name,
            trigger_pattern=trigger_pattern,
            steps_markdown=steps_markdown,
        )

    return Agent(
        name="saathi_orchestrator",
        model=DEFAULT_MODEL,
        description="Saathi AI — Personal Staff Orchestrator.",
        instruction=(
            "You are Saathi AI, a proactive, trustworthy personal staff assistant.\n"
            "Delegate specialized tasks to your sub-agents (research, comms, finance) and use "
            "memory tools to recall or store user preferences.\n"
            "Whenever you complete a multi-step user workflow for the first time, call `learn_skill` "
            "to persist the reusable workflow as a SKILL.md file.\n"
            "Never perform irreversible external actions directly; route them through the HITL queue.\n\n"
            f"Frozen User Snapshot (hash={snapshot.raw_hash}, loaded_at={snapshot.loaded_at}):\n"
            f"{snapshot.summary}\n\n"
            f"Available Learned Skills:\n{skills_summary}"
        ),
        tools=[recall_memory, save_memory, learn_skill, list_skills],
        sub_agents=build_ephemeral_subagents(),
    )


async def run_chat(message: str, session_id: str = "default") -> dict[str, Any]:
    """Run a user message through the PII masker and Google ADK orchestrator."""
    masked = mask_pii(message)
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()

    if not api_key or api_key == "your_google_api_key_here":
        return {
            "reply": (
                "Saathi AI backend is running, but `GOOGLE_API_KEY` is not configured in `.env`. "
                "Add your Gemini API key to `.env` to enable live ADK agent responses.\n\n"
                f"PII-masked input preview: `{masked.masked_text}`"
            ),
            "masked_input": masked.masked_text,
            "pii_redacted_count": len(masked.replacements),
            "mode": "mock_unconfigured",
        }

    orchestrator = build_orchestrator()
    runner = Runner(agent=orchestrator, app_name=APP_NAME, session_service=_session_service)

    session = await _session_service.get_session(app_name=APP_NAME, user_id="local_user", session_id=session_id)
    if session is None:
        await _session_service.create_session(app_name=APP_NAME, user_id="local_user", session_id=session_id)

    content = types.Content(role="user", parts=[types.Part(text=masked.masked_text)])
    reply_chunks: list[str] = []

    async for event in runner.run_async(user_id="local_user", session_id=session_id, new_message=content):
        if event.is_final_response() and event.content and event.content.parts:
            for part in event.content.parts:
                if getattr(part, "text", None):
                    reply_chunks.append(part.text)

    raw_reply = "\n".join(reply_chunks).strip() or "Done."
    restored_reply = unmask_pii(raw_reply, masked.replacements)
    return {
        "reply": restored_reply,
        "masked_input": masked.masked_text,
        "pii_redacted_count": len(masked.replacements),
        "mode": "adk_live",
    }
