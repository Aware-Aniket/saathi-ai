import { Calendar, CreditCard, Inbox, PanelRightClose } from 'lucide-react'
import { WorkspaceData } from '../types'

interface ContextDrawerProps {
  open: boolean
  workspace: WorkspaceData | null
  appMode?: 'live' | 'sandbox'
  demoSeeded: boolean
  errandTriggered: boolean
  actionApproved: boolean
  onClose: () => void
}

export function ContextDrawer({
  open,
  workspace,
  appMode = 'sandbox',
  demoSeeded,
  errandTriggered,
  actionApproved,
  onClose,
}: ContextDrawerProps) {
  if (!open) return null

  return (
    <aside className="w-full lg:w-72 xl:w-80 shrink-0 bg-[#FFFFFF] border border-[#E6E4DD] rounded-lg flex flex-col lg:h-[calc(100vh-112px)] shadow-[0_1px_2px_rgba(24,24,27,0.04)]">
      <div className="px-4 py-3 border-b border-[#E6E4DD] flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-[13px] font-semibold text-[#18181B]">Life Context</span>
          <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[#FAF9F6] border border-[#E6E4DD] text-[#6B6B66]">
            {appMode === 'live' ? 'LIVE' : 'SANDBOX'}
          </span>
        </div>
        <button
          type="button"
          onClick={onClose}
          title="Collapse Drawer"
          className="p-1 rounded text-[#6B6B66] hover:text-[#18181B] hover:bg-[#FAF9F6] transition focus-visible:outline-2 focus-visible:outline-[#14532D]"
        >
          <PanelRightClose className="w-4 h-4" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-5">
        {/* Walkthrough Checklist */}
        <div className="rounded-md border border-[#E6E4DD] bg-[#FAF9F6] p-3 space-y-2">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-[#6B6B66]">
            Demo Walkthrough
          </p>
          <ul className="space-y-1.5 text-[12px]">
            <li className="flex items-center justify-between">
              <span className={demoSeeded ? 'text-[#18181B] font-medium' : 'text-[#6B6B66]'}>
                1. Load Sample Life
              </span>
              <span
                className={`font-mono text-[10px] ${
                  demoSeeded ? 'text-[#14532D]' : 'text-[#6B6B66]'
                }`}
              >
                {demoSeeded ? 'DONE' : 'NEXT'}
              </span>
            </li>
            <li className="flex items-center justify-between">
              <span className={errandTriggered ? 'text-[#18181B] font-medium' : 'text-[#6B6B66]'}>
                2. Trigger Errand + Olostep
              </span>
              <span
                className={`font-mono text-[10px] ${
                  errandTriggered ? 'text-[#14532D]' : 'text-[#6B6B66]'
                }`}
              >
                {errandTriggered ? 'DONE' : 'WAIT'}
              </span>
            </li>
            <li className="flex items-center justify-between">
              <span className={actionApproved ? 'text-[#18181B] font-medium' : 'text-[#6B6B66]'}>
                3. Approve Tier 2 Action
              </span>
              <span
                className={`font-mono text-[10px] ${
                  actionApproved ? 'text-[#14532D]' : 'text-[#6B6B66]'
                }`}
              >
                {actionApproved ? 'DONE' : 'WAIT'}
              </span>
            </li>
          </ul>
        </div>

        {/* Inbox Snapshot */}
        <div className="space-y-2">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#6B6B66]">
            <span className="flex items-center gap-1.5">
              <Inbox className="w-3.5 h-3.5" /> Inbox
            </span>
            <span className="font-mono tabular-nums">{workspace?.inbox.length ?? 0}</span>
          </div>
          <div className="space-y-2">
            {workspace?.inbox.map((mail) => (
              <div
                key={mail.id}
                className="rounded border border-[#E6E4DD] bg-[#FAF9F6]/60 p-2.5 space-y-1"
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="text-[12px] font-medium text-[#18181B] leading-snug">
                    {mail.subject}
                  </p>
                  {mail.urgency === 'high' && (
                    <span className="font-mono text-[10px] px-1.5 py-0.2 rounded bg-[#FEF3C7] text-[#B45309] border border-[#FDE68A] shrink-0">
                      HIGH
                    </span>
                  )}
                </div>
                <p className="font-mono text-[10px] text-[#6B6B66] truncate">{mail.sender}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Upcoming Bills */}
        <div className="space-y-2">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#6B6B66]">
            <span className="flex items-center gap-1.5">
              <CreditCard className="w-3.5 h-3.5" /> Bills
            </span>
            <span className="font-mono tabular-nums">{workspace?.bills.length ?? 0}</span>
          </div>
          <div className="divide-y divide-[#E6E4DD] border border-[#E6E4DD] rounded bg-[#FFFFFF]">
            {workspace?.bills.map((bill) => (
              <div key={bill.id} className="px-3 py-2 flex items-center justify-between gap-2 text-[12px]">
                <div className="min-w-0">
                  <p className="font-medium text-[#18181B] truncate">{bill.vendor}</p>
                  <p className="font-mono text-[10px] text-[#6B6B66] tabular-nums">
                    Due {bill.due_date} · {bill.status}
                  </p>
                </div>
                <span className="font-mono text-[12px] font-medium text-[#18181B] tabular-nums shrink-0">
                  {bill.currency} {bill.amount.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Calendar Snapshot */}
        <div className="space-y-2">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#6B6B66]">
            <span className="flex items-center gap-1.5">
              <Calendar className="w-3.5 h-3.5" /> Calendar
            </span>
            <span className="font-mono tabular-nums">{workspace?.calendar.length ?? 0}</span>
          </div>
          <div className="space-y-1.5">
            {workspace?.calendar.map((evt) => (
              <div
                key={evt.id}
                className="rounded border border-[#E6E4DD] bg-[#FFFFFF] px-3 py-2 space-y-0.5"
              >
                <p className="text-[12px] font-medium text-[#18181B] leading-snug">{evt.title}</p>
                <p className="font-mono text-[10px] text-[#6B6B66] tabular-nums">
                  {evt.start.slice(0, 16).replace('T', ' ')} · {evt.location}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </aside>
  )
}
