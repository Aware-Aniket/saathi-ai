# Saathi AI — A Personal Staff for Everyone (Problem Statement A3)

Saathi AI is a personal AI staff powered by **Google ADK**, **FastAPI**, **SQLite + FTS5** memory, **Olostep** web intelligence, and **Human-in-the-Loop (HITL)** guardrails with PII masking.

## Project Structure

```text
saathi-ai/
├── backend/
│   ├── agents/       # Orchestrator & ephemeral sub-agents (Google ADK)
│   ├── memory/       # SQLite + FTS5 database, USER.md, and skills/ (SKILL.md)
│   ├── tools/        # Olostep scraper/answer tool, Inbox, Calendar, and Bill tools
│   ├── guardrails/   # Human-in-the-Loop approval queue & PII masker
│   └── main.py       # FastAPI application entrypoint
├── frontend/         # Vite + React + Tailwind CSS dashboard UI
├── tests/
│   └── keploy/       # Keploy test recordings and mocks
├── .env.example      # Required API keys (GOOGLE_API_KEY, OLOSTEP_API_KEY)
└── .gitignore
```

## Quick Start

### 1. Backend Setup (Python 3.11+)
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
uvicorn backend.main:app --reload --port 8000
```

### 2. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
