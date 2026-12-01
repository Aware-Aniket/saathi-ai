import { useState } from 'react'
import { Check, Lock, ShieldCheck, Unlock, X } from 'lucide-react'
import { ActionLogItem } from '../types'

interface ApprovalDeskProps {
  actions: ActionLogItem[]
  busyActionId: number | null
  onActionDecision: (id: number, decision: 'approve' | 'reject' | 'submit') => void
}

export function ApprovalDesk({
  actions,
  busyActionId,
  onActionDecision,
}: ApprovalDeskProps) {
  const [viewModeByCard, setViewModeByCard] = useState<Record<number, 'split' | 'masked' | 'unmasked'>>({})

  const queueItems = actions.filter(
    (a) => a.status === 'PENDING_APPROVAL' || a.status === 'DRAFTED',
  )
  const pendingCount = actions.filter((a) => a.status === 'PENDING_APPROVAL').length
  const draftedCount = actions.filter((a) => a.status === 'DRAFTED').length

  const cycleViewMode = (id: number) => {
    setViewModeByCard((prev) => {
      const current = prev[id] || 'split'
      const next = current === 'split' ? 'masked' : current === 'masked' ? 'unmasked' : 'split'
      return { ...prev, [id]: next }
    })
  }

  return (
    <section className="bg-[#FFFFFF] border border-[#E6E4DD] rounded-lg flex flex-col shadow-[0_1px_2px_rgba(24,24,27,0.04)]">
      {/* Header */}
      <div className="px-5 py-3 border-b border-[#E6E4DD] flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-[#14532D]" />
          <h2 className="text-[13px] font-semibold tracking-tight text-[#18181B]">
            Human-in-the-Loop Approval Queue
          </h2>
        </div>

        <div className="flex items-center gap-2 text-[11px] tabular-nums">
          <span className="px-2 py-0.5 rounded bg-[#FEF3C7] text-[#B45309] border border-[#FDE68A] font-medium">
            {pendingCount} Pending Sign-Off
          </span>
          <span className="px-2 py-0.5 rounded bg-[#F4F3EE] text-[#6B6B66] border border-[#E6E4DD] font-medium">
            {draftedCount} Drafted
          </span>
        </div>
      </div>

      {/* Queue Body */}
      <div className="p-4 space-y-3 max-h-[340px] overflow-y-auto">
        {queueItems.length === 0 ? (
          <div className="rounded-md border border-dashed border-[#E6E4DD] bg-[#FAF9F6] px-4 py-6 text-center">
            <p className="text-[13px] font-medium text-[#18181B]">All queues clear</p>
            <p className="text-[12px] text-[#6B6B66] mt-1">
              Tier 1 drafts and Tier 2 actions (<code className="text-[11px]">PENDING_APPROVAL</code>) will appear here before any external execution.
            </p>
          </div>
        ) : (
          queueItems.map((item) => {
            const isPending = item.status === 'PENDING_APPROVAL'
            const viewMode = viewModeByCard[item.id] || 'split'
            const title =
              (item.payload?.title as string | undefined) ||
              `${item.action_type.replace(/_/g, ' ')} (#${item.id})`

            return (
              <div
                key={item.id}
                className="rounded-md border border-[#E6E4DD] bg-[#FAF9F6]/50 p-3.5 space-y-3"
              >
                {/* Card Header */}
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="text-[13px] font-semibold text-[#18181B]">{title}</h3>
                      <span className="font-mono text-[11px] text-[#6B6B66] tabular-nums">
                        #{item.id}
                      </span>
                    </div>
                    <p className="text-[11px] text-[#6B6B66] font-mono">
                      {item.agent_name} · {item.action_type} · key:{item.idempotency_key}
                    </p>
                  </div>

                  <div className="flex items-center gap-1.5 shrink-0">
                    <span
                      className={`text-[11px] font-medium px-2 py-0.5 rounded border ${
                        isPending
                          ? 'bg-[#FEF3C7] text-[#B45309] border-[#FDE68A]'
                          : 'bg-[#F4F3EE] text-[#52525B] border-[#E6E4DD]'
                      }`}
                    >
                      {isPending ? 'Tier 2 · Requires Sign-Off' : 'Tier 1 · Draft Saved'}
                    </span>
                  </div>
                </div>

                {/* PII-Masked vs Execution Payload Comparison */}
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-[#6B6B66] font-medium">Payload Inspection</span>
                    <button
                      type="button"
                      onClick={() => cycleViewMode(item.id)}
                      className="font-mono text-[10px] px-2 py-0.5 rounded border border-[#E6E4DD] bg-[#FFFFFF] text-[#18181B] hover:border-[#18181B] transition focus-visible:outline-2 focus-visible:outline-[#14532D]"
                    >
                      View: {viewMode === 'split' ? 'Side-by-Side' : viewMode === 'masked' ? 'Masked Only' : 'Execution Only'}
                    </button>
                  </div>

                  <div
                    className={`grid gap-2 ${
                      viewMode === 'split' ? 'grid-cols-1 md:grid-cols-2' : 'grid-cols-1'
                    }`}
                  >
                    {(viewMode === 'split' || viewMode === 'masked') && (
                      <div className="rounded border border-[#E6E4DD] bg-[#FFFFFF] p-2.5">
                        <div className="flex items-center gap-1.5 text-[10px] font-mono uppercase tracking-wider text-[#6B6B66] mb-1.5">
                          <Lock className="w-3 h-3" />
                          <span>PII-Masked (Vault Stored)</span>
                        </div>
                        <pre className="font-mono text-[11px] text-[#18181B] overflow-x-auto leading-relaxed">
                          {JSON.stringify(item.payload, null, 2)}
                        </pre>
                      </div>
                    )}

                    {(viewMode === 'split' || viewMode === 'unmasked') && (
                      <div className="rounded border border-[#E6E4DD] bg-[#FFFFFF] p-2.5">
                        <div className="flex items-center gap-1.5 text-[10px] font-mono uppercase tracking-wider text-[#14532D] mb-1.5">
                          <Unlock className="w-3 h-3" />
                          <span>Execution Payload (Local Unmask)</span>
                        </div>
                        <pre className="font-mono text-[11px] text-[#18181B] overflow-x-auto leading-relaxed">
                          {JSON.stringify(item.unmasked_preview ?? item.payload, null, 2)}
                        </pre>
                      </div>
                    )}
                  </div>
                </div>

                {/* Action Buttons */}
                <div className="flex items-center justify-end gap-2 pt-0.5">
                  {isPending ? (
                    <>
                      <button
                        type="button"
                        disabled={busyActionId === item.id}
                        onClick={() => onActionDecision(item.id, 'reject')}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#FEE2E2] hover:bg-[#FECACA] text-[#991B1B] border border-[#FECACA] text-[12px] font-medium disabled:opacity-50 transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#991B1B]"
                      >
                        <X className="w-3.5 h-3.5" />
                        Reject
                      </button>
                      <button
                        type="button"
                        disabled={busyActionId === item.id}
                        onClick={() => onActionDecision(item.id, 'approve')}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#14532D] hover:bg-[#166534] text-[#FFFFFF] text-[12px] font-medium disabled:opacity-50 transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D]"
                      >
                        <Check className="w-3.5 h-3.5" />
                        Approve &amp; Execute
                      </button>
                    </>
                  ) : (
                    <>
                      <button
                        type="button"
                        disabled={busyActionId === item.id}
                        onClick={() => onActionDecision(item.id, 'reject')}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#FEE2E2] hover:bg-[#FECACA] text-[#991B1B] border border-[#FECACA] text-[12px] font-medium disabled:opacity-50 transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#991B1B]"
                      >
                        Discard
                      </button>
                      <button
                        type="button"
                        disabled={busyActionId === item.id}
                        onClick={() => onActionDecision(item.id, 'submit')}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#FFFFFF] hover:bg-[#F4F3EE] text-[#14532D] border border-[#14532D]/40 text-[12px] font-medium disabled:opacity-50 transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#14532D]"
                      >
                        Queue for Approval
                      </button>
                    </>
                  )}
                </div>
              </div>
            )
          })
        )}
      </div>
    </section>
  )
}
