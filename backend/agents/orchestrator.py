"""Main Google ADK orchestrator (`saathi_orchestrator`) with Frozen Snapshot, SKILL.md matching, and HITL."""

from __future__ import annotations

import os
import re
from typing import Any

from google.adk.agents import Agent, Context
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from backend.agents.sub_agents import DEFAULT_MODEL, build_ephemeral_subagents
from backend.guardrails.pii_masker import pii_vault
from backend.memory import (
    MemoryStore,
    create_or_update_skill,
    list_skills,
    load_frozen_user_snapshot,
)

APP_NAME = "saathi_ai"
_session_service = InMemorySessionService()


def select_matching_skills(query: str, max_skills: int = 3) -> list[dict[str, str]]:
    """Match SKILL.md files whose name or trigger_pattern overlaps with the user query."""
    skills = list_skills()
    if not query.strip():
        return skills[:max_skills]

    query_tokens = {tok for tok in re.findall(r"[a-z0-9]+", query.lower()) if len(tok) > 2}
    scored: list[tuple[int, dict[str, str]]] = []
    for skill in skills:
        haystack = f"{skill['name']} {skill.get('trigger_pattern', '')} {skill.get('content', '')}".lower()
        haystack_tokens = set(re.findall(r"[a-z0-9]+", haystack))
        overlap = len(query_tokens & haystack_tokens)
        if overlap > 0:
            scored.append((overlap, skill))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [pair[1] for pair in scored[:max_skills]]


def build_orchestrator(
    user_query: str = "",
    store: MemoryStore | None = None,
) -> Agent:
    """Build `saathi_orchestrator` with Frozen USER.md Snapshot, matching SKILL.md files, and sub-agents."""
    snapshot = load_frozen_user_snapshot()
    memory_store = store or MemoryStore()

    all_skills = list_skills()
    matched_skills = select_matching_skills(user_query) if user_query else all_skills
    skills_catalog = "\n".join(
        f"- {s['name']}: {s.get('trigger_pattern', '')}" for s in all_skills
    ) or "None yet."
    matched_blocks = "\n\n".join(s["content"] for s in matched_skills) or "No specific skill matched."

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

    return Agent(
        name="saathi_orchestrator",
        model=DEFAULT_MODEL,
        description="Saathi AI — Personal Staff Orchestrator.",
        instruction=(
            "You are Saathi AI, a proactive, trustworthy personal staff assistant.\n"
            "Delegate tasks to your ephemeral sub-agents:\n"
            "- `inbox_calendar_agent` for emails, calendar conflicts, and scheduling drafts\n"
            "- `errand_finance_agent` for bills, refund claims, bookings, and form payloads\n"
            "- `web_research_agent` for external policy lookups and vendor support pages\n\n"
            "Enforce Human-in-the-Loop (HITL) Rules strictly:\n"
            "- Tier 0 (Read/Research): Run autonomously.\n"
            "- Tier 1 (Draft Email / Calendar Hold / Form Draft): Run autonomously; save to action_log as DRAFTED.\n"
            "- Tier 2 (Send Email / Pay Bill / Submit Form / Confirm Booking): NEVER execute directly. "
            "Write to action_log as PENDING_APPROVAL and return the approval request card. Execution happens "
            "only when `/api/actions/{id}/approve` is called.\n\n"
            "Whenever you complete a multi-step user workflow for the first time, call `learn_skill` "
            "to persist it as a SKILL.md file.\n\n"
            f"Frozen User Snapshot (hash={snapshot.raw_hash}, loaded_at={snapshot.loaded_at}):\n"
            f"{snapshot.summary}\n\n"
            f"Skill Catalog:\n{skills_catalog}\n\n"
            f"Matched SKILL.md Instructions:\n{matched_blocks}"
        ),
        tools=[recall_memory, save_memory, learn_skill, list_skills],
        sub_agents=build_ephemeral_subagents(store=memory_store),
    )


async def run_chat(message: str, session_id: str = "default") -> dict[str, Any]:
    """Mask PII, run `saathi_orchestrator`, and return reply + any HITL approval cards."""
    masked = pii_vault.mask_text(message, session_id=session_id)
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
            "approval_cards": [],
            "drafts": [],
            "mode": "mock_unconfigured",
        }

    orchestrator = build_orchestrator(user_query=masked.masked_text)
    runner = Runner(agent=orchestrator, app_name=APP_NAME, session_service=_session_service)

    session = await _session_service.get_session(
        app_name=APP_NAME, user_id="local_user", session_id=session_id
    )
    if session is None:
        session = await _session_service.create_session(
            app_name=APP_NAME,
            user_id="local_user",
            session_id=session_id,
            state={"session_id": session_id, "approval_cards": [], "drafts": []},
        )

    content = types.Content(role="user", parts=[types.Part(text=masked.masked_text)])
    reply_chunks: list[str] = []

    async for event in runner.run_async(
        user_id="local_user", session_id=session_id, new_message=content
    ):
        if event.is_final_response() and event.content and event.content.parts:
            for part in event.content.parts:
                if getattr(part, "text", None):
                    reply_chunks.append(part.text)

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
        "mode": "adk_live",
    }
