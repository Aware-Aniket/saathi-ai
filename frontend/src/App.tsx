import { useEffect, useState } from 'react'
import {
  Bot,
  Calendar,
  CheckCircle2,
  CreditCard,
  Inbox,
  Send,
  ShieldAlert,
  Sparkles,
  XCircle,
  Database,
} from 'lucide-react'

interface ChatMessage {
  role: 'user' | 'assistant'
  text: string
  meta?: string
}

interface ApprovalItem {
  id: number
  agent_name: string
  action_type: string
  tier: string
  status: string
  timestamp: string
  payload: {
    title?: string
    [key: string]: unknown
  }
}

interface WorkspaceData {
  inbox: Array<{ id: string; sender: string; subject: string; urgency: string }>
  calendar: Array<{ id: string; title: string; start: string; location: string }>
  bills: Array<{ id: string; vendor: string; amount: number; currency: string; due_date: string }>
  pending_approvals: number
}

interface HealthStatus {
  status: string
  google_adk_configured: boolean
  olostep_configured: boolean
}

export default function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [workspace, setWorkspace] = useState<WorkspaceData | null>(null)
  const [approvals, setApprovals] = useState<ApprovalItem[]>([])
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: 'assistant',
      text: 'Namaste! I am Saathi AI, your personal staff. Ask me to triage your inbox, check upcoming bills, schedule your calendar, or research the web.',
    },
  ])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [seeding, setSeeding] = useState(false)

  const refreshDashboard = async () => {
    try {
      const [hRes, wRes, aRes] = await Promise.all([
        fetch('/api/health'),
        fetch('/api/workspace'),
        fetch('/api/actions?status=PENDING_APPROVAL'),
      ])
      if (hRes.ok) setHealth(await hRes.json())
      if (wRes.ok) setWorkspace(await wRes.json())
      if (aRes.ok) {
        const data = await aRes.json()
        setApprovals(data.items || [])
      }
    } catch {
      setHealth(null)
    }
  }

  useEffect(() => {
    refreshDashboard()
  }, [])

  const sendMessage = async (e: React.FormEvent) => {
    e.preventDefault()
    const trimmed = input.trim()
    if (!trimmed || sending) return

    setMessages((prev) => [...prev, { role: 'user', text: trimmed }])
    setInput('')
    setSending(true)

    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: trimmed, session_id: 'dashboard' }),
      })
      const data = await res.json()
      const meta =
        data.pii_redacted_count > 0
          ? `PII masked: ${data.pii_redacted_count} • Mode: ${data.mode}`
          : `Mode: ${data.mode}`
      setMessages((prev) => [...prev, { role: 'assistant', text: data.reply, meta }])
      await refreshDashboard()
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: 'Could not reach FastAPI backend at /api/chat. Is uvicorn running?' },
      ])
    } finally {
      setSending(false)
    }
  }

  const handleResolve = async (id: number, approve: boolean) => {
    const endpoint = approve ? `/api/actions/${id}/approve` : `/api/actions/${id}/reject`
    await fetch(endpoint, { method: 'POST' })
    await refreshDashboard()
  }

  const handleLoadDemoScenario = async () => {
    if (seeding) return
    setSeeding(true)
    try {
      const res = await fetch('/api/demo/seed', { method: 'POST' })
      if (res.ok) {
        const data = await res.json()
        setMessages((prev) => [
          ...prev,
          {
            role: 'assistant',
            text: `Loaded "${data.scenario}": ${data.inbox_count} inbox emails (delayed refund, BESCOM utility bill, clinic appointment request), ${data.calendar_count} calendar events, and ${data.bills_count} bills.`,
          },
        ])
        await refreshDashboard()
      }
    } finally {
      setSeeding(false)
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Top Navbar */}
      <header className="border-b border-slate-800 bg-slate-900/70 backdrop-blur px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-xl bg-indigo-500/20 border border-indigo-400/30 flex items-center justify-center text-indigo-300">
            <Sparkles className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight">Saathi AI</h1>
            <p className="text-xs text-slate-400">Personal Staff for Everyone • Problem Statement A3</p>
          </div>
        </div>

        <div className="flex items-center gap-3 text-xs">
          <button
            type="button"
            onClick={handleLoadDemoScenario}
            disabled={seeding}
            className="px-3 py-1.5 rounded-full bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-medium transition"
          >
            {seeding ? 'Loading Demo...' : 'Load Realistic A3 Demo Scenario'}
          </button>
          <span
            className={`px-2.5 py-1 rounded-full border ${
              health?.status === 'ok'
                ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                : 'bg-rose-500/10 border-rose-500/30 text-rose-300'
            }`}
          >
            {health?.status === 'ok' ? 'Backend Online' : 'Backend Offline'}
          </span>
          <span className="px-2.5 py-1 rounded-full bg-slate-800 border border-slate-700 text-slate-300">
            ADK: {health?.google_adk_configured ? 'Live' : 'Mock/Key Needed'}
          </span>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Chat Orchestrator */}
        <section className="lg:col-span-7 bg-slate-900 border border-slate-800 rounded-2xl flex flex-col h-[78vh]">
          <div className="px-5 py-3.5 border-b border-slate-800 flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-medium">
              <Bot className="w-4 h-4 text-indigo-400" />
              <span>Orchestrator & Ephemeral Sub-Agents</span>
            </div>
            <span className="text-xs text-slate-400 flex items-center gap-1">
              <Database className="w-3.5 h-3.5" /> SQLite + FTS5 Memory
            </span>
          </div>

          <div className="flex-1 overflow-y-auto p-5 space-y-4">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm whitespace-pre-wrap leading-relaxed ${
                    m.role === 'user'
                      ? 'bg-indigo-600 text-white'
                      : 'bg-slate-800/90 text-slate-100 border border-slate-700/60'
                  }`}
                >
                  {m.text}
                </div>
                {m.meta && <span className="text-[11px] text-slate-500 mt-1 px-1">{m.meta}</span>}
              </div>
            ))}
          </div>

          <form onSubmit={sendMessage} className="p-4 border-t border-slate-800 flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Saathi to check bills, triage inbox, or schedule a meeting..."
              className="flex-1 bg-slate-950 border border-slate-700 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:border-indigo-500"
            />
            <button
              type="submit"
              disabled={sending}
              className="bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white px-4 py-2.5 rounded-xl text-sm font-medium flex items-center gap-2 transition"
            >
              <Send className="w-4 h-4" />
              {sending ? 'Thinking...' : 'Send'}
            </button>
          </form>
        </section>

        {/* Right: HITL Guardrails & Workspace */}
        <aside className="lg:col-span-5 space-y-5">
          {/* HITL Approval Queue */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2 font-medium text-sm">
                <ShieldAlert className="w-4 h-4 text-amber-400" />
                <span>Human-in-the-Loop Approvals</span>
              </div>
              <span className="text-xs px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-300 border border-amber-500/20">
                {approvals.length} pending
              </span>
            </div>

            {approvals.length === 0 ? (
              <p className="text-xs text-slate-400">
                No sensitive actions awaiting approval. Outbound emails and bill payments will appear here.
              </p>
            ) : (
              <div className="space-y-2.5">
                {approvals.map((item) => (
                  <div
                    key={item.id}
                    className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex items-center justify-between gap-3"
                  >
                    <div>
                      <p className="text-xs font-medium text-slate-200">
                        {item.payload?.title || `${item.action_type} (#${item.id})`}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {item.tier} • {item.agent_name}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        onClick={() => handleResolve(item.id, true)}
                        className="p-1.5 rounded-lg bg-emerald-500/15 text-emerald-300 hover:bg-emerald-500/25"
                        title="Approve"
                      >
                        <CheckCircle2 className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => handleResolve(item.id, false)}
                        className="p-1.5 rounded-lg bg-rose-500/15 text-rose-300 hover:bg-rose-500/25"
                        title="Reject"
                      >
                        <XCircle className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Inbox */}
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
            <div className="flex items-center gap-2 font-medium text-sm mb-3">
              <Inbox className="w-4 h-4 text-sky-400" />
              <span>Inbox Snapshot</span>
            </div>
            <div className="space-y-2">
              {workspace?.inbox.map((mail) => (
                <div key={mail.id} className="text-xs p-2.5 rounded-xl bg-slate-950 border border-slate-800/80">
                  <div className="flex justify-between">
                    <span className="font-medium text-slate-200">{mail.subject}</span>
                    <span className="text-[10px] uppercase text-sky-300">{mail.urgency}</span>
                  </div>
                  <p className="text-slate-400 mt-0.5">{mail.sender}</p>
                </div>
              ))}
            </div>
          </div>

          {/* Calendar & Bills */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
              <div className="flex items-center gap-2 font-medium text-xs mb-2.5 text-slate-200">
                <Calendar className="w-4 h-4 text-violet-400" />
                <span>Upcoming Events</span>
              </div>
              <div className="space-y-2">
                {workspace?.calendar.slice(0, 2).map((evt) => (
                  <div key={evt.id} className="text-xs text-slate-300">
                    <p className="font-medium truncate">{evt.title}</p>
                    <p className="text-[11px] text-slate-500">{evt.location}</p>
                  </div>
                ))}
              </div>
            </div>

            <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
              <div className="flex items-center gap-2 font-medium text-xs mb-2.5 text-slate-200">
                <CreditCard className="w-4 h-4 text-emerald-400" />
                <span>Upcoming Bills</span>
              </div>
              <div className="space-y-2">
                {workspace?.bills.slice(0, 2).map((bill) => (
                  <div key={bill.id} className="text-xs text-slate-300 flex justify-between">
                    <span className="truncate">{bill.vendor}</span>
                    <span className="font-medium text-emerald-300">
                      {bill.currency} {bill.amount}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </aside>
      </main>
    </div>
  )
}
