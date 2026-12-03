"""FastAPI entrypoint for Saathi AI."""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.agents.orchestrator import run_chat
from backend.guardrails.approval_queue import ApprovalQueue
from backend.guardrails.hitl_executor import (
    approve_and_execute_action,
    preview_action_unmasked,
    promote_draft_to_approval,
    reject_action,
)
from backend.memory import (
    MemoryStore,
    list_skills,
    load_frozen_user_snapshot,
    load_user_profile,
    update_user_safety_limits,
)
from backend.tools.bill_tool import list_upcoming_bills
from backend.tools.calendar_tool import list_calendar_events
from backend.tools.composio_tools import (
    fetch_recent_emails,
    get_integrations_status,
    initiate_app_connection,
    list_upcoming_events,
)
from backend.tools.demo_seed import load_realistic_a3_demo_scenario
from backend.tools.inbox_tool import list_inbox_messages

load_dotenv()

app = FastAPI(
    title="Saathi AI API",
    description="Personal Staff for Everyone (Problem Statement A3)",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

memory_store = MemoryStore()
approval_queue = ApprovalQueue()


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    session_id: str = Field(default="default")
    mode: str = Field(default="sandbox")


class ConnectIntegrationRequest(BaseModel):
    callback_url: str | None = None
    user_id: str | None = None


class MemoryCreateRequest(BaseModel):
    content: str = Field(..., min_length=1)
    category: str = Field(default="general")


class ApprovalResolveRequest(BaseModel):
    approve: bool


class SafetyLimitsUpdateRequest(BaseModel):
    max_single_payment_inr: float | None = Field(default=None, gt=0)
    require_explicit_approval_for_external_emails: bool | None = None


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    google_configured = bool(os.getenv("GOOGLE_API_KEY", "").strip()) and (
        os.getenv("GOOGLE_API_KEY", "").strip() != "your_google_api_key_here"
    )
    olostep_configured = bool(os.getenv("OLOSTEP_API_KEY", "").strip()) and (
        os.getenv("OLOSTEP_API_KEY", "").strip() != "your_olostep_api_key_here"
    )
    composio_configured = bool(os.getenv("COMPOSIO_API_KEY", "").strip()) and (
        os.getenv("COMPOSIO_API_KEY", "").strip() != "your_composio_api_key_here"
    )
    return {
        "status": "ok",
        "service": "saathi-ai",
        "google_adk_configured": google_configured,
        "olostep_configured": olostep_configured,
        "composio_configured": composio_configured,
    }


@app.post("/api/chat")
async def chat_endpoint(req: ChatRequest) -> dict[str, Any]:
    return await run_chat(
        message=req.message,
        session_id=req.session_id,
        store=memory_store,
        mode=req.mode,
    )


@app.get("/api/memory")
def get_memories(q: str = "", limit: int = 20) -> dict[str, Any]:
    items = memory_store.search_memories(q, limit=limit) if q else memory_store.list_memories(limit=limit)
    snapshot = load_frozen_user_snapshot()
    return {
        "items": items,
        "user_profile": load_user_profile(),
        "frozen_snapshot": {
            "summary": snapshot.summary,
            "raw_hash": snapshot.raw_hash,
            "loaded_at": snapshot.loaded_at,
            "safety_limits": snapshot.safety_limits.to_dict(),
        },
    }


@app.get("/api/guardrails/limits")
def get_guardrail_limits() -> dict[str, Any]:
    snapshot = load_frozen_user_snapshot()
    return {
        "safety_limits": snapshot.safety_limits.to_dict(),
        "raw_hash": snapshot.raw_hash,
    }


@app.put("/api/guardrails/limits")
def update_guardrail_limits(req: SafetyLimitsUpdateRequest) -> dict[str, Any]:
    snapshot = update_user_safety_limits(
        max_single_payment_inr=req.max_single_payment_inr,
        require_explicit_approval_for_external_emails=req.require_explicit_approval_for_external_emails,
    )
    return {
        "safety_limits": snapshot.safety_limits.to_dict(),
        "raw_hash": snapshot.raw_hash,
        "loaded_at": snapshot.loaded_at,
    }


@app.post("/api/memory")
def create_memory(req: MemoryCreateRequest) -> dict[str, Any]:
    return memory_store.add_memory(content=req.content, category=req.category, source="user")


@app.get("/api/actions")
def get_action_log(
    status: str | None = None,
    limit: int = 50,
    include_preview: bool = True,
    session_id: str = "default",
) -> dict[str, Any]:
    try:
        items = memory_store.list_action_log(status=status, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if include_preview:
        for item in items:
            item["unmasked_preview"] = preview_action_unmasked(item["payload"], session_id=session_id)
    return {"items": items}


@app.post("/api/actions/{action_id}/submit")
def submit_draft_endpoint(action_id: int) -> dict[str, Any]:
    try:
        return promote_draft_to_approval(memory_store, action_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/actions/{action_id}/approve")
def approve_action_endpoint(action_id: int, session_id: str = "default") -> dict[str, Any]:
    try:
        return approve_and_execute_action(memory_store, action_id, session_id=session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/actions/{action_id}/reject")
def reject_action_endpoint(action_id: int) -> dict[str, Any]:
    try:
        return reject_action(memory_store, action_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/api/skills")
def get_skills() -> dict[str, Any]:
    return {"skills": list_skills()}


@app.get("/api/approvals")
def get_approvals(status: str | None = None) -> dict[str, Any]:
    return {"items": approval_queue.list_items(status=status)}


@app.post("/api/approvals/{item_id}/resolve")
def resolve_approval(item_id: str, req: ApprovalResolveRequest) -> dict[str, Any]:
    item = approval_queue.resolve(item_id=item_id, approve=req.approve)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Approval item '{item_id}' not found")
    return item


@app.get("/api/integrations/status")
def integrations_status(user_id: str | None = None) -> dict[str, Any]:
    """Return live Composio connection status for Gmail and Google Calendar."""
    return get_integrations_status(user_id=user_id)


@app.post("/api/integrations/connect/{app_name}")
def integrations_connect(
    app_name: str,
    req: ConnectIntegrationRequest | None = None,
) -> dict[str, Any]:
    """Generate a Composio OAuth URL for connecting Gmail or Google Calendar."""
    try:
        return initiate_app_connection(
            app_name=app_name,
            user_id=req.user_id if req else None,
            callback_url=req.callback_url if req else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/workspace")
def get_workspace_overview(mode: str = "sandbox", user_id: str | None = None) -> dict[str, Any]:
    if mode == "live":
        gmail_res = fetch_recent_emails(max_results=10, mode="live", user_id=user_id)
        cal_res = list_upcoming_events(max_results=10, mode="live", user_id=user_id)
        inbox = gmail_res.get("emails", [])
        calendar = cal_res.get("events", [])
    else:
        inbox = list_inbox_messages()
        calendar = list_calendar_events()

    return {
        "mode": mode,
        "inbox": inbox,
        "calendar": calendar,
        "bills": list_upcoming_bills(),
        "pending_approvals": len(memory_store.list_action_log(status="PENDING_APPROVAL")),
    }


@app.post("/api/demo/seed")
def seed_demo_scenario() -> dict[str, Any]:
    """1-click seed for the Realistic A3 Demo Scenario (refund, utility bill, clinic appointment)."""
    return load_realistic_a3_demo_scenario(memory_store)
