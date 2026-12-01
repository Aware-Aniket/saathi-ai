import { useEffect, useState } from 'react'
import {
  Bot,
  Calendar,
  CheckCircle2,
  Cpu,
  CreditCard,
  Database,
  Eye,
  EyeOff,
  FileText,
  Globe,
  Inbox,
  Send,
  ShieldAlert,
  Sparkles,
  Wrench,
  XCircle,
} from 'lucide-react'

const SESSION_ID = 'dashboard'

interface ChatMessage {
  role: 'user' | 'assistant'
  text: string
  subAgents?: string[]
  olostepTools?: string[]
  olostepOutput?: {
    status?: string
    masked_query?: string
    answer?: string
    sources?: string[]
  } | null
  matchedSkills?: string[]
  piiRedactedCount?: number
  mode?: string
}

interface ActionLogItem {
  id: number
  timestamp: string
  agent_name: string
  action_type: string
  tier: string
  payload_json: string
  payload: Record<string, unknown>
  unmasked_preview?: Record<string, unknown>
  status: 'DRAFTED' | 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED' | 'EXECUTED'
  idempotency_key: string
}

interface SkillItem {
  name: string
  trigger_pattern: string
  created_at?: string
  updated_at?: string
  is_starter?: boolean
  is_newly_learned?: boolean
  path: string
  content: string
}

interface MemoryResponse {
  items: Array<{ id: number; category: string; content: string; source: string; created_at: string }>
  user_profile: string
  frozen_snapshot: {
    summary: string
    raw_hash: string
    loaded_at: string
  }
}

interface WorkspaceData {
  inbox: Array<{ id: string; sender: string; subject: string; urgency: string }>
  calendar: Array<{ id: string; title: string; start: string; location: string }>
  bills: Array<{ id: string; vendor: string; amount: number; currency: string; due_date: string; status: string }>
  pending_approvals: number
}

interface HealthStatus {
  status: string
  google_adk_configured: boolean
  olostep_configured: boolean
}

type InspectorTab = 'snapshot' | 'skills' | 'audit'

export default function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [workspace, setWorkspace] = useState<WorkspaceData | null>(null)
  const [actions, setActions] = useState<ActionLogItem[]>([])
  const [skills, setSkills] = useState<SkillItem[]>([])
  const [memoryData, setMemoryData] = useState<MemoryResponse | null>(null)
  const [memorySearch, setMemorySearch] = useState('')
  const [activeTab, setActiveTab] = useState<InspectorTab>('snapshot')
  const [previewModes, setPreviewModes] = useState<Record<number, 'masked' | 'unmasked'>>({})
  const [busyActionId, setBusyActionId] = useState<number | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: 'assistant',
      text: 'Namaste! I am Saathi AI, your personal Chief of Staff. Click "Load Demo Data" or any Quick Errand below to test autonomous Tier 0/1 workflows and Tier 2 Human-in-the-Loop approvals.',
    },
  ])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [seeding, setSeeding] = useState(false)
  const [runningWalkthrough, setRunningWalkthrough] = useState(false)
  const [demoSeeded, setDemoSeeded] = useState(false)
  const [errandTriggered, setErrandTriggered] = useState(false)
  const [actionApproved, setActionApproved] = useState(false)

  const refreshAll = async (q = memorySearch) => {
    try {
      const [hRes, wRes, aRes, sRes, mRes] = await Promise.all([
        fetch('/api/health'),
        fetch('/api/workspace'),
        fetch(`/api/actions?include_preview=true&session_id=${SESSION_ID}&limit=50`),
        fetch('/api/skills'),
        fetch(`/api/memory?q=${encodeURIComponent(q)}&limit=15`),
      ])
      if (hRes.ok) setHealth(await hRes.json())
      if (wRes.ok) setWorkspace(await wRes.json())
      if (aRes.ok) {
        const data = await aRes.json()
        setActions(data.items || [])
      }
      if (sRes.ok) {
        const data = await sRes.json()
        setSkills(data.skills || [])
      }
      if (mRes.ok) {
        setMemoryData(await mRes.json())
      }
    } catch {
      setHealth(null)
    }
  }

  useEffect(() => {
    refreshAll()
  }, [])

  const submitPrompt = async (promptText: string) => {
    const trimmed = promptText.trim()
    if (!trimmed || sending) return

    setMessages((prev) => [...prev, { role: 'user', text: trimmed }])
    setInput('')
    setSending(true)

    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: trimmed, session_id: SESSION_ID }),
      })
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`)
      }
      const data = await res.json()
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: data.reply,
          subAgents: data.sub_agents_used || [],
          olostepTools: data.olostep_tools_used || [],
          olostepOutput: data.olostep_output || null,
          matchedSkills: data.matched_skills || [],
          piiRedactedCount: data.pii_redacted_count || 0,
          mode: data.mode,
        },
      ])
      if ((data.sub_agents_used || []).length > 0 || (data.approval_cards || []).length > 0) {
        setErrandTriggered(true)
      }
      await refreshAll()
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: `Failed to reach /api/chat (${err instanceof Error ? err.message : 'unknown error'}).`,
        },
      ])
    } finally {
      setSending(false)
    }
  }

  const handleFormSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    await submitPrompt(input)
  }

  const handleLoadDemo = async () => {
    if (seeding) return
    setSeeding(true)
    try {
      const res = await fetch('/api/demo/seed', { method: 'POST' })
      if (res.ok) {
        const data = await res.json()
        setDemoSeeded(true)
        setMessages((prev) => [
          ...prev,
          {
            role: 'assistant',
            text: `Loaded "${data.scenario}": ${data.inbox_count} inbox emails (Horizon Air refund ORD-A3-7741, BESCOM utility bill, Dr. Rao clinic appointment request), ${data.calendar_count} calendar events, and ${data.bills_count} upcoming bills.`,
          },
        ])
        await refreshAll()
      }
    } finally {
      setSeeding(false)
    }
  }

  const handleRunWalkthrough = async () => {
    if (runningWalkthrough || sending || seeding) return
    setRunningWalkthrough(true)
    try {
      if (!demoSeeded) {
        await handleLoadDemo()
      }
      await submitPrompt(
        'Check my inbox and memory for delayed order/flight refunds (Order ORD-A3-7741, callback +91 98765 43210), look up Horizon Air refund policy via Olostep, draft a refund claim (Tier 1), and queue an escalation email for approval (Tier 2).',
      )
      setActiveTab('audit')
    } finally {
      setRunningWalkthrough(false)
    }
  }

  const handleActionDecision = async (id: number, decision: 'approve' | 'reject' | 'submit') => {
    setBusyActionId(id)
    try {
      const url =
        decision === 'approve'
          ? `/api/actions/${id}/approve?session_id=${SESSION_ID}`
          : decision === 'reject'
            ? `/api/actions/${id}/reject`
            : `/api/actions/${id}/submit`
      const res = await fetch(url, { method: 'POST' })
      if (res.ok && decision === 'approve') {
        const result = await res.json()
        setActionApproved(true)
        setActiveTab('audit')
        setMessages((prev) => [
          ...prev,
          {
            role: 'assistant',
            text: `Approved & Executed action #${id} (${result.action?.action_type}): ${JSON.stringify(result.execution_result)}`,
          },
        ])
      }
      await refreshAll()
    } finally {
      setBusyActionId(null)
    }
  }

  const togglePreviewMode = (id: number) => {
    setPreviewModes((prev) => ({
      ...prev,
      [id]: prev[id] === 'unmasked' ? 'masked' : 'unmasked',
    }))
  }

  const queueItems = actions.filter(
    (a) => a.status === 'PENDING_APPROVAL' || a.status === 'DRAFTED',
  )
  const pendingCount = actions.filter((a) => a.status === 'PENDING_APPROVAL').length
  const draftedCount = actions.filter((a) => a.status === 'DRAFTED').length

  const statusBadgeClass = (status: ActionLogItem['status']) => {
    switch (status) {
      case 'PENDING_APPROVAL':
        return 'bg-amber-500/15 text-amber-300 border-amber-500/30'
      case 'DRAFTED':
        return 'bg-sky-500/15 text-sky-300 border-sky-500/30'
      case 'EXECUTED':
        return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
      case 'APPROVED':
        return 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30'
      case 'REJECTED':
        return 'bg-rose-500/15 text-rose-300 border-rose-500/30'
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Top Navbar */}
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-xl bg-indigo-500/20 border border-indigo-400/30 flex items-center justify-center text-indigo-300">
            <Sparkles className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-base font-semibold tracking-tight">Saathi AI — Personal Chief of Staff</h1>
            <p className="text-xs text-slate-400">
              Problem Statement A3 • Google ADK + Olostep + SQLite FTS5 + HITL Guardrails
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="px-2.5 py-1 rounded-full bg-slate-800 border border-slate-700 text-slate-300 flex items-center gap-1.5">
            <Inbox className="w-3.5 h-3.5 text-sky-400" />
            {workspace?.inbox.length ?? 0} Emails
          </span>
          <span className="px-2.5 py-1 rounded-full bg-slate-800 border border-slate-700 text-slate-300 flex items-center gap-1.5">
            <Calendar className="w-3.5 h-3.5 text-violet-400" />
            {workspace?.calendar.length ?? 0} Events
          </span>
          <span className="px-2.5 py-1 rounded-full bg-slate-800 border border-slate-700 text-slate-300 flex items-center gap-1.5">
            <CreditCard className="w-3.5 h-3.5 text-emerald-400" />
            {workspace?.bills.length ?? 0} Bills
          </span>
          <span
            className={`px-2.5 py-1 rounded-full border ${
              health?.status === 'ok'
                ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                : 'bg-rose-500/10 border-rose-500/30 text-rose-300'
            }`}
          >
            {health?.status === 'ok' ? 'API Online' : 'API Offline'}
          </span>
          <span className="px-2.5 py-1 rounded-full bg-slate-800 border border-slate-700 text-slate-300">
            ADK: {health?.google_adk_configured ? 'Live' : 'Key Needed'}
          </span>
          <span className="px-2.5 py-1 rounded-full bg-slate-800 border border-slate-700 text-slate-300">
            Olostep: {health?.olostep_configured ? 'Live' : 'Key Needed'}
          </span>
        </div>
      </header>

      {/* 1-Click Judge Demo Walkthrough Bar */}
      <div className="border-b border-slate-800/80 bg-slate-900/40 px-5 py-2.5">
        <div className="max-w-[1600px] mx-auto flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-slate-400 font-medium mr-1">Demo Walkthrough:</span>
            <span
              className={`px-2 py-0.5 rounded-full border ${
                demoSeeded
                  ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300'
                  : 'bg-slate-800 border-slate-700 text-slate-400'
              }`}
            >
              1. Load Demo Data
            </span>
            <span
              className={`px-2 py-0.5 rounded-full border ${
                errandTriggered
                  ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300'
                  : 'bg-slate-800 border-slate-700 text-slate-400'
              }`}
            >
              2. Trigger Errand &amp; Olostep
            </span>
            <span
              className={`px-2 py-0.5 rounded-full border ${
                actionApproved || actions.some((a) => a.status === 'EXECUTED')
                  ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300'
                  : 'bg-slate-800 border-slate-700 text-slate-400'
              }`}
            >
              3. Approve Tier 2 Action
            </span>
            <button
              type="button"
              onClick={() => setActiveTab('skills')}
              className="px-2 py-0.5 rounded-full bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-300"
            >
              4. View SKILL.md ({skills.length})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('audit')}
              className="px-2 py-0.5 rounded-full bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-300"
            >
              5. View ACTION_LOG ({actions.length})
            </button>
          </div>
          <button
            type="button"
            disabled={runningWalkthrough || sending}
            onClick={handleRunWalkthrough}
            className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-medium transition"
          >
            {runningWalkthrough ? 'Running Walkthrough...' : '1-Click Demo Walkthrough'}
          </button>
        </div>
      </div>

      {/* 3-Panel Main Grid */}
      <main className="flex-1 max-w-[1600px] w-full mx-auto p-4 lg:p-5 grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* LEFT PANEL: Chief of Staff Chat & Quick Errands */}
        <section className="lg:col-span-4 bg-slate-900 border border-slate-800 rounded-2xl flex flex-col h-[82vh]">
          <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <Bot className="w-4 h-4 text-indigo-400" />
              <span>Chief of Staff Chat</span>
            </div>
            <span className="text-[11px] text-slate-400">saathi_orchestrator</span>
          </div>

          {/* Quick-Action Errands */}
          <div className="p-3 border-b border-slate-800/80 bg-slate-900/50 grid grid-cols-2 gap-2">
            <button
              type="button"
              disabled={sending}
              onClick={() =>
                submitPrompt(
                  'Check my inbox and memory for delayed order/flight refunds, look up the Horizon Air refund policy via Olostep, draft a refund claim (Tier 1), and queue an escalation email for approval (Tier 2).',
                )
              }
              className="text-left text-xs px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-100 transition disabled:opacity-50"
            >
              Chase My Refund
            </button>
            <button
              type="button"
              disabled={sending}
              onClick={() =>
                submitPrompt(
                  'Audit my upcoming bills and queue a Tier 2 bill payment approval request for the BESCOM Electricity bill.',
                )
              }
              className="text-left text-xs px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-100 transition disabled:opacity-50"
            >
              Audit &amp; Pay Bills
            </button>
            <button
              type="button"
              disabled={sending}
              onClick={() =>
                submitPrompt(
                  'Check my inbox for the clinic appointment request, check calendar conflicts on 2026-12-03, draft a calendar hold (Tier 1) for the conflict-free slot, and queue a confirmation email (Tier 2).',
                )
              }
              className="text-left text-xs px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-100 transition disabled:opacity-50"
            >
              Resolve Calendar Conflict
            </button>
            <button
              type="button"
              disabled={seeding}
              onClick={handleLoadDemo}
              className="text-left text-xs px-3 py-2 rounded-xl bg-indigo-600/90 hover:bg-indigo-500 border border-indigo-400/40 text-white font-medium transition disabled:opacity-50"
            >
              {seeding ? 'Loading Demo...' : 'Load Demo Data'}
            </button>
          </div>

          {/* Chat Messages */}
          <div className="flex-1 overflow-y-auto p-4 space-y-3.5">
            {messages.map((m, idx) => (
              <div key={idx} className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
                <div
                  className={`max-w-[92%] rounded-2xl px-3.5 py-2.5 text-xs sm:text-sm whitespace-pre-wrap leading-relaxed ${
                    m.role === 'user'
                      ? 'bg-indigo-600 text-white'
                      : 'bg-slate-800/90 text-slate-100 border border-slate-700/70'
                  }`}
                >
                  {m.text}
                </div>

                {/* Sub-Agent & Olostep Execution Badges */}
                {m.role === 'assistant' &&
                  ((m.subAgents && m.subAgents.length > 0) ||
                    (m.olostepTools && m.olostepTools.length > 0) ||
                    (m.matchedSkills && m.matchedSkills.length > 0) ||
                    (m.piiRedactedCount ?? 0) > 0) && (
                    <div className="flex flex-wrap gap-1.5 mt-1.5 px-1">
                      {m.subAgents?.map((agent) => (
                        <span
                          key={agent}
                          className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-violet-500/15 text-violet-300 border border-violet-500/30"
                        >
                          <Cpu className="w-3 h-3" />
                          {agent}
                        </span>
                      ))}
                      {m.olostepTools?.map((tool) => (
                        <span
                          key={tool}
                          className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-cyan-500/15 text-cyan-300 border border-cyan-500/30"
                        >
                          <Globe className="w-3 h-3" />
                          Olostep: {tool}
                        </span>
                      ))}
                      {m.matchedSkills?.map((skill) => (
                        <span
                          key={skill}
                          className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-300 border border-emerald-500/25"
                        >
                          <Wrench className="w-3 h-3" />
                          {skill}
                        </span>
                      ))}
                      {(m.piiRedactedCount ?? 0) > 0 && (
                        <span className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
                          PII Masked: {m.piiRedactedCount}
                        </span>
                      )}
                    </div>
                  )}

                {m.role === 'assistant' && m.olostepOutput && (
                  <div className="mt-1.5 max-w-[92%] rounded-xl bg-cyan-950/30 border border-cyan-500/30 p-2.5 text-[11px] text-cyan-100 space-y-1">
                    <div className="flex items-center justify-between gap-2 text-cyan-300 font-medium">
                      <span>Olostep Web Lookup ({m.olostepOutput.status})</span>
                      {m.olostepOutput.masked_query && (
                        <span className="text-[10px] text-cyan-400 truncate max-w-[200px]">
                          Query: {m.olostepOutput.masked_query}
                        </span>
                      )}
                    </div>
                    {m.olostepOutput.answer && (
                      <p className="text-slate-300 leading-snug">{m.olostepOutput.answer}</p>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>

          <form onSubmit={handleFormSubmit} className="p-3 border-t border-slate-800 flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Saathi to handle an errand..."
              className="flex-1 bg-slate-950 border border-slate-700 rounded-xl px-3.5 py-2 text-xs sm:text-sm focus:outline-none focus:border-indigo-500"
            />
            <button
              type="submit"
              disabled={sending}
              className="bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white px-3.5 py-2 rounded-xl text-xs sm:text-sm font-medium flex items-center gap-1.5 transition"
            >
              <Send className="w-4 h-4" />
              {sending ? 'Running...' : 'Send'}
            </button>
          </form>
        </section>

        {/* CENTER PANEL: Human-in-the-Loop Approval Queue */}
        <section className="lg:col-span-4 bg-slate-900 border border-slate-800 rounded-2xl flex flex-col h-[82vh]">
          <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <ShieldAlert className="w-4 h-4 text-amber-400" />
              <span>HITL Approval Queue</span>
            </div>
            <div className="flex items-center gap-1.5 text-[11px]">
              <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
                {pendingCount} Pending
              </span>
              <span className="px-2 py-0.5 rounded-full bg-sky-500/15 text-sky-300 border border-sky-500/30">
                {draftedCount} Drafts
              </span>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            {queueItems.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-400">
                No <code className="text-slate-300">DRAFTED</code> or{' '}
                <code className="text-slate-300">PENDING_APPROVAL</code> actions yet. Run a Quick
                Errand on the left to inspect Tier 1 drafts and Tier 2 approval cards.
              </div>
            ) : (
              queueItems.map((item) => {
                const mode = previewModes[item.id] || 'masked'
                const displayedPayload =
                  mode === 'unmasked' && item.unmasked_preview
                    ? item.unmasked_preview
                    : item.payload
                const title =
                  (item.payload?.title as string | undefined) ||
                  `${item.action_type} (#${item.id})`

                return (
                  <div
                    key={item.id}
                    className="rounded-xl bg-slate-950 border border-slate-800 p-3.5 space-y-2.5"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="text-xs font-semibold text-slate-100">{title}</p>
                        <p className="text-[11px] text-slate-400 mt-0.5">
                          #{item.id} • {item.agent_name} • {item.tier}
                        </p>
                      </div>
                      <span
                        className={`text-[10px] px-2 py-0.5 rounded-full border font-medium shrink-0 ${statusBadgeClass(
                          item.status,
                        )}`}
                      >
                        {item.status}
                      </span>
                    </div>

                    {/* Masked vs Unmasked Preview Toggle */}
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="text-slate-400">
                        {mode === 'masked'
                          ? 'Masked Payload (Stored / LLM-Safe)'
                          : 'Unmasked Preview (Local Execution)'}
                      </span>
                      <button
                        type="button"
                        onClick={() => togglePreviewMode(item.id)}
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
                      >
                        {mode === 'masked' ? (
                          <>
                            <Eye className="w-3 h-3" /> Show Unmasked
                          </>
                        ) : (
                          <>
                            <EyeOff className="w-3 h-3" /> Show Masked
                          </>
                        )}
                      </button>
                    </div>

                    <pre className="text-[11px] bg-slate-900 border border-slate-800 rounded-lg p-2.5 overflow-x-auto text-slate-300">
                      {JSON.stringify(displayedPayload, null, 2)}
                    </pre>

                    <div className="flex items-center justify-between gap-2 pt-1">
                      <span className="text-[10px] text-slate-500 truncate">
                        key: {item.idempotency_key}
                      </span>
                      <div className="flex items-center gap-2 shrink-0">
                        {item.status === 'PENDING_APPROVAL' ? (
                          <>
                            <button
                              type="button"
                              disabled={busyActionId === item.id}
                              onClick={() => handleActionDecision(item.id, 'approve')}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium disabled:opacity-50"
                            >
                              <CheckCircle2 className="w-3.5 h-3.5" />
                              Approve &amp; Execute
                            </button>
                            <button
                              type="button"
                              disabled={busyActionId === item.id}
                              onClick={() => handleActionDecision(item.id, 'reject')}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 text-rose-300 border border-rose-500/30 text-xs font-medium disabled:opacity-50"
                            >
                              <XCircle className="w-3.5 h-3.5" />
                              Reject
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              type="button"
                              disabled={busyActionId === item.id}
                              onClick={() => handleActionDecision(item.id, 'submit')}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium disabled:opacity-50"
                            >
                              Queue for Approval
                            </button>
                            <button
                              type="button"
                              disabled={busyActionId === item.id}
                              onClick={() => handleActionDecision(item.id, 'reject')}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 text-rose-300 border border-rose-500/30 text-xs font-medium disabled:opacity-50"
                            >
                              Discard
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                )
              })
            )}
          </div>
        </section>

        {/* RIGHT PANEL: Live Brain & Memory Inspector */}
        <section className="lg:col-span-4 bg-slate-900 border border-slate-800 rounded-2xl flex flex-col h-[82vh]">
          <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <Database className="w-4 h-4 text-emerald-400" />
              <span>Live Brain &amp; Memory Inspector</span>
            </div>
          </div>

          {/* Inspector Tabs */}
          <div className="px-3 pt-2.5 border-b border-slate-800 flex gap-1.5 text-xs">
            <button
              type="button"
              onClick={() => setActiveTab('snapshot')}
              className={`px-3 py-2 rounded-t-lg font-medium border-b-2 transition ${
                activeTab === 'snapshot'
                  ? 'border-indigo-400 text-indigo-300 bg-slate-800/50'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              Frozen Snapshot
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('skills')}
              className={`px-3 py-2 rounded-t-lg font-medium border-b-2 transition flex items-center gap-1.5 ${
                activeTab === 'skills'
                  ? 'border-indigo-400 text-indigo-300 bg-slate-800/50'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              <span>Learned Skills</span>
              <span className="px-1.5 py-0.2 rounded-full bg-slate-800 text-[10px]">
                {skills.length}
              </span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('audit')}
              className={`px-3 py-2 rounded-t-lg font-medium border-b-2 transition flex items-center gap-1.5 ${
                activeTab === 'audit'
                  ? 'border-indigo-400 text-indigo-300 bg-slate-800/50'
                  : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              <span>ACTION_LOG</span>
              <span className="px-1.5 py-0.2 rounded-full bg-slate-800 text-[10px]">
                {actions.length}
              </span>
            </button>
          </div>

          {/* Tab Content */}
          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            {activeTab === 'snapshot' && (
              <>
                <div className="rounded-xl bg-slate-950 border border-slate-800 p-3 space-y-2">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-semibold text-indigo-300 flex items-center gap-1.5">
                      <FileText className="w-3.5 h-3.5" /> Immutable USER.md Snapshot
                    </span>
                    <span className="text-slate-500">
                      hash: {memoryData?.frozen_snapshot?.raw_hash || '—'}
                    </span>
                  </div>
                  <pre className="text-[11px] text-slate-300 whitespace-pre-wrap leading-relaxed">
                    {memoryData?.frozen_snapshot?.summary || 'Loading USER.md snapshot...'}
                  </pre>
                </div>

                {/* FTS5 Memory Search */}
                <div className="space-y-2">
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={memorySearch}
                      onChange={(e) => setMemorySearch(e.target.value)}
                      placeholder="Search SQLite FTS5 memories..."
                      className="flex-1 bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs focus:outline-none focus:border-indigo-500"
                    />
                    <button
                      type="button"
                      onClick={() => refreshAll(memorySearch)}
                      className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs border border-slate-700"
                    >
                      Search
                    </button>
                  </div>
                  {memoryData?.items.map((mem) => (
                    <div
                      key={mem.id}
                      className="p-2.5 rounded-xl bg-slate-950 border border-slate-800 text-xs"
                    >
                      <div className="flex justify-between text-[10px] text-slate-500 mb-1">
                        <span className="uppercase text-emerald-400">{mem.category}</span>
                        <span>{mem.source}</span>
                      </div>
                      <p className="text-slate-200">{mem.content}</p>
                    </div>
                  ))}
                </div>
              </>
            )}

            {activeTab === 'skills' && (
              <div className="space-y-3">
                {skills.map((skill) => (
                  <div
                    key={skill.name}
                    className={`rounded-xl p-3 border ${
                      skill.is_newly_learned
                        ? 'bg-emerald-950/30 border-emerald-500/40'
                        : 'bg-slate-950 border-slate-800'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1.5">
                      <span className="text-xs font-semibold text-slate-100">{skill.name}</span>
                      {skill.is_newly_learned ? (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 font-semibold">
                          AUTO-LEARNED
                        </span>
                      ) : (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                          STARTER SKILL
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-slate-400 mb-2">{skill.trigger_pattern}</p>
                    <pre className="text-[10px] bg-slate-900 border border-slate-800 rounded-lg p-2 overflow-x-auto text-slate-300 whitespace-pre-wrap">
                      {skill.content}
                    </pre>
                  </div>
                ))}
              </div>
            )}

            {activeTab === 'audit' && (
              <div className="space-y-2.5">
                {actions.length === 0 ? (
                  <p className="text-xs text-slate-400">No entries recorded in SQLite action_log yet.</p>
                ) : (
                  actions.map((row) => (
                    <div
                      key={row.id}
                      className="rounded-xl bg-slate-950 border border-slate-800 p-3 space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-slate-200">
                          #{row.id} {row.action_type}
                        </span>
                        <span
                          className={`text-[10px] px-2 py-0.5 rounded-full border ${statusBadgeClass(
                            row.status,
                          )}`}
                        >
                          {row.status}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-400">
                        {row.agent_name} • {row.tier} • {new Date(row.timestamp).toLocaleString()}
                      </p>
                      <p className="text-[10px] text-slate-500 truncate">
                        idempotency_key: {row.idempotency_key}
                      </p>
                      <pre className="text-[10px] bg-slate-900 border border-slate-800 rounded-lg p-2 overflow-x-auto text-slate-300">
                        {JSON.stringify(row.payload, null, 2)}
                      </pre>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        </section>
      </main>
    </div>
  )
}
