import React, { useState } from 'react'
import { ArrowUp, ChevronDown, ChevronRight, PanelRightOpen, Play } from 'lucide-react'
import { ChatMessage } from '../types'

interface ChiefOfStaffConsoleProps {
  messages: ChatMessage[]
  input: string
  sending: boolean
  runningWalkthrough: boolean
  drawerOpen: boolean
  inputRef: React.RefObject<HTMLInputElement | null>
  onInputChange: (value: string) => void
  onSubmitPrompt: (prompt: string) => void
  onRunWalkthrough: () => void
  onToggleDrawer: () => void
}

const ERRAND_CHIPS: Array<{ label: string; prompt: string }> = [
  {
    label: 'Chase delayed refund',
    prompt:
      'Check my inbox and memory for delayed order/flight refunds (Order ORD-A3-7741, callback +91 98765 43210), look up Horizon Air refund policy via Olostep, draft a refund claim (Tier 1), and queue an escalation email for approval (Tier 2).',
  },
  {
    label: 'Audit upcoming bills',
    prompt:
      'Audit my upcoming bills and queue a Tier 2 bill payment approval request for the BESCOM Electricity bill.',
  },
  {
    label: 'Resolve clinic conflict',
    prompt:
      'Check my inbox for the clinic appointment request, check calendar conflicts on 2026-12-03, draft a calendar hold (Tier 1) for the conflict-free slot, and queue a confirmation email (Tier 2).',
  },
]

export function ChiefOfStaffConsole({
  messages,
  input,
  sending,
  runningWalkthrough,
  drawerOpen,
  inputRef,
  onInputChange,
  onSubmitPrompt,
  onRunWalkthrough,
  onToggleDrawer,
}: ChiefOfStaffConsoleProps) {
  const [expandedTraces, setExpandedTraces] = useState<Record<string, boolean>>({})

  const toggleTrace = (id: string) => {
    setExpandedTraces((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!input.trim() || sending) return
    onSubmitPrompt(input)
  }

  return (
    <section className="bg-[#FFFFFF] border border-[#E6E4DD] rounded-lg flex flex-col min-h-[640px] lg:h-[calc(100vh-112px)] shadow-[0_1px_2px_rgba(24,24,27,0.04)]">
      {/* Console Header */}
      <div className="px-5 py-3 border-b border-[#E6E4DD] flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <h2 className="text-[13px] font-semibold tracking-tight text-[#18181B]">
            Chief of Staff Console
          </h2>
          <span className="font-mono text-[11px] text-[#6B6B66]">saathi_orchestrator</span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={runningWalkthrough || sending}
            onClick={onRunWalkthrough}
            className="inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 py-1 rounded border border-[#14532D]/30 bg-[#14532D]/5 text-[#14532D] hover:bg-[#14532D]/10 disabled:opacity-50 transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D]"
          >
            <Play className="w-3 h-3" />
            {runningWalkthrough ? 'Running Walkthrough...' : '1-Click Demo Walkthrough'}
          </button>

          {!drawerOpen && (
            <button
              type="button"
              onClick={onToggleDrawer}
              title="Open Life Context Drawer"
              className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-1 rounded border border-[#E6E4DD] text-[#6B6B66] hover:text-[#18181B] hover:bg-[#FAF9F6] transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D]"
            >
              <PanelRightOpen className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Context</span>
            </button>
          )}
        </div>
      </div>

      {/* Document-Style Memo Stream */}
      <div className="flex-1 overflow-y-auto px-5 py-4 divide-y divide-[#F0EFE9]">
        {messages.map((msg) => {
          const isAssistant = msg.role === 'assistant'
          const hasTrace =
            isAssistant &&
            ((msg.subAgents && msg.subAgents.length > 0) ||
              (msg.olostepTools && msg.olostepTools.length > 0) ||
              (msg.matchedSkills && msg.matchedSkills.length > 0) ||
              Boolean(msg.olostepOutput) ||
              (msg.piiRedactedCount ?? 0) > 0)
          const traceOpen = expandedTraces[msg.id] ?? true

          return (
            <article
              key={msg.id}
              className={`py-3.5 first:pt-0 last:pb-0 pl-3.5 border-l-2 ${
                isAssistant ? 'border-[#14532D]' : 'border-[#D6D3CB]'
              }`}
            >
              <div className="flex items-center justify-between gap-2 mb-1.5">
                <span
                  className={`text-[11px] font-semibold uppercase tracking-wider ${
                    isAssistant ? 'text-[#14532D]' : 'text-[#6B6B66]'
                  }`}
                >
                  {isAssistant ? 'Saathi · Chief of Staff' : 'Principal · Directive'}
                </span>
                <span className="font-mono text-[11px] text-[#6B6B66] tabular-nums">
                  {msg.timestamp}
                </span>
              </div>

              <div className="text-[13.5px] leading-relaxed text-[#18181B] whitespace-pre-wrap">
                {msg.text}
              </div>

              {/* Inline Execution Trace Accordion */}
              {hasTrace && (
                <div className="mt-2.5 border border-[#E6E4DD] rounded bg-[#FAF9F6]">
                  <button
                    type="button"
                    onClick={() => toggleTrace(msg.id)}
                    aria-expanded={traceOpen}
                    className="w-full px-3 py-1.5 flex items-center justify-between text-[11px] font-medium text-[#6B6B66] hover:text-[#18181B] transition focus-visible:outline-2 focus-visible:outline-[#14532D]"
                  >
                    <span className="flex items-center gap-1.5">
                      {traceOpen ? (
                        <ChevronDown className="w-3.5 h-3.5" />
                      ) : (
                        <ChevronRight className="w-3.5 h-3.5" />
                      )}
                      <span>Execution Trace</span>
                      {msg.subAgents && msg.subAgents.length > 0 && (
                        <span className="font-mono text-[#18181B]">
                          · {msg.subAgents.join(', ')}
                        </span>
                      )}
                    </span>
                    <span className="font-mono tabular-nums text-[10px]">
                      {msg.olostepTools && msg.olostepTools.length > 0
                        ? 'Olostep: Invoked'
                        : 'Olostep: Not Invoked'}
                    </span>
                  </button>

                  {traceOpen && (
                    <div className="px-3 pb-2.5 pt-1 border-t border-[#E6E4DD] space-y-2 text-[12px]">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        <div>
                          <span className="text-[10px] uppercase tracking-wider text-[#6B6B66] block">
                            Ephemeral Sub-Agents
                          </span>
                          <span className="font-mono text-[11px] text-[#18181B]">
                            {msg.subAgents && msg.subAgents.length > 0
                              ? msg.subAgents.join(', ')
                              : 'saathi_orchestrator (direct)'}
                          </span>
                        </div>
                        <div>
                          <span className="text-[10px] uppercase tracking-wider text-[#6B6B66] block">
                            Olostep Live Web Lookup
                          </span>
                          <span className="font-mono text-[11px] text-[#18181B]">
                            {msg.olostepTools && msg.olostepTools.length > 0
                              ? `Yes (${msg.olostepTools.join(', ')})`
                              : 'No'}
                          </span>
                        </div>
                      </div>

                      {((msg.matchedSkills && msg.matchedSkills.length > 0) ||
                        (msg.piiRedactedCount ?? 0) > 0) && (
                        <div className="flex flex-wrap items-center gap-2 pt-0.5">
                          {msg.matchedSkills?.map((skill) => (
                            <span
                              key={skill}
                              className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[#FFFFFF] border border-[#E6E4DD] text-[#18181B]"
                            >
                              skill:{skill}
                            </span>
                          ))}
                          {(msg.piiRedactedCount ?? 0) > 0 && (
                            <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[#FEF3C7] border border-[#FDE68A] text-[#B45309] tabular-nums">
                              pii_masked:{msg.piiRedactedCount}
                            </span>
                          )}
                        </div>
                      )}

                      {msg.olostepOutput && (
                        <div className="rounded border border-[#E6E4DD] bg-[#FFFFFF] p-2.5 space-y-1">
                          <div className="flex items-center justify-between gap-2 text-[10px] font-mono text-[#6B6B66]">
                            <span>OLOSTEP RESULT ({msg.olostepOutput.status})</span>
                            {msg.olostepOutput.masked_query && (
                              <span className="truncate max-w-[240px]">
                                query: {msg.olostepOutput.masked_query}
                              </span>
                            )}
                          </div>
                          {msg.olostepOutput.answer && (
                            <p className="text-[12px] text-[#18181B] leading-snug">
                              {msg.olostepOutput.answer}
                            </p>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </article>
          )
        })}
      </div>

      {/* Errand Chips + Composer */}
      <div className="p-4 border-t border-[#E6E4DD] bg-[#FAF9F6]/60 space-y-2.5">
        <div className="flex flex-wrap items-center gap-1.5">
          {ERRAND_CHIPS.map((chip) => (
            <button
              key={chip.label}
              type="button"
              disabled={sending}
              onClick={() => onSubmitPrompt(chip.prompt)}
              className="text-[12px] font-medium px-2.5 py-1 rounded-md bg-[#FFFFFF] border border-[#E6E4DD] text-[#18181B] hover:border-[#14532D] hover:text-[#14532D] disabled:opacity-50 transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D]"
            >
              {chip.label}
            </button>
          ))}
        </div>

        <form onSubmit={handleFormSubmit} className="flex items-center gap-2">
          <input
            ref={inputRef}
            type="text"
            value={input}
            onChange={(e) => onInputChange(e.target.value)}
            placeholder="Issue an errand directive (e.g., check refunds, audit bills, schedule clinic)..."
            className="flex-1 bg-[#FFFFFF] border border-[#E6E4DD] rounded-md px-3 py-2 text-[13px] text-[#18181B] placeholder:text-[#6B6B66] focus:outline-none focus:border-[#14532D] focus:ring-2 focus:ring-[#14532D]/15 transition"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-[#14532D] hover:bg-[#166534] disabled:opacity-45 text-[#FFFFFF] text-[13px] font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D]"
          >
            <ArrowUp className="w-3.5 h-3.5" />
            {sending ? 'Working' : 'Send'}
          </button>
        </form>
      </div>
    </section>
  )
}
