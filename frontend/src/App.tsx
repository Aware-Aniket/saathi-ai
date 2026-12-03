import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { CheckCircle2, SlidersHorizontal } from 'lucide-react'
import { ApprovalDesk } from './components/ApprovalDesk'
import { ChiefOfStaffConsole } from './components/ChiefOfStaffConsole'
import { UnderTheHoodDrawer } from './components/UnderTheHoodDrawer'
import {
  ActionLogItem,
  AppMode,
  ChatMessage,
  HealthStatus,
  HoodTab,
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

function formatApprovalToast(actionType: string | undefined, result: Record<string, unknown> | undefined): string {
  if (actionType === 'pay_bill') {
    const vendor = String(result?.vendor || 'bill')
    return `Payment completed — ${vendor} is marked paid.`
  }
  if (actionType === 'send_gmail_message' || actionType === 'send_email') {
    const recipient = String(result?.recipient || 'recipient')
    return `Email sent to ${recipient}.`
  }
  if (actionType === 'create_calendar_event' || actionType === 'calendar_hold') {
    const summary = String(result?.summary || result?.title || 'event')
    return `Added "${summary}" to your calendar.`
  }
  return 'Action approved and completed.'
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
  const [hoodOpen, setHoodOpen] = useState(false)
  const [hoodTab, setHoodTab] = useState<HoodTab>('skills')
  const [busyActionId, setBusyActionId] = useState<number | null>(null)
  const [justApprovedIds, setJustApprovedIds] = useState<Record<number, boolean>>({})
  const [toastMessage, setToastMessage] = useState<string | null>(null)

  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'init-1',
      role: 'assistant',
      timestamp: nowTimeLabel(),
      text: "Hi! I'm SAATHI, your personal Chief of Staff. Pick an everyday errand below—or click Try 1-Click Demo—and I'll research the details and prepare everything for your sign-off.",
    },
  ])
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [pendingPromptText, setPendingPromptText] = useState('')
  const [seeding, setSeeding] = useState(false)
  const [runningWalkthrough, setRunningWalkthrough] = useState(false)

  const inputRef = useRef<HTMLInputElement | null>(null)

  const showToast = (msg: string) => {
    setToastMessage(msg)
    window.setTimeout(() => {
      setToastMessage((prev) => (prev === msg ? null : prev))
    }, 3400)
  }

  const refreshAll = async (q = memorySearch, targetMode: AppMode = appMode) => {
    const safeFetch = async (url: string) => {
      try {
        return await fetch(url)
      } catch {
        return null
      }
    }
    const [hRes, iRes, wRes, aRes, sRes, mRes] = await Promise.all([
      safeFetch('/api/health'),
      safeFetch('/api/integrations/status'),
      safeFetch(`/api/workspace?mode=${targetMode}`),
      safeFetch(`/api/actions?include_preview=true&session_id=${SESSION_ID}&limit=50`),
      safeFetch('/api/skills'),
      safeFetch(`/api/memory?q=${encodeURIComponent(q)}&limit=15`),
    ])
    if (hRes && hRes.ok) setHealth(await hRes.json())
    else if (hRes === null) setHealth(null)
    if (iRes && iRes.ok) setIntegrations(await iRes.json())
    if (wRes && wRes.ok) setWorkspace(await wRes.json())
    if (aRes && aRes.ok) {
      const data = await aRes.json()
      setActions(data.items || [])
    }
    if (sRes && sRes.ok) {
      const data = await sRes.json()
      setSkills(data.skills || [])
    }
    if (mRes && mRes.ok) {
      setMemoryData(await mRes.json())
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
        throw new Error(data.detail || 'Connection could not be started.')
      }
      if (data.redirect_url) {
        window.open(data.redirect_url, '_blank', 'noopener,noreferrer')
        const label = appName === 'gmail' ? 'Gmail' : 'Google Calendar'
        setMessages((prev) => [
          ...prev,
          {
            id: `oauth-${Date.now()}`,
            role: 'assistant',
            timestamp: nowTimeLabel(),
            text: `I opened a secure ${label} authorization link in a new tab. Once you approve access, switch to Live Apps mode anytime.`,
          },
        ])
      }
      await refreshAll()
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: `oauth-err-${Date.now()}`,
          role: 'assistant',
          timestamp: nowTimeLabel(),
          text: 'Could not start the app connection right now. You can continue using Sample Mode in the meantime.',
        },
      ])
    } finally {
      setConnectingApp(null)
    }
  }

  const submitPrompt = async (promptText: string, overrideMode?: AppMode) => {
    const trimmed = promptText.trim()
    if (!trimmed || sending) return
    const targetMode = overrideMode || appMode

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
    setPendingPromptText(trimmed)
    setSending(true)

    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: trimmed, session_id: SESSION_ID, mode: targetMode }),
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
          agentTimings: data.agent_timings || [],
          totalParallelMs: data.total_parallel_ms,
          parallelExecution: Boolean(data.parallel_execution),
          olostepTools: data.olostep_tools_used || [],
          olostepOutput: data.olostep_output || null,
          matchedSkills: data.matched_skills || [],
          piiRedactedCount: data.pii_redacted_count || 0,
          mode: data.mode,
          statusNotice: data.status_notice,
        },
      ])
      await refreshAll(memorySearch, targetMode)
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: 'assistant',
          timestamp: nowTimeLabel(),
          text: "I couldn't reach your local SAATHI server just now. Make sure the backend is running and try again.",
        },
      ])
    } finally {
      setSending(false)
      setPendingPromptText('')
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
        setMessages((prev) => [
          ...prev,
          {
            id: `seed-${Date.now()}`,
            role: 'assistant',
            timestamp: nowTimeLabel(),
            text: `Sample life loaded! I added ${data.inbox_count} inbox messages (a delayed Horizon Air flight refund, a BESCOM bill, an unverified ₹18,500 Urgent Vendor Invoice, and Dr. Rao's clinic request) plus matching calendar events.`,
          },
        ])
        showToast('Sample Mode loaded with realistic inbox, bills, and calendar.')
        await refreshAll(memorySearch, 'sandbox')
      }
    } finally {
      setSeeding(false)
    }
  }

  const handleRunWalkthrough = async () => {
    if (runningWalkthrough || sending || seeding) return
    setRunningWalkthrough(true)
    try {
      await handleLoadSampleLife()
      await submitPrompt(
        'Check my inbox and memory for delayed order/flight refunds (Order ORD-A3-7741, callback +91 98765 43210), look up Horizon Air refund policy via Olostep, draft a refund claim, and queue an escalation email for my approval.',
        'sandbox',
      )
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
        setJustApprovedIds((prev) => ({ ...prev, [id]: true }))
        const friendlySummary = formatApprovalToast(
          result.action?.action_type,
          result.execution_result,
        )
        showToast(friendlySummary)
        setMessages((prev) => [
          ...prev,
          {
            id: `exec-${Date.now()}`,
            role: 'assistant',
            timestamp: nowTimeLabel(),
            text: friendlySummary,
          },
        ])
        await new Promise((resolve) => window.setTimeout(resolve, 420))
        setJustApprovedIds((prev) => {
          const next = { ...prev }
          delete next[id]
          return next
        })
      } else if (res.ok && decision === 'reject') {
        showToast('Action dismissed—nothing was sent or charged.')
      }
      await refreshAll()
    } finally {
      setBusyActionId(null)
    }
  }

  const handleUpdateSafetyLimits = async (
    maxPaymentInr: number,
    requireEmailApproval: boolean,
  ) => {
    const res = await fetch('/api/guardrails/limits', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        max_single_payment_inr: maxPaymentInr,
        require_explicit_approval_for_external_emails: requireEmailApproval,
      }),
    })
    if (res.ok) {
      showToast(`Safety cap updated to ₹${maxPaymentInr.toLocaleString('en-IN')}.`)
      await refreshAll()
    }
  }

  const gmailConnected = Boolean(integrations?.apps?.gmail?.connected)
  const calendarConnected = Boolean(integrations?.apps?.googlecalendar?.connected)
  const isOnline = health?.status === 'ok'
  const statusLabel = !isOnline
    ? 'Offline'
    : appMode === 'live' && (gmailConnected || calendarConnected)
      ? 'Connected'
      : appMode === 'live'
        ? 'Live Apps'
        : 'Demo Mode'

  const newlyLearnedCount = skills.filter((s) => s.is_newly_learned).length

  return (
    <div className="min-h-screen bg-[#FAF9F6] text-[#18181B] flex flex-col">
      {/* Simplified Warm Top Utility Bar */}
      <header className="min-h-13 border-b border-[#E6E4DD] bg-[#FFFFFF] px-4 sm:px-6 py-2 flex flex-wrap items-center justify-between gap-2.5 shrink-0">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="flex items-baseline gap-2">
            <span className="text-[14px] font-semibold tracking-[0.08em] text-[#18181B]">
              SAATHI
            </span>
            <span className="hidden sm:inline text-[12px] text-[#6B6B66]">
              · Your Personal Chief of Staff
            </span>
          </div>

          <span className="inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-[#FAF9F6] border border-[#E6E4DD] text-[#18181B]">
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                !isOnline
                  ? 'bg-[#991B1B]'
                  : appMode === 'live' && (gmailConnected || calendarConnected)
                    ? 'bg-[#14532D]'
                    : 'bg-[#14532D]/70'
              }`}
            />
            {statusLabel}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 sm:gap-2 min-w-0 w-full lg:w-auto">
          {/* Mode Switcher */}
          <div
            role="group"
            aria-label="Execution Mode"
            className="inline-flex items-center rounded-lg border border-[#E6E4DD] bg-[#FAF9F6] p-0.5 text-[11.5px] font-medium"
          >
            <button
              type="button"
              onClick={() => handleModeSwitch('live')}
              className={`px-2.5 py-1 rounded-md transition ${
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
              className={`px-2.5 py-1 rounded-md transition ${
                appMode === 'sandbox'
                  ? 'bg-[#FFFFFF] text-[#18181B] border border-[#E6E4DD]'
                  : 'text-[#6B6B66] hover:text-[#18181B]'
              }`}
            >
              Sample Mode
            </button>
          </div>

          {/* Connect Gmail / Calendar */}
          <button
            type="button"
            disabled={connectingApp === 'gmail'}
            onClick={() => handleConnectApp('gmail')}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-[11.5px] font-medium transition ${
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
                ? 'Gmail'
                : 'Connect Gmail'}
          </button>

          <button
            type="button"
            disabled={connectingApp === 'googlecalendar'}
            onClick={() => handleConnectApp('googlecalendar')}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-[11.5px] font-medium transition ${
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
                ? 'Calendar'
                : 'Connect Calendar'}
          </button>

          <button
            type="button"
            disabled={seeding}
            onClick={handleLoadSampleLife}
            className="px-3 py-1.5 rounded-lg border border-[#E6E4DD] bg-[#FFFFFF] hover:bg-[#FAF9F6] text-[#18181B] text-[12px] font-medium disabled:opacity-50 transition"
          >
            {seeding ? 'Loading...' : 'Load Sample Life'}
          </button>

          {/* Under the Hood Drawer Trigger */}
          <button
            type="button"
            onClick={() => setHoodOpen(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#18181B] hover:bg-[#27272A] text-[#FFFFFF] text-[12px] font-medium transition"
          >
            <SlidersHorizontal className="w-3.5 h-3.5" />
            <span>Under the Hood</span>
            <span
              className={`font-mono text-[10px] px-1.5 py-0.2 rounded-full tabular-nums ${
                newlyLearnedCount > 0
                  ? 'bg-[#14532D] text-[#FFFFFF]'
                  : 'bg-[#FFFFFF]/15 text-[#FFFFFF]'
              }`}
            >
              {skills.length}
            </span>
          </button>
        </div>
      </header>

      {/* Calm 2-Column Everyday Workspace */}
      <main className="flex-1 max-w-[1520px] w-full mx-auto p-6 flex flex-col lg:flex-row gap-5 min-w-0">
        {/* Left Column: Plain-English Conversation */}
        <div className="w-full lg:w-[46%] shrink-0 min-w-0">
          <ChiefOfStaffConsole
            messages={messages}
            input={input}
            sending={sending}
            pendingPromptText={pendingPromptText}
            appMode={appMode}
            gmailConnected={gmailConnected}
            calendarConnected={calendarConnected}
            runningWalkthrough={runningWalkthrough}
            inputRef={inputRef}
            onInputChange={setInput}
            onSubmitPrompt={(p) => submitPrompt(p)}
            onConnectApp={handleConnectApp}
            onSwitchToSampleMode={() => handleModeSwitch('sandbox')}
            onRunWalkthrough={handleRunWalkthrough}
          />
        </div>

        {/* Right Column: Human-Readable Action Cards + Completed Today */}
        <div className="flex-1 lg:w-[54%] min-w-0">
          <ApprovalDesk
            actions={actions}
            busyActionId={busyActionId}
            justApprovedIds={justApprovedIds}
            onActionDecision={handleActionDecision}
          />
        </div>
      </main>

      {/* Under the Hood Slide-Over Drawer for Hackathon Judges */}
      <UnderTheHoodDrawer
        open={hoodOpen}
        activeTab={hoodTab}
        appMode={appMode}
        memoryData={memoryData}
        memorySearch={memorySearch}
        skills={skills}
        actions={actions}
        workspace={workspace}
        onClose={() => setHoodOpen(false)}
        onTabChange={setHoodTab}
        onMemorySearchChange={setMemorySearch}
        onExecuteMemorySearch={(q) => refreshAll(q)}
        onUpdateSafetyLimits={handleUpdateSafetyLimits}
      />

      {/* Green Confirmation Toast */}
      <AnimatePresence>
        {toastMessage && (
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            role="status"
            className="fixed bottom-5 right-5 z-50 inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-[#14532D] text-[#FFFFFF] text-[13px] font-medium shadow-md"
          >
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{toastMessage}</span>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
