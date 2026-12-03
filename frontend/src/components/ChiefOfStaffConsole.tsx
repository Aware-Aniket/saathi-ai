import React, { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { ArrowUp, ChevronDown, ChevronRight, Mic, MicOff, Play } from 'lucide-react'
import { AppMode, ChatMessage } from '../types'

interface SpeechRecognitionInstance {
  continuous: boolean
  interimResults: boolean
  lang: string
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
  onerror: (() => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
}

type SpeechRecognitionCtor = new () => SpeechRecognitionInstance

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === 'undefined') return null
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor
    webkitSpeechRecognition?: SpeechRecognitionCtor
  }
  return w.SpeechRecognition || w.webkitSpeechRecognition || null
}

interface ChiefOfStaffConsoleProps {
  messages: ChatMessage[]
  input: string
  sending: boolean
  pendingPromptText: string
  appMode: AppMode
  gmailConnected: boolean
  calendarConnected: boolean
  runningWalkthrough: boolean
  inputRef: React.RefObject<HTMLInputElement | null>
  onInputChange: (value: string) => void
  onSubmitPrompt: (prompt: string) => void
  onConnectApp: (app: 'gmail' | 'googlecalendar') => void
  onSwitchToSampleMode: () => void
  onRunWalkthrough: () => void
}

const ERRAND_PILLS: Array<{ label: string; prompt: string }> = [
  {
    label: 'Morning Briefing',
    prompt:
      'Run my Morning Briefing in parallel across my inbox, calendar conflicts, upcoming bills, and pending refunds.',
  },
  {
    label: 'Get my delayed flight refund',
    prompt:
      'Check my inbox and memory for delayed order/flight refunds (Order ORD-A3-7741, callback +91 98765 43210), look up Horizon Air refund policy via Olostep, draft a refund claim, and queue an escalation email for my approval.',
  },
  {
    label: 'Check & pay upcoming bills',
    prompt:
      'Audit my upcoming bills and flag any suspicious invoices or payments exceeding my spending limit for my sign-off.',
  },
  {
    label: 'Fix my clinic appointment conflict',
    prompt:
      'Check my inbox for the clinic appointment request, check calendar conflicts on 2026-12-03, and prepare a conflict-free calendar invite and confirmation email for my approval.',
  },
]

function getThinkingSteps(promptText: string): string[] {
  const lower = promptText.toLowerCase()
  if (lower.includes('briefing')) {
    return [
      'Dispatching specialist sub-agents in parallel...',
      'Scanning inbox, calendar conflicts, bills & refund policy...',
      'Evaluating spending limits & preparing your briefing...',
    ]
  }
  if (lower.includes('refund') || lower.includes('flight')) {
    return [
      'Checking your inbox...',
      'Looking up Horizon Air refund rules via Olostep...',
      'Drafting your claim for approval...',
    ]
  }
  if (lower.includes('bill') || lower.includes('bescom')) {
    return [
      'Checking your upcoming bills...',
      'Scanning for spending limit & anomaly alerts...',
      'Preparing your payment cards for sign-off...',
    ]
  }
  if (lower.includes('clinic') || lower.includes('conflict') || lower.includes('calendar')) {
    return [
      'Reading your clinic request...',
      'Scanning your calendar for open slots...',
      'Preparing your invite and reply for sign-off...',
    ]
  }
  return [
    'Reading your request...',
    'Checking your inbox, calendar, and notes...',
    'Preparing your next steps...',
  ]
}

export function ChiefOfStaffConsole({
  messages,
  input,
  sending,
  pendingPromptText,
  appMode,
  gmailConnected,
  calendarConnected,
  runningWalkthrough,
  inputRef,
  onInputChange,
  onSubmitPrompt,
  onConnectApp,
  onSwitchToSampleMode,
  onRunWalkthrough,
}: ChiefOfStaffConsoleProps) {
  const [expandedTraces, setExpandedTraces] = useState<Record<string, boolean>>({})
  const [stepIdx, setStepIdx] = useState(0)
  const [listening, setListening] = useState(false)
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null)
  const speechSupported = Boolean(getSpeechRecognitionCtor())

  const thinkingSteps = getThinkingSteps(pendingPromptText)

  useEffect(() => {
    if (!sending) {
      setStepIdx(0)
      return
    }
    const timer = window.setInterval(() => {
      setStepIdx((prev) => (prev + 1) % thinkingSteps.length)
    }, 1100)
    return () => window.clearInterval(timer)
  }, [sending, thinkingSteps.length])

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop()
    }
  }, [])

  const toggleVoiceInput = () => {
    const Ctor = getSpeechRecognitionCtor()
    if (!Ctor) return

    if (listening && recognitionRef.current) {
      recognitionRef.current.stop()
      setListening(false)
      return
    }

    const recognition = new Ctor()
    recognition.continuous = false
    recognition.interimResults = true
    recognition.lang = 'en-IN'
    recognition.onresult = (event) => {
      const transcripts: string[] = []
      for (let i = 0; i < event.results.length; i++) {
        transcripts.push(event.results[i][0]?.transcript || '')
      }
      onInputChange(transcripts.join(' ').trim())
    }
    recognition.onerror = () => {
      setListening(false)
    }
    recognition.onend = () => {
      setListening(false)
      inputRef.current?.focus()
    }
    recognitionRef.current = recognition
    setListening(true)
    recognition.start()
  }

  const toggleTrace = (id: string) => {
    setExpandedTraces((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!input.trim() || sending) return
    if (listening) {
      recognitionRef.current?.stop()
      setListening(false)
    }
    onSubmitPrompt(input)
  }

  const showLiveConnectBanner =
    appMode === 'live' && (!gmailConnected || !calendarConnected)

  return (
    <section className="bg-[#FFFFFF] border border-[#E6E4DD] rounded-xl flex flex-col min-h-[600px] lg:h-[calc(100vh-116px)] shadow-[0_1px_2px_rgba(24,24,27,0.03)]">
      {/* Calm Header */}
      <div className="px-5 py-3.5 border-b border-[#E6E4DD] flex items-center justify-between gap-2">
        <div>
          <h2 className="text-[14px] font-semibold tracking-tight text-[#18181B]">
            Conversation
          </h2>
          <p className="text-[11px] text-[#6B6B66]">
            Tell SAATHI what you need handled—nothing sends or pays without your OK.
          </p>
        </div>

        <button
          type="button"
          disabled={runningWalkthrough || sending}
          onClick={onRunWalkthrough}
          className="inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 py-1.5 rounded-md border border-[#14532D]/25 bg-[#14532D]/5 text-[#14532D] hover:bg-[#14532D]/10 disabled:opacity-50 transition shrink-0 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D]"
        >
          <Play className="w-3 h-3" />
          {runningWalkthrough ? 'Running Demo...' : 'Try 1-Click Demo'}
        </button>
      </div>

      {/* Friendly Welcome Banner when Live Apps isn't connected */}
      <AnimatePresence>
        {showLiveConnectBanner && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="border-b border-[#FDE68A] bg-[#FEF3C7]/45 px-5 py-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2.5">
              <p className="text-[12px] text-[#18181B] leading-snug">
                Connect Gmail &amp; Calendar to let SAATHI handle your real inbox, or try Sample Mode in one click.
              </p>
              <div className="flex flex-wrap items-center gap-1.5">
                {!gmailConnected && (
                  <button
                    type="button"
                    onClick={() => onConnectApp('gmail')}
                    className="px-2.5 py-1 rounded-md bg-[#FFFFFF] border border-[#E6E4DD] hover:border-[#14532D] text-[11px] font-medium text-[#18181B] transition"
                  >
                    Connect Gmail
                  </button>
                )}
                {!calendarConnected && (
                  <button
                    type="button"
                    onClick={() => onConnectApp('googlecalendar')}
                    className="px-2.5 py-1 rounded-md bg-[#FFFFFF] border border-[#E6E4DD] hover:border-[#14532D] text-[11px] font-medium text-[#18181B] transition"
                  >
                    Connect Calendar
                  </button>
                )}
                <button
                  type="button"
                  onClick={onSwitchToSampleMode}
                  className="px-2.5 py-1 rounded-md bg-[#14532D] hover:bg-[#166534] text-[#FFFFFF] text-[11px] font-medium transition"
                >
                  Try Sample Mode
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Plain-English Memo Stream */}
      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
        <AnimatePresence initial={false}>
          {messages.map((msg) => {
            const isAssistant = msg.role === 'assistant'
            const hasTrace =
              isAssistant &&
              ((msg.subAgents && msg.subAgents.length > 0) ||
                (msg.agentTimings && msg.agentTimings.length > 0) ||
                (msg.olostepTools && msg.olostepTools.length > 0) ||
                Boolean(msg.olostepOutput) ||
                (msg.piiRedactedCount ?? 0) > 0)
            const traceOpen = expandedTraces[msg.id] ?? Boolean(msg.parallelExecution)

            return (
              <motion.article
                key={msg.id}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.22, ease: 'easeOut' }}
                className={`pl-3.5 border-l-2 ${
                  isAssistant ? 'border-[#14532D]' : 'border-[#D6D3CB]'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span
                    className={`text-[11px] font-semibold ${
                      isAssistant ? 'text-[#14532D]' : 'text-[#6B6B66]'
                    }`}
                  >
                    {isAssistant ? 'SAATHI' : 'You'}
                  </span>
                  <span className="font-mono text-[10px] text-[#6B6B66] tabular-nums">
                    {msg.timestamp}
                  </span>
                </div>

                <div className="text-[14px] leading-relaxed text-[#18181B] whitespace-pre-wrap">
                  {msg.text}
                </div>

                {/* Subtle Collapsible Execution Trace for Judges / Power Users */}
                {hasTrace && (
                  <div className="mt-2">
                    <button
                      type="button"
                      onClick={() => toggleTrace(msg.id)}
                      aria-expanded={traceOpen}
                      className="inline-flex items-center gap-1 text-[11px] text-[#6B6B66] hover:text-[#18181B] transition focus-visible:outline-2 focus-visible:outline-[#14532D]"
                    >
                      {traceOpen ? (
                        <ChevronDown className="w-3 h-3" />
                      ) : (
                        <ChevronRight className="w-3 h-3" />
                      )}
                      <span>How SAATHI handled this</span>
                      {msg.parallelExecution && msg.totalParallelMs !== undefined && (
                        <span className="font-mono text-[#14532D] font-medium ml-1 tabular-nums">
                          · Parallel ({msg.totalParallelMs} ms)
                        </span>
                      )}
                      {(msg.piiRedactedCount ?? 0) > 0 && (
                        <span className="text-[#14532D] font-medium ml-1">
                          · Privacy protected
                        </span>
                      )}
                    </button>

                    <AnimatePresence>
                      {traceOpen && (
                        <motion.div
                          initial={{ opacity: 0, height: 0 }}
                          animate={{ opacity: 1, height: 'auto' }}
                          exit={{ opacity: 0, height: 0 }}
                          className="overflow-hidden"
                        >
                          <div className="mt-1.5 rounded-md border border-[#E6E4DD] bg-[#FAF9F6] p-3 space-y-2.5 text-[12px]">
                            {/* Parallel Agent Timings Table */}
                            {msg.agentTimings && msg.agentTimings.length > 0 ? (
                              <div className="space-y-1.5">
                                <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-[#6B6B66]">
                                  <span>ADK ParallelAgent Execution</span>
                                  <span className="tabular-nums text-[#14532D]">
                                    Wall time: {msg.totalParallelMs} ms
                                  </span>
                                </div>
                                <div className="divide-y divide-[#E6E4DD] rounded border border-[#E6E4DD] bg-[#FFFFFF]">
                                  {msg.agentTimings.map((t) => (
                                    <div
                                      key={t.agent}
                                      className="px-2.5 py-1.5 flex items-center justify-between gap-2 text-[11px]"
                                    >
                                      <div className="min-w-0">
                                        <span className="font-mono font-medium text-[#18181B]">
                                          {t.agent}
                                        </span>
                                        <span className="text-[#6B6B66] ml-2">
                                          {t.summary || t.task}
                                        </span>
                                      </div>
                                      <span className="font-mono text-[10.5px] text-[#14532D] tabular-nums shrink-0">
                                        {t.duration_ms} ms
                                      </span>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            ) : (
                              <div className="flex flex-wrap gap-2 text-[11px]">
                                {msg.subAgents?.map((agent) => (
                                  <span
                                    key={agent}
                                    className="font-mono px-2 py-0.5 rounded bg-[#FFFFFF] border border-[#E6E4DD] text-[#18181B]"
                                  >
                                    {agent}
                                  </span>
                                ))}
                              </div>
                            )}

                            <div className="flex flex-wrap gap-2 text-[11px]">
                              {msg.olostepTools?.map((tool) => (
                                <span
                                  key={tool}
                                  className="font-mono px-2 py-0.5 rounded bg-[#ECFDF5] border border-[#BBF7D0] text-[#14532D]"
                                >
                                  Olostep: {tool}
                                </span>
                              ))}
                              {(msg.piiRedactedCount ?? 0) > 0 && (
                                <span className="font-mono px-2 py-0.5 rounded bg-[#FEF3C7] border border-[#FDE68A] text-[#B45309] tabular-nums">
                                  {msg.piiRedactedCount} private fields masked
                                </span>
                              )}
                            </div>

                            {msg.olostepOutput?.answer && (
                              <div className="rounded border border-[#E6E4DD] bg-[#FFFFFF] p-2.5 space-y-1">
                                <div className="flex items-center justify-between text-[10px] font-mono text-[#6B6B66]">
                                  <span>
                                    WEB LOOKUP ({msg.olostepOutput.cached ? 'CACHED' : 'LIVE'})
                                  </span>
                                  {msg.olostepOutput.masked_query && (
                                    <span className="truncate max-w-[220px]">
                                      {msg.olostepOutput.masked_query}
                                    </span>
                                  )}
                                </div>
                                <p className="text-[12px] text-[#18181B] leading-snug">
                                  {msg.olostepOutput.answer}
                                </p>
                              </div>
                            )}
                          </div>
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </div>
                )}
              </motion.article>
            )
          })}
        </AnimatePresence>

        {/* Animated Live Thinking Steps */}
        <AnimatePresence>
          {sending && (
            <motion.div
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              className="pl-3.5 border-l-2 border-[#14532D]/40 py-1"
            >
              <div className="inline-flex items-center gap-2.5 px-3 py-2 rounded-lg border border-[#E6E4DD] bg-[#FAF9F6]">
                <span className="relative flex h-2 w-2">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#14532D] opacity-60" />
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-[#14532D]" />
                </span>
                <AnimatePresence mode="wait">
                  <motion.span
                    key={thinkingSteps[stepIdx]}
                    initial={{ opacity: 0, y: 4 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -4 }}
                    transition={{ duration: 0.18 }}
                    className="text-[12.5px] font-medium text-[#18181B]"
                  >
                    {thinkingSteps[stepIdx]}
                  </motion.span>
                </AnimatePresence>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Friendly Prompt Pills + Input with Voice Directive Mic */}
      <div className="p-4 border-t border-[#E6E4DD] bg-[#FAF9F6]/70 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          {ERRAND_PILLS.map((pill) => (
            <motion.button
              key={pill.label}
              type="button"
              disabled={sending}
              whileHover={{ scale: 1.02 }}
              whileTap={{ scale: 0.98 }}
              onClick={() => onSubmitPrompt(pill.prompt)}
              className="text-[12px] font-medium px-3 py-1.5 rounded-full bg-[#FFFFFF] border border-[#E6E4DD] text-[#18181B] hover:border-[#14532D] hover:text-[#14532D] disabled:opacity-50 transition-colors shadow-[0_1px_2px_rgba(24,24,27,0.03)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D]"
            >
              {pill.label}
            </motion.button>
          ))}
        </div>

        <form onSubmit={handleFormSubmit} className="flex items-center gap-2">
          <div className="relative flex-1 flex items-center">
            <input
              ref={inputRef}
              type="text"
              value={input}
              onChange={(e) => onInputChange(e.target.value)}
              placeholder={
                listening
                  ? 'Listening... speak your errand'
                  : 'Ask SAATHI to chase a refund, check bills, or schedule something...'
              }
              className={`w-full bg-[#FFFFFF] border rounded-lg pl-3.5 ${
                speechSupported ? 'pr-10' : 'pr-3.5'
              } py-2.5 text-[13.5px] text-[#18181B] placeholder:text-[#6B6B66] focus:outline-none focus:ring-2 transition ${
                listening
                  ? 'border-[#991B1B] focus:border-[#991B1B] focus:ring-[#991B1B]/15'
                  : 'border-[#E6E4DD] focus:border-[#14532D] focus:ring-[#14532D]/15'
              }`}
            />

            {speechSupported && (
              <button
                type="button"
                onClick={toggleVoiceInput}
                aria-label={listening ? 'Stop voice recording' : 'Speak your errand'}
                title={listening ? 'Stop recording' : 'Speak errand (Web Speech API)'}
                className={`absolute right-2 p-1.5 rounded-md transition ${
                  listening
                    ? 'bg-[#FEE2E2] text-[#991B1B]'
                    : 'text-[#6B6B66] hover:text-[#18181B] hover:bg-[#FAF9F6]'
                }`}
              >
                {listening ? (
                  <span className="relative flex items-center justify-center">
                    <span className="animate-ping absolute inline-flex h-4 w-4 rounded-full bg-[#991B1B]/40" />
                    <MicOff className="w-4 h-4 relative" />
                  </span>
                ) : (
                  <Mic className="w-4 h-4" />
                )}
              </button>
            )}
          </div>

          <button
            type="submit"
            disabled={sending || !input.trim()}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg bg-[#14532D] hover:bg-[#166534] disabled:opacity-45 text-[#FFFFFF] text-[13px] font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D]"
          >
            <ArrowUp className="w-4 h-4" />
            {sending ? 'Working' : 'Ask'}
          </button>
        </form>
      </div>
    </section>
  )
}
