# Saathi AI — A Personal Staff for Everyone (Problem Statement A3)

**Saathi AI** is an autonomous yet strictly guarded **Personal Chief of Staff** built with **Google ADK**, **Gemini**, **Composio** (real Gmail & Google Calendar OAuth execution), **Olostep**, **SQLite + FTS5**, and **React + Tailwind CSS**.

---

## Problem Statement A3 & How Saathi Solves It

Everyday personal operations—chasing overdue refunds, auditing utility bills, resolving calendar conflicts, and scheduling clinic or vendor appointments—fragment across emails, calendars, and portals. Existing assistants either require manual copy-pasting or act recklessly without safeguards.

**Saathi AI solves Problem Statement A3 with five core guarantees:**

1. **Real-App OAuth Execution via Composio + Sample Sandbox Fallback**: Connects directly to real **Gmail** and **Google Calendar** via Composio (`composio` + `composio-google-adk`) with a clean **Live Apps | Sample Sandbox** mode switcher in the top utility bar.
2. **Frozen Profile + Long-Term Recall (`USER.md` + SQLite FTS5)**: Reads `USER.md` once at session start into an immutable `FrozenUserSnapshot`, while storing episodic facts in SQLite `memories` indexed by an `FTS5` virtual table.
3. **Self-Learning Workflow Memory (`SKILL.md`)**: Starts with `refund_chaser.md` and `bill_manager.md`, and automatically writes new `SKILL.md` files via `create_or_update_skill(...)` whenever a multi-step workflow is completed.
4. **Zero-Leakage PII Masking Vault**: Automatically redacts phone numbers, card/account numbers, order IDs, emails, and addresses into placeholders (`{{USER_PHONE}}`, `{{ORDER_ID}}`, `{{USER_CARD}}`, `{{USER_ADDRESS}}`) before any query leaves to external web tools or LLMs, unmasking **only locally inside approved execution tools**.
5. **Tiered Human-in-the-Loop (HITL) Gateway**:
   - **Tier 0 (Read / Research)**: Runs autonomously (`fetch_recent_emails`, `search_emails`, `list_upcoming_events`, `find_free_slots`, Olostep lookups).
   - **Tier 1 (Create Gmail Draft / Calendar Hold / Form Draft)**: Runs autonomously (`create_gmail_draft`, `draft_refund_claim`) and logs `DRAFTED` in SQLite `action_log`.
   - **Tier 2 (Send Gmail / Create Calendar Event / Pay Bill / Submit Form)**: **Never executes directly.** Logs `PENDING_APPROVAL` with a unique `idempotency_key` (preventing duplicate payments or emails) and only fires real Composio / local execution when explicitly approved via `POST /api/actions/{id}/approve`.

---

## System Architecture

```text
+-----------------------------------------------------------------------------------+
|          React + Vite + Tailwind Dashboard (Warm Editorial Light Mode UI)         |
|  Top Utility Bar: [Live Apps | Sample Sandbox]  [Connect Gmail] [Connect Calendar]|
|  [Left: Chief of Staff Console + Trace]  [Right: HITL Approval Queue + Brain Tabs]|
+-----------------------------------------+-----------------------------------------+
                                          | HTTP / JSON (/api/*)
                                          v
+-----------------------------------------------------------------------------------+
|                           FastAPI Gateway (backend/main.py)                       |
|  /api/chat | /api/integrations/status | /api/integrations/connect/{app}           |
|  /api/workspace?mode=live|sandbox | /api/actions/{id}/approve | /api/demo/seed    |
+-------------------+---------------------------------------------+-----------------+
                    |                                             |
                    v                                             v
+---------------------------------------+       +-----------------------------------+
|      PII Masking Vault (Guardrails)   |       |  Human-in-the-Loop (HITL) Gateway |
|  {{USER_PHONE}}, {{ORDER_ID}}, etc.   |       |  - Tier 0: Autonomous Read        |
|  Unmasks ONLY inside approved local   |       |  - Tier 1: DRAFTED -> action_log  |
|  or Composio execution tools          |       |  - Tier 2: PENDING_APPROVAL ->    |
+-------------------+-------------------+       |    /api/actions/{id}/approve      |
                    |                           |  - Idempotency key deduplication  |
                    v                           +-----------------+-----------------+
+---------------------------------------------------------------+ |
|     Google ADK + Gemini Brain (saathi_orchestrator)           | |
|  Loads: Frozen USER.md Snapshot + Matched SKILL.md Workflows  | |
|  Delegates via google.adk.agents.Agent & Context to:          | |
|   ├── inbox_calendar_agent  (Composio Gmail & Calendar Tools) | |
|   ├── errand_finance_agent  (Bills, Refunds, Forms, Bookings) | |
|   └── web_research_agent    (Policies & Portals via Olostep)  | |
+-----------+---------------------------+-----------------------+ |
            |                           |                         |
            v                           v                         v
+-------------------------+  +----------------------+  +-----------------------------+
| Memory & Web Cache      |  | Composio OAuth Tools |  | Olostep SDK (Credit-Saved)  |
| - SQLite + FTS5         |  | - GMAIL_FETCH_EMAILS |  | - SQLite web_cache (TTL)    |
| - web_cache (TTL cache) |  | - GMAIL_CREATE_DRAFT |  | - formats=['markdown'] only |
| - action_log (audit)    |  | - GMAIL_SEND_EMAIL   |  | - Memory/USER.md pre-check  |
| - Frozen USER.md        |  | - GCAL_EVENTS_LIST   |  | - Exponential backoff retry |
| - Dynamic SKILL.md      |  | - GCAL_FREE_SLOTS    |  | - Mandatory PII masking     |
+-------------------------+  | - GCAL_CREATE_EVENT  |  +-----------------------------+
                             +----------------------+
```

---

## Tech Stack & Integrations

- **Google ADK & Gemini (`google-adk`, `gemini-2.5-flash`)**: Multi-agent orchestration (`saathi_orchestrator`) and ephemeral sub-agent delegation via `google.adk.agents.Agent` and `Context`.
- **Composio (`composio`, `composio-google-adk`)**: Managed OAuth connection flow (`/api/integrations/connect/{app_name}`) and real Gmail & Google Calendar tool execution strictly gated behind Tier 0/1/2 HITL guardrails.
- **Olostep (`olostep`)**: Live web scraping (`formats=['markdown']` only) and web-grounded Answers (`answers.create` + `answers.get`) protected by outbound PII masking, `USER.md`/SQLite memory pre-checks, persistent SQLite `web_cache`, and exponential backoff on rate limits.
- **SQLite + FTS5 + FastAPI + React/Tailwind**: Zero-infra local persistence, idempotent `action_log`, and an editorial light-mode Chief of Staff UI.

---

## Project Structure

```text
saathi-ai/
├── backend/
│   ├── agents/
│   │   ├── orchestrator.py       # saathi_orchestrator + skill matching + ADK Runner
│   │   └── sub_agents.py         # inbox_calendar_agent, errand_finance_agent, web_research_agent
│   ├── guardrails/
│   │   ├── pii_masker.py         # PIIMaskingVault ({{USER_PHONE}}, {{ORDER_ID}}, etc.)
│   │   ├── hitl_executor.py      # Tier 1 DRAFTED & Tier 2 PENDING_APPROVAL -> EXECUTED
│   │   └── approval_queue.py     # Legacy queue helper
│   ├── memory/
│   │   ├── USER.md               # Personal staff context
│   │   ├── user_profile.py       # FrozenUserSnapshot startup loader
│   │   ├── store.py              # SQLite + FTS5 memories, web_cache & action_log
│   │   ├── skills_manager.py     # create_or_update_skill(), list_skills()
│   │   └── skills/               # refund_chaser.md, bill_manager.md + auto-learned skills
│   ├── tools/
│   │   ├── composio_tools.py     # Real Gmail & Google Calendar tools + OAuth helpers
│   │   ├── olostep_tool.py       # Olostep scrapes & answers with SQLite web_cache + backoff
│   │   ├── inbox_tool.py         # Sample Sandbox inbox reads & local email execution
│   │   ├── calendar_tool.py      # Sample Sandbox calendar reads & holds
│   │   ├── bill_tool.py          # Bills, form submissions, booking confirmations
│   │   └── demo_seed.py          # /api/demo/seed realistic A3 scenario
│   ├── main.py                   # FastAPI entrypoint
│   └── requirements.txt
├── frontend/                     # Vite + React + TypeScript + Tailwind CSS UI
├── tests/                        # Pytest unit & integration test suites
├── .env.example
└── .gitignore
```

---

## Run Locally (Step-by-Step)

### Prerequisites
- **Python 3.11+** (tested on Python 3.13)
- **Node.js 20+** and **npm**
- API keys in `.env` (copy from `.env.example`):
  - `GOOGLE_API_KEY` (Gemini API key for Google ADK live orchestration; falls back cleanly to local sub-agent execution if missing or unauthenticated)
  - `OLOSTEP_API_KEY` (Olostep API key for live web research & scraping)
  - `COMPOSIO_API_KEY` (Composio API key for Gmail & Google Calendar OAuth connections and live execution)
  - `COMPOSIO_USER_ID` (defaults to `local_user`)

### 1. Backend Setup & Launch
```bash
# From the repository root (saathi-ai/)
python -m venv .venv

# Windows (PowerShell):
.venv\Scripts\activate
# macOS / Linux:
# source .venv/bin/activate

pip install -r backend/requirements.txt
cp .env.example .env
# Edit .env with your GOOGLE_API_KEY, OLOSTEP_API_KEY, and COMPOSIO_API_KEY

uvicorn backend.main:app --reload --port 8000
```

### 2. Frontend Setup & Launch
```bash
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173** in your browser.

### 3. Using Live Apps (Composio) vs. Sample Sandbox
- **Live Apps Mode**:
  1. Click **Connect Gmail** and/or **Connect Calendar** in the top utility bar to authorize via Composio OAuth.
  2. Switch the top-bar toggle to **Live Apps**.
  3. SAATHI reads your real inbox/calendar (Tier 0), creates real Gmail drafts (Tier 1), and queues `send_gmail_message` / `create_calendar_event` as `PENDING_APPROVAL` (Tier 2) until you click **Approve & Execute**.
- **Sample Sandbox Mode**:
  1. Keep the top-bar toggle on **Sample Sandbox** and click **Load Sample Life** (or **1-Click Demo Walkthrough**).
  2. Trigger **Chase delayed refund**, **Audit upcoming bills**, or **Resolve clinic conflict**, inspect the PII-masked vs. execution payload diff, and approve actions in the HITL Queue.

### 4. Run Tests
```bash
# From repository root with .venv activated
pytest -v
```
