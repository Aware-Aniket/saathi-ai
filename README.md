# Saathi AI — A Personal Staff for Everyone (Problem Statement A3)

**Saathi AI** is an autonomous yet strictly guarded **Personal Chief of Staff** built with **Google ADK**, **FastAPI**, **Olostep**, **SQLite + FTS5**, and **React + Tailwind CSS**.

---

## Problem Statement A3 & How Saathi Solves It

Everyday personal operations—chasing overdue refunds, auditing utility bills, resolving calendar conflicts, and filling vendor support forms—fragment across emails, portals, and calendars. Existing assistants either require manual copy-pasting or act recklessly without safeguards.

**Saathi AI solves Problem Statement A3 with four core guarantees:**

1. **Frozen Profile + Long-Term Recall (`USER.md` + SQLite FTS5)**: Reads `USER.md` once at session start into an immutable `FrozenUserSnapshot`, while storing episodic facts in SQLite `memories` indexed by an `FTS5` virtual table.
2. **Self-Learning Workflow Memory (`SKILL.md`)**: Starts with `refund_chaser.md` and `bill_manager.md`, and automatically writes new `SKILL.md` files via `create_or_update_skill(...)` whenever a multi-step workflow is completed.
3. **Zero-Leakage PII Masking Vault**: Automatically redacts phone numbers, card/account numbers, order IDs, emails, and addresses into placeholders (`{{USER_PHONE}}`, `{{ORDER_ID}}`, `{{USER_CARD}}`, `{{USER_ADDRESS}}`) before any query leaves to external web tools or LLMs, unmasking **only locally inside approved execution tools**.
4. **Tiered Human-in-the-Loop (HITL) Gateway**:
   - **Tier 0 (Read / Research)**: Runs autonomously (inbox/calendar/bill reads, Olostep lookups).
   - **Tier 1 (Draft Email / Calendar Hold / Form Draft)**: Runs autonomously and logs `DRAFTED` in SQLite `action_log`.
   - **Tier 2 (Send Email / Pay Bill / Submit Form / Confirm Booking)**: **Never executes directly.** Logs `PENDING_APPROVAL` with a unique `idempotency_key` (preventing duplicate payments or emails) and only executes locally when explicitly approved via `POST /api/actions/{id}/approve`.

---

## System Architecture

```text
+-----------------------------------------------------------------------------------+
|                        React + Vite + Tailwind Dashboard (3-Panel UI)             |
|  [Left: Chief of Staff Chat & Quick Errands]                                      |
|  [Center: HITL Approval Queue (Masked vs Unmasked Preview, Approve / Reject)]     |
|  [Right: Brain Inspector (Frozen USER.md, Learned SKILL.md, SQLite ACTION_LOG)]   |
+-----------------------------------------+-----------------------------------------+
                                          | HTTP / JSON (/api/*)
                                          v
+-----------------------------------------------------------------------------------+
|                           FastAPI Gateway (backend/main.py)                       |
|  /api/chat  |  /api/demo/seed  |  /api/actions/{id}/approve  |  /api/memory       |
+-------------------+---------------------------------------------+-----------------+
                    |                                             |
                    v                                             v
+---------------------------------------+       +-----------------------------------+
|      PII Masking Vault (Guardrails)   |       |  Human-in-the-Loop (HITL) Gateway |
|  {{USER_PHONE}}, {{ORDER_ID}}, etc.   |       |  - Tier 0: Autonomous Read        |
|  Unmasks ONLY inside approved local   |       |  - Tier 1: DRAFTED -> action_log  |
|  execution tools                      |       |  - Tier 2: PENDING_APPROVAL ->    |
+-------------------+-------------------+       |    /api/actions/{id}/approve      |
                    |                           |  - Idempotency key deduplication  |
                    v                           +-----------------+-----------------+
+---------------------------------------------------------------+ |
|            Google ADK Brain (saathi_orchestrator)             | |
|  Loads: Frozen USER.md Snapshot + Matched SKILL.md Workflows  | |
|  Delegates via google.adk.agents.Agent & Context to:          | |
|   ├── inbox_calendar_agent  (Inbox, Conflicts, Drafts, Email) | |
|   ├── errand_finance_agent  (Bills, Refunds, Forms, Bookings) | |
|   └── web_research_agent    (Policies & Portals via Olostep)  | |
+-----------+---------------------------------------+-----------+ |
            |                                       |             |
            v                                       v             v
+-------------------------------+       +-------------------------------------------+
|   Memory & Self-Learning      |       |      Olostep SDK (olostep_tool.py)        |
|  - SQLite + FTS5 (saathi.db)  |       |  - scrape_policy_or_portal (3600s cache)  |
|  - action_log (audit trail)   |       |  - research_errand_answer (create + get)  |
|  - Frozen USER.md Snapshot    |       |  - Mandatory outbound PII masking         |
|  - Dynamic SKILL.md Writer    |       +-------------------------------------------+
+-------------------------------+
```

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
│   │   ├── store.py              # SQLite + FTS5 memories & idempotent action_log
│   │   ├── skills_manager.py     # create_or_update_skill(), list_skills()
│   │   └── skills/               # refund_chaser.md, bill_manager.md + auto-learned skills
│   ├── tools/
│   │   ├── olostep_tool.py       # Olostep scrapes & answers with 3600s cache + PII masking
│   │   ├── inbox_tool.py         # Inbox reads & approved local email execution
│   │   ├── calendar_tool.py      # Calendar reads, conflict checks & holds
│   │   ├── bill_tool.py          # Bills, form submissions, booking confirmations
│   │   └── demo_seed.py          # /api/demo/seed realistic A3 scenario
│   ├── main.py                   # FastAPI entrypoint
│   └── requirements.txt
├── frontend/                     # Vite + React + TypeScript + Tailwind CSS 3-panel UI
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
  - `GOOGLE_API_KEY` (Gemini API key for Google ADK live orchestration; if missing or invalid, `/api/chat` automatically runs the local sub-agent fallback so all workflows still work)
  - `OLOSTEP_API_KEY` (Olostep API key for live web research & scraping)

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
# Edit .env with your GOOGLE_API_KEY and OLOSTEP_API_KEY

uvicorn backend.main:app --reload --port 8000
```

### 2. Frontend Setup & Launch
```bash
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173** in your browser.

### 3. Run the 1-Click Demo Walkthrough (for Judges)
1. Click **1-Click Demo Walkthrough** in the top walkthrough bar (or click **Load Demo Data** followed by **Chase My Refund**, **Audit & Pay Bills**, or **Resolve Calendar Conflict**).
2. Inspect the **Sub-Agent** (`web_research_agent`, `errand_finance_agent`, `inbox_calendar_agent`), **Olostep**, and **PII Masked** badges in the **Chief of Staff Chat** panel.
3. In the center **HITL Approval Queue**, toggle **Show Unmasked / Show Masked** to verify sensitive fields remain masked in storage/LLM prompts and unmask only locally on execution, then click **Approve & Execute**.
4. Inspect the right-hand **Live Brain & Memory Inspector** tabs (**Frozen Snapshot**, **Learned Skills**, and **ACTION_LOG**) to view the immutable profile hash, auto-learned `SKILL.md` files, and the idempotent `EXECUTED` audit trail.

### 4. Run Tests
```bash
# From repository root with .venv activated
pytest -v
```
