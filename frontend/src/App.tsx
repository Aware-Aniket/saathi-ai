import { useEffect, useRef, useState } from 'react'
import { ApprovalDesk } from './components/ApprovalDesk'
import { BrainInspector } from './components/BrainInspector'
import { ChiefOfStaffConsole } from './components/ChiefOfStaffConsole'
import { ContextDrawer } from './components/ContextDrawer'
import {
  ActionLogItem,
  AppMode,
  ChatMessage,
  HealthStatus,
  InspectorTab,
  IntegrationsStatusResponse,
  MemoryResponse,
  SkillItem,
  WorkspaceData,
} from './types'

const SESSION_ID = 'dashboard'

function nowTimeLabel(): string {
  return new Date().toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

export default function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [integrations, setIntegrations] = useState<IntegrationsStatusResponse | null>(null)
  const [appMode, setAppMode] = useState<AppMode>('sandbox')
  const [connectingApp, setConnectingApp] = useState<string | null>(null)
  const [workspace, setWorkspace] = useState<WorkspaceData | null>(null)
  const [actions, setActions] = useState<ActionLogItem[]>([])
  const [skills, setSkills] = useState<SkillItem[]>([])
  const [memoryData, setMemoryData] = useState<MemoryResponse | null>(null)
  const [memorySearch, setMemorySearch] = useState('')
  const [activeTab, setActiveTab] = useState<InspectorTab>('snapshot')
  const [busyActionId, setBusyActionId] = useState<number | null>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)

  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'init-1',
      role: 'assistant',
      timestamp: nowTimeLabel(),
      text: 'Chief of Staff desk initialized with frozen USER.md context. Connect Gmail & Calendar for Live Apps mode, or use Sample Sandbox ("Load Sample Life") to test end-to-end.',
    },
  ])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [seeding, setSeeding] = useState(false)
  const [runningWalkthrough, setRunningWalkthrough] = useState(false)
  const [demoSeeded, setDemoSeeded] = useState(false)
  const [errandTriggered, setErrandTriggered] = useState(false)
  const [actionApproved, setActionApproved] = useState(false)

  const inputRef = useRef<HTMLInputElement | null>(null)

  const refreshAll = async (q = memorySearch, targetMode: AppMode = appMode) => {
    try {
      const [hRes, iRes, wRes, aRes, sRes, mRes] = await Promise.all([
        fetch('/api/health'),
        fetch('/api/integrations/status'),
        fetch(`/api/workspace?mode=${targetMode}`),
        fetch(`/api/actions?include_preview=true&session_id=${SESSION_ID}&limit=50`),
        fetch('/api/skills'),
        fetch(`/api/memory?q=${encodeURIComponent(q)}&limit=15`),
      ])
      if (hRes.ok) setHealth(await hRes.json())
      if (iRes.ok) setIntegrations(await iRes.json())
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
    const onFocus = () => {
      refreshAll()
    }
    window.addEventListener('focus', onFocus)
    return () => window.removeEventListener('focus', onFocus)
  }, [])

  const handleModeSwitch = async (nextMode: AppMode) => {
    setAppMode(nextMode)
    await refreshAll(memorySearch, nextMode)
  }

  const handleConnectApp = async (appName: 'gmail' | 'googlecalendar') => {
    if (connectingApp) return
    setConnectingApp(appName)
    try {
      const res = await fetch(`/api/integrations/connect/${appName}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ callback_url: window.location.origin }),
      })
      const data = await res.json()
      if (!res.ok) {
        throw new Error(data.detail || `HTTP ${res.status}`)
      }
      if (data.redirect_url) {
        window.open(data.redirect_url, '_blank', 'noopener,noreferrer')
        setMessages((prev) => [
          ...prev,
          {
            id: `oauth-${Date.now()}`,
            role: 'assistant',
            timestamp: nowTimeLabel(),
            text: `Composio OAuth link generated for ${appName}. Complete authorization in the opened tab (${data.redirect_url}), then switch to Live Apps mode.`,
          },
        ])
      }
      await refreshAll()
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `oauth-err-${Date.now()}`,
          role: 'assistant',
          timestamp: nowTimeLabel(),
          text: `Could not start ${appName} connection (${err instanceof Error ? err.message : 'unknown error'}).`,
        },
      ])
    } finally {
      setConnectingApp(null)
    }
  }

  const submitPrompt = async (promptText: string) => {
    const trimmed = promptText.trim()
    if (!trimmed || sending) return

    setMessages((prev) => [
      ...prev,
      {
        id: `usr-${Date.now()}`,
        role: 'user',
        timestamp: nowTimeLabel(),
        text: trimmed,
      },
    ])
    setInput('')
    setSending(true)

    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: trimmed, session_id: SESSION_ID, mode: appMode }),
      })
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`)
      }
      const data = await res.json()
      setMessages((prev) => [
        ...prev,
        {
          id: `ast-${Date.now()}`,
          role: 'assistant',
          timestamp: nowTimeLabel(),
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
          id: `err-${Date.now()}`,
          role: 'assistant',
          timestamp: nowTimeLabel(),
          text: `Failed to reach /api/chat (${err instanceof Error ? err.message : 'unknown error'}).`,
        },
      ])
    } finally {
      setSending(false)
    }
  }

  const handleLoadSampleLife = async () => {
    if (seeding) return
    setSeeding(true)
    try {
      const res = await fetch('/api/demo/seed', { method: 'POST' })
      if (res.ok) {
        const data = await res.json()
        setAppMode('sandbox')
        setDemoSeeded(true)
        setMessages((prev) => [
          ...prev,
          {
            id: `seed-${Date.now()}`,
            role: 'assistant',
            timestamp: nowTimeLabel(),
            text: `Loaded "${data.scenario}": ${data.inbox_count} inbox emails (Horizon Air refund ORD-A3-7741, BESCOM utility bill, Dr. Rao clinic appointment request), ${data.calendar_count} calendar events, and ${data.bills_count} upcoming bills.`,
          },
        ])
        await refreshAll(memorySearch, 'sandbox')
      }
    } finally {
      setSeeding(false)
    }
  }

  const handleNewErrand = () => {
    setInput('')
    inputRef.current?.focus()
  }

  const handleRunWalkthrough = async () => {
    if (runningWalkthrough || sending || seeding) return
    setRunningWalkthrough(true)
    try {
      await handleLoadSampleLife()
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
            id: `exec-${Date.now()}`,
            role: 'assistant',
            timestamp: nowTimeLabel(),
            text: `Approved & Executed action #${id} (${result.action?.action_type}): ${JSON.stringify(result.execution_result)}`,
          },
        ])
      }
      await refreshAll()
    } finally {
      setBusyActionId(null)
    }
  }

  const isSystemReady = health?.status === 'ok' && Boolean(memoryData?.frozen_snapshot?.raw_hash)
  const gmailConnected = Boolean(integrations?.apps?.gmail?.connected)
  const calendarConnected = Boolean(integrations?.apps?.googlecalendar?.connected)

  return (
    <div className="min-h-screen bg-[#FAF9F6] text-[#18181B] flex flex-col">
      {/* Minimal 48px Top Utility Bar */}
      <header className="min-h-12 border-b border-[#E6E4DD] bg-[#FFFFFF] px-6 py-1.5 flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-3 min-w-0">
          <span className="text-[14px] font-semibold tracking-[0.08em] text-[#18181B]">
            SAATHI
          </span>
          <span className="hidden md:inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-[#FAF9F6] border border-[#E6E4DD] text-[#6B6B66] truncate">
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                isSystemReady ? 'bg-[#14532D]' : health?.status === 'ok' ? 'bg-[#B45309]' : 'bg-[#991B1B]'
              }`}
            />
            {health?.status === 'ok'
              ? 'System Ready · Frozen USER.md Loaded'
              : 'Backend Offline'}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {/* Mode Switcher: Live Apps | Sample Sandbox */}
          <div
            role="group"
            aria-label="Execution Mode"
            className="inline-flex items-center rounded-md border border-[#E6E4DD] bg-[#FAF9F6] p-0.5 text-[11px] font-medium"
          >
            <button
              type="button"
              onClick={() => handleModeSwitch('live')}
              className={`px-2.5 py-1 rounded transition ${
                appMode === 'live'
                  ? 'bg-[#14532D] text-[#FFFFFF]'
                  : 'text-[#6B6B66] hover:text-[#18181B]'
              }`}
            >
              Live Apps
            </button>
            <button
              type="button"
              onClick={() => handleModeSwitch('sandbox')}
              className={`px-2.5 py-1 rounded transition ${
                appMode === 'sandbox'
                  ? 'bg-[#FFFFFF] text-[#18181B] border border-[#E6E4DD]'
                  : 'text-[#6B6B66] hover:text-[#18181B]'
              }`}
            >
              Sample Sandbox
            </button>
          </div>

          {/* Composio OAuth Connection Buttons */}
          <button
            type="button"
            disabled={connectingApp === 'gmail'}
            onClick={() => handleConnectApp('gmail')}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border text-[11px] font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D] ${
              gmailConnected
                ? 'border-[#BBF7D0] bg-[#ECFDF5] text-[#14532D]'
                : 'border-[#E6E4DD] bg-[#FFFFFF] hover:bg-[#FAF9F6] text-[#18181B]'
            }`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                gmailConnected ? 'bg-[#14532D]' : 'bg-[#B45309]'
              }`}
            />
            {connectingApp === 'gmail'
              ? 'Connecting...'
              : gmailConnected
                ? 'Gmail Connected'
                : 'Connect Gmail'}
          </button>

          <button
            type="button"
            disabled={connectingApp === 'googlecalendar'}
            onClick={() => handleConnectApp('googlecalendar')}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border text-[11px] font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D] ${
              calendarConnected
                ? 'border-[#BBF7D0] bg-[#ECFDF5] text-[#14532D]'
                : 'border-[#E6E4DD] bg-[#FFFFFF] hover:bg-[#FAF9F6] text-[#18181B]'
            }`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                calendarConnected ? 'bg-[#14532D]' : 'bg-[#B45309]'
              }`}
            />
            {connectingApp === 'googlecalendar'
              ? 'Connecting...'
              : calendarConnected
                ? 'Calendar Connected'
                : 'Connect Calendar'}
          </button>

          <button
            type="button"
            disabled={seeding}
            onClick={handleLoadSampleLife}
            className="px-3 py-1.5 rounded-md border border-[#E6E4DD] bg-[#FFFFFF] hover:bg-[#FAF9F6] text-[#18181B] text-[12px] font-medium disabled:opacity-50 transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D]"
          >
            {seeding ? 'Loading...' : 'Load Sample Life'}
          </button>
          <button
            type="button"
            onClick={handleNewErrand}
            className="px-3 py-1.5 rounded-md bg-[#18181B] hover:bg-[#27272A] text-[#FFFFFF] text-[12px] font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D]"
          >
            + New Errand
          </button>
        </div>
      </header>

      {/* Balanced 2-Column Workspace + Collapsible Right Drawer */}
      <main className="flex-1 max-w-[1680px] w-full mx-auto p-6 flex flex-col lg:flex-row gap-4 min-w-0">
        {/* Left Column (42%): Chief of Staff Console */}
        <div className="w-full lg:w-[42%] shrink-0 min-w-0">
          <ChiefOfStaffConsole
            messages={messages}
            input={input}
            sending={sending}
            runningWalkthrough={runningWalkthrough}
            drawerOpen={drawerOpen}
            inputRef={inputRef}
            onInputChange={setInput}
            onSubmitPrompt={submitPrompt}
            onRunWalkthrough={handleRunWalkthrough}
            onToggleDrawer={() => setDrawerOpen((prev) => !prev)}
          />
        </div>

        {/* Right Column (58%): Action & Approval Desk (Top) + Memory & Skills Inspector (Bottom) */}
        <div className="flex-1 lg:w-[58%] flex flex-col gap-4 min-w-0">
          <ApprovalDesk
            actions={actions}
            busyActionId={busyActionId}
            onActionDecision={handleActionDecision}
          />
          <BrainInspector
            activeTab={activeTab}
            onTabChange={setActiveTab}
            memoryData={memoryData}
            memorySearch={memorySearch}
            onMemorySearchChange={setMemorySearch}
            onExecuteMemorySearch={(q) => refreshAll(q)}
            skills={skills}
            actions={actions}
          />
        </div>

        {/* Collapsible Right Drawer */}
        <ContextDrawer
          open={drawerOpen}
          workspace={workspace}
          appMode={appMode}
          demoSeeded={demoSeeded}
          errandTriggered={errandTriggered}
          actionApproved={actionApproved}
          onClose={() => setDrawerOpen(false)}
        />
      </main>
    </div>
  )
}
