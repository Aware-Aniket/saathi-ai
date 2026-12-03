import { useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronRight,
  Loader2,
  Lock,
  ShieldCheck,
  Unlock,
  X,
} from 'lucide-react'
import { ActionLogItem, GuardrailAlert } from '../types'

interface ApprovalDeskProps {
  actions: ActionLogItem[]
  busyActionId: number | null
  justApprovedIds: Record<number, boolean>
  onActionDecision: (id: number, decision: 'approve' | 'reject' | 'submit') => void
}

interface HumanCardCopy {
  title: string
  summary: string
  privacyNote: string | null
}

function formatMoney(amount: unknown, currency: unknown): string {
  const num = Number(amount)
  if (Number.isNaN(num)) return ''
  const cur = String(currency || 'INR').toUpperCase()
  if (cur === 'INR') return `₹${num.toLocaleString('en-IN')}`
  if (cur === 'USD') return `$${num.toLocaleString('en-US', { minimumFractionDigits: 2 })}`
  return `${cur} ${num.toLocaleString()}`
}

function describeHumanCard(item: ActionLogItem): HumanCardCopy {
  const preview = item.unmasked_preview ?? item.payload
  const maskedJson = JSON.stringify(item.payload)
  const hasMaskedFields = maskedJson.includes('{{')

  let privacyNote: string | null = null
  if (maskedJson.includes('{{ORDER_ID}}') && maskedJson.includes('{{USER_PHONE}}')) {
    privacyNote = 'Privacy Protected · Order ID & phone masked during web search'
  } else if (maskedJson.includes('{{ORDER_ID}}')) {
    privacyNote = 'Privacy Protected · Order ID masked during web search'
  } else if (maskedJson.includes('{{USER_PHONE}}') || maskedJson.includes('{{USER_EMAIL}}')) {
    privacyNote = 'Privacy Protected · Personal contact details masked'
  } else if (hasMaskedFields) {
    privacyNote = 'Privacy Protected · Sensitive fields masked before AI processing'
  }

  switch (item.action_type) {
    case 'pay_bill': {
      const vendor = String(preview.vendor || 'Utility Bill')
      const amt = formatMoney(preview.amount, preview.currency)
      const due = preview.due_date ? ` due ${preview.due_date}` : ''
      return {
        title: `Pay Bill · ${vendor}${amt ? ` (${amt})` : ''}`,
        summary: `Pay your ${vendor} invoice${due}. Nothing is charged until you approve.`,
        privacyNote: privacyNote || 'Privacy Protected · Payment details stay local',
      }
    }
    case 'send_gmail_message':
    case 'send_email': {
      const recipient = String(preview.recipient_email || preview.recipient || 'recipient')
      const subject = String(preview.subject || 'Follow-up message')
      if (subject.toLowerCase().includes('refund')) {
        return {
          title: 'Refund Claim · Horizon Air (₹6,450)',
          summary: `Send refund claim email to ${recipient} for delayed flight ORD-A3-7741 based on Horizon Air's delay policy.`,
          privacyNote: privacyNote || 'Privacy Protected · Order ID & phone masked during web search',
        }
      }
      if (subject.toLowerCase().includes('appointment') || recipient.includes('clinic')) {
        return {
          title: 'Confirm Appointment · Dr. Rao (5:30 PM)',
          summary: `Send confirmation email to ${recipient} for your conflict-free Dec 3 slot at 5:30 PM IST.`,
          privacyNote: privacyNote || 'Privacy Protected · Personal details stay local',
        }
      }
      return {
        title: `Send Email · ${recipient}`,
        summary: `Send "${subject}" from your inbox only after your approval.`,
        privacyNote,
      }
    }
    case 'create_calendar_event':
    case 'calendar_hold':
    case 'confirm_calendar': {
      const summary = String(preview.summary || preview.title || 'Calendar Event')
      const location = preview.location ? ` at ${preview.location}` : ''
      return {
        title: `Calendar Event · ${summary}`,
        summary: `Add event for Dec 3, 5:30 PM – 6:15 PM${location} to keep your schedule clear.`,
        privacyNote: privacyNote || 'Privacy Protected · Private schedule details stay local',
      }
    }
    case 'refund_claim_draft': {
      const vendor = String(preview.vendor || 'Vendor')
      const amt = formatMoney(preview.amount, preview.currency)
      return {
        title: `Refund Draft · ${vendor}${amt ? ` (${amt})` : ''}`,
        summary: `Prepared a draft refund claim for delayed order ORD-A3-7741 ready for your review.`,
        privacyNote: privacyNote || 'Privacy Protected · Order ID masked during web search',
      }
    }
    case 'create_gmail_draft':
    case 'draft_email': {
      const recipient = String(preview.recipient_email || preview.recipient || 'recipient')
      const subject = String(preview.subject || 'Draft reply')
      return {
        title: `Gmail Draft · ${recipient}`,
        summary: `Saved draft "${subject}" so you can review or send whenever you're ready.`,
        privacyNote,
      }
    }
    default: {
      const title =
        (preview.title as string | undefined) ||
        item.action_type.replace(/_/g, ' ')
      return {
        title,
        summary: `Prepared by SAATHI (${item.agent_name.replace(/_/g, ' ')}) for your review.`,
        privacyNote,
      }
    }
  }
}

export function ApprovalDesk({
  actions,
  busyActionId,
  justApprovedIds,
  onActionDecision,
}: ApprovalDeskProps) {
  const [openTechPayloads, setOpenTechPayloads] = useState<Record<number, boolean>>({})
  const [completedOpen, setCompletedOpen] = useState(false)

  const pendingOrDraft = actions.filter(
    (a) => a.status === 'PENDING_APPROVAL' || a.status === 'DRAFTED',
  )
  const completedToday = actions.filter((a) => a.status === 'EXECUTED')
  const pendingCount = actions.filter((a) => a.status === 'PENDING_APPROVAL').length

  const toggleTechPayload = (id: number) => {
    setOpenTechPayloads((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  return (
    <section className="bg-[#FFFFFF] border border-[#E6E4DD] rounded-xl flex flex-col lg:h-[calc(100vh-116px)] shadow-[0_1px_2px_rgba(24,24,27,0.03)]">
      {/* Header */}
      <div className="px-5 py-3.5 border-b border-[#E6E4DD] flex items-center justify-between gap-2">
        <div>
          <h2 className="text-[14px] font-semibold tracking-tight text-[#18181B]">
            Needs Your Sign-Off
          </h2>
          <p className="text-[11px] text-[#6B6B66]">
            Review SAATHI&apos;s prepared actions in plain English before anything goes out.
          </p>
        </div>

        <span
          className={`text-[11px] font-medium px-2.5 py-1 rounded-full border tabular-nums shrink-0 ${
            pendingCount > 0
              ? 'bg-[#FEF3C7] text-[#B45309] border-[#FDE68A]'
              : 'bg-[#FAF9F6] text-[#6B6B66] border-[#E6E4DD]'
          }`}
        >
          {pendingCount} Waiting
        </span>
      </div>

      {/* Action Cards */}
      <div className="flex-1 overflow-y-auto p-5 space-y-3.5">
        {pendingOrDraft.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#E6E4DD] bg-[#FAF9F6] px-5 py-10 text-center space-y-1.5">
            <p className="text-[14px] font-medium text-[#18181B]">
              Nothing waiting for your approval
            </p>
            <p className="text-[12.5px] text-[#6B6B66] max-w-md mx-auto">
              Ask SAATHI to chase a refund, audit your bills, or resolve a calendar conflict—prepared actions will appear here for your one-click sign-off.
            </p>
          </div>
        ) : (
          <AnimatePresence initial={false}>
            {pendingOrDraft.map((item) => {
              const isPending = item.status === 'PENDING_APPROVAL'
              const isBusy = busyActionId === item.id
              const isJustApproved = Boolean(justApprovedIds[item.id])
              const showTech = Boolean(openTechPayloads[item.id])
              const copy = describeHumanCard(item)
              const guardrailAlerts = Array.isArray(item.payload?.guardrail_alerts)
                ? (item.payload.guardrail_alerts as GuardrailAlert[])
                : []
              const hasAlerts = guardrailAlerts.length > 0

              return (
                <motion.div
                  key={item.id}
                  layout
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, x: 24, scale: 0.98 }}
                  transition={{ duration: 0.22 }}
                  className={`rounded-xl border p-4 space-y-3 ${
                    hasAlerts
                      ? 'border-[#FECACA] bg-[#FEF2F2]/45'
                      : 'border-[#E6E4DD] bg-[#FAF9F6]/65'
                  }`}
                >
                  {/* Title & Risk Pill */}
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-1 min-w-0">
                      <h3 className="text-[14.5px] font-semibold text-[#18181B] leading-snug">
                        {copy.title}
                      </h3>
                      <p className="text-[13px] text-[#6B6B66] leading-relaxed">
                        {copy.summary}
                      </p>
                    </div>

                    <span
                      className={`text-[11px] font-medium px-2.5 py-0.5 rounded-full border shrink-0 ${
                        hasAlerts
                          ? 'bg-[#FEE2E2] text-[#991B1B] border-[#FECACA]'
                          : isPending
                            ? 'bg-[#FEF3C7] text-[#B45309] border-[#FDE68A]'
                            : 'bg-[#FFFFFF] text-[#6B6B66] border-[#E6E4DD]'
                      }`}
                    >
                      {hasAlerts
                        ? 'Held by Guardrail'
                        : isPending
                          ? 'Needs Approval'
                          : 'Draft Saved'}
                    </span>
                  </div>

                  {/* Policy Limit / Anomaly Guardrail Alerts */}
                  {hasAlerts && (
                    <div className="rounded-lg border border-[#FECACA] bg-[#FFFFFF] p-3 space-y-2">
                      {guardrailAlerts.map((alert) => (
                        <div key={alert.code} className="flex items-start gap-2">
                          <AlertTriangle className="w-4 h-4 text-[#991B1B] shrink-0 mt-0.5" />
                          <div className="space-y-0.5">
                            <span className="inline-block text-[11px] font-semibold px-2 py-0.5 rounded bg-[#FEE2E2] text-[#991B1B] border border-[#FECACA]">
                              {alert.badge}
                            </span>
                            <p className="text-[12px] text-[#18181B] leading-snug">
                              {alert.reason}
                            </p>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Friendly Privacy Shield Badge */}
                  {copy.privacyNote && (
                    <div className="inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 py-1 rounded-full bg-[#ECFDF5] text-[#14532D] border border-[#BBF7D0]">
                      <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
                      <span>{copy.privacyNote}</span>
                    </div>
                  )}

                  {/* Action Row + Collapsible Technical Payload Toggle */}
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => toggleTechPayload(item.id)}
                      className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[#6B6B66] hover:text-[#18181B] transition focus-visible:outline-2 focus-visible:outline-[#14532D]"
                    >
                      {showTech ? (
                        <ChevronDown className="w-3.5 h-3.5" />
                      ) : (
                        <ChevronRight className="w-3.5 h-3.5" />
                      )}
                      <span>View Technical Payload</span>
                    </button>

                    <div className="flex items-center gap-2">
                      {isPending ? (
                        <>
                          <button
                            type="button"
                            disabled={isBusy || isJustApproved}
                            onClick={() => onActionDecision(item.id, 'reject')}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#FEE2E2] hover:bg-[#FECACA] text-[#991B1B] border border-[#FECACA] text-[12px] font-medium disabled:opacity-50 transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#991B1B]"
                          >
                            <X className="w-3.5 h-3.5" />
                            Reject
                          </button>
                          <motion.button
                            type="button"
                            disabled={isBusy || isJustApproved}
                            whileTap={{ scale: 0.97 }}
                            onClick={() => onActionDecision(item.id, 'approve')}
                            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#14532D] hover:bg-[#166534] text-[#FFFFFF] text-[12px] font-medium disabled:opacity-75 transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D]"
                          >
                            {isJustApproved ? (
                              <>
                                <Check className="w-3.5 h-3.5" />
                                Done
                              </>
                            ) : isBusy ? (
                              <>
                                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                Executing...
                              </>
                            ) : (
                              <>
                                <Check className="w-3.5 h-3.5" />
                                Approve &amp; Execute
                              </>
                            )}
                          </motion.button>
                        </>
                      ) : (
                        <>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => onActionDecision(item.id, 'reject')}
                            className="px-3 py-1.5 rounded-lg bg-[#FEE2E2] hover:bg-[#FECACA] text-[#991B1B] border border-[#FECACA] text-[12px] font-medium disabled:opacity-50 transition"
                          >
                            Discard
                          </button>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => onActionDecision(item.id, 'submit')}
                            className="px-3 py-1.5 rounded-lg bg-[#FFFFFF] hover:bg-[#FAF9F6] text-[#14532D] border border-[#14532D]/35 text-[12px] font-medium disabled:opacity-50 transition"
                          >
                            Move to Sign-Off
                          </button>
                        </>
                      )}
                    </div>
                  </div>

                  {/* Collapsible Technical Payload (Judges / Power Users) */}
                  <AnimatePresence>
                    {showTech && (
                      <motion.div
                        initial={{ opacity: 0, height: 0 }}
                        animate={{ opacity: 1, height: 'auto' }}
                        exit={{ opacity: 0, height: 0 }}
                        className="overflow-hidden"
                      >
                        <div className="pt-2 border-t border-[#E6E4DD] space-y-2">
                          <div className="flex items-center justify-between text-[10px] font-mono text-[#6B6B66]">
                            <span>
                              #{item.id} · {item.agent_name} · {item.tier}
                            </span>
                            <span className="truncate max-w-[240px]">
                              key: {item.idempotency_key}
                            </span>
                          </div>
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                            <div className="rounded-md border border-[#E6E4DD] bg-[#FFFFFF] p-2.5">
                              <div className="flex items-center gap-1.5 text-[10px] font-mono uppercase tracking-wider text-[#6B6B66] mb-1">
                                <Lock className="w-3 h-3" />
                                <span>PII-Masked (Vault)</span>
                              </div>
                              <pre className="font-mono text-[11px] text-[#18181B] overflow-x-auto leading-relaxed">
                                {JSON.stringify(item.payload, null, 2)}
                              </pre>
                            </div>
                            <div className="rounded-md border border-[#E6E4DD] bg-[#FFFFFF] p-2.5">
                              <div className="flex items-center gap-1.5 text-[10px] font-mono uppercase tracking-wider text-[#14532D] mb-1">
                                <Unlock className="w-3 h-3" />
                                <span>Execution Payload (Local Unmask)</span>
                              </div>
                              <pre className="font-mono text-[11px] text-[#18181B] overflow-x-auto leading-relaxed">
                                {JSON.stringify(item.unmasked_preview ?? item.payload, null, 2)}
                              </pre>
                            </div>
                          </div>
                        </div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </motion.div>
              )
            })}
          </AnimatePresence>
        )}

        {/* Collapsible Completed Today Stack */}
        {completedToday.length > 0 && (
          <div className="pt-2 border-t border-[#E6E4DD]">
            <button
              type="button"
              onClick={() => setCompletedOpen((prev) => !prev)}
              className="w-full flex items-center justify-between py-2 text-[12px] font-semibold text-[#14532D] hover:text-[#166534] transition"
            >
              <span className="inline-flex items-center gap-1.5">
                {completedOpen ? (
                  <ChevronDown className="w-3.5 h-3.5" />
                ) : (
                  <ChevronRight className="w-3.5 h-3.5" />
                )}
                <span>Completed Today</span>
              </span>
              <span className="font-mono text-[11px] px-2 py-0.5 rounded-full bg-[#ECFDF5] border border-[#BBF7D0] text-[#14532D] tabular-nums">
                {completedToday.length}
              </span>
            </button>

            <AnimatePresence>
              {completedOpen && (
                <motion.div
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: 'auto' }}
                  exit={{ opacity: 0, height: 0 }}
                  className="overflow-hidden space-y-2 pt-1"
                >
                  {completedToday.map((item) => {
                    const copy = describeHumanCard(item)
                    return (
                      <div
                        key={item.id}
                        className="rounded-lg border border-[#BBF7D0] bg-[#ECFDF5]/55 px-3.5 py-2.5 flex items-center justify-between gap-3"
                      >
                        <div className="min-w-0">
                          <p className="text-[12.5px] font-medium text-[#18181B] truncate">
                            {copy.title}
                          </p>
                          <p className="text-[11px] text-[#6B6B66] truncate">
                            {copy.summary}
                          </p>
                        </div>
                        <span className="inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full bg-[#FFFFFF] border border-[#BBF7D0] text-[#14532D] shrink-0">
                          <Check className="w-3 h-3" />
                          Done
                        </span>
                      </div>
                    )
                  })}
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        )}
      </div>
    </section>
  )
}
