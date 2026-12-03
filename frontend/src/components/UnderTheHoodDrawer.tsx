import React, { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Calendar, CreditCard, Inbox, X } from 'lucide-react'
import {
  ActionLogItem,
  AppMode,
  HoodTab,
  MemoryResponse,
  SkillItem,
  WorkspaceData,
} from '../types'
import { MarkdownCard } from './MarkdownCard'

interface UnderTheHoodDrawerProps {
  open: boolean
  activeTab: HoodTab
  appMode: AppMode
  memoryData: MemoryResponse | null
  memorySearch: string
  skills: SkillItem[]
  actions: ActionLogItem[]
  workspace: WorkspaceData | null
  onClose: () => void
  onTabChange: (tab: HoodTab) => void
  onMemorySearchChange: (q: string) => void
  onExecuteMemorySearch: (q: string) => void
  onUpdateSafetyLimits: (maxPaymentInr: number, requireEmailApproval: boolean) => Promise<void>
}

export function UnderTheHoodDrawer({
  open,
  activeTab,
  appMode,
  memoryData,
  memorySearch,
  skills,
  actions,
  workspace,
  onClose,
  onTabChange,
  onMemorySearchChange,
  onExecuteMemorySearch,
  onUpdateSafetyLimits,
}: UnderTheHoodDrawerProps) {
  const [showRawProfile, setShowRawProfile] = useState(false)
  const [selectedSkillName, setSelectedSkillName] = useState<string | null>(null)
  const [expandedAuditId, setExpandedAuditId] = useState<number | null>(null)
  const [maxPaymentInput, setMaxPaymentInput] = useState('5000')
  const [requireEmailApproval, setRequireEmailApproval] = useState(true)
  const [savingLimits, setSavingLimits] = useState(false)

  useEffect(() => {
    const limits = memoryData?.frozen_snapshot?.safety_limits
    if (limits) {
      setMaxPaymentInput(String(limits.max_single_payment_inr))
      setRequireEmailApproval(limits.require_explicit_approval_for_external_emails)
    }
  }, [memoryData?.frozen_snapshot?.safety_limits])

  useEffect(() => {
    if (!open) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, onClose])

  const activeSkill =
    skills.find((s) => s.name === selectedSkillName) || skills[0] || null

  const auditStatusBadge = (status: ActionLogItem['status']) => {
    switch (status) {
      case 'PENDING_APPROVAL':
        return 'bg-[#FEF3C7] text-[#B45309] border-[#FDE68A]'
      case 'EXECUTED':
      case 'APPROVED':
        return 'bg-[#ECFDF5] text-[#14532D] border-[#BBF7D0]'
      case 'REJECTED':
        return 'bg-[#FEE2E2] text-[#991B1B] border-[#FECACA]'
      case 'DRAFTED':
        return 'bg-[#F4F3EE] text-[#52525B] border-[#E6E4DD]'
    }
  }

  return (
    <AnimatePresence>
      {open && (
        <>
          {/* Subtle Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 z-40 bg-[#18181B]/15"
          />

          {/* Slide-Over Inspector Drawer */}
          <motion.aside
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ type: 'spring', stiffness: 360, damping: 36 }}
            aria-label="Under the Hood Inspector"
            className="fixed inset-y-0 right-0 z-50 w-full sm:w-[500px] lg:w-[600px] bg-[#FFFFFF] border-l border-[#E6E4DD] flex flex-col shadow-xl"
          >
            {/* Header */}
            <div className="px-5 py-3.5 border-b border-[#E6E4DD] flex items-center justify-between gap-2">
              <div>
                <h2 className="text-[14px] font-semibold text-[#18181B]">
                  Under the Hood
                </h2>
                <p className="text-[11px] text-[#6B6B66]">
                  Architecture inspector: Frozen USER.md, self-learned SKILL.md, SQLite FTS5 &amp; Audit Log
                </p>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close Under the Hood Drawer"
                className="p-1.5 rounded-md text-[#6B6B66] hover:text-[#18181B] hover:bg-[#FAF9F6] transition"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Tabs */}
            <div className="px-5 pt-2 border-b border-[#E6E4DD] flex items-center gap-1 overflow-x-auto text-[12px]">
              <button
                type="button"
                onClick={() => onTabChange('profile')}
                className={`px-3 py-2 font-medium border-b-2 whitespace-nowrap transition ${
                  activeTab === 'profile'
                    ? 'border-[#14532D] text-[#18181B]'
                    : 'border-transparent text-[#6B6B66] hover:text-[#18181B]'
                }`}
              >
                Your Profile (USER.md)
              </button>
              <button
                type="button"
                onClick={() => onTabChange('skills')}
                className={`px-3 py-2 font-medium border-b-2 whitespace-nowrap inline-flex items-center gap-1.5 transition ${
                  activeTab === 'skills'
                    ? 'border-[#14532D] text-[#18181B]'
                    : 'border-transparent text-[#6B6B66] hover:text-[#18181B]'
                }`}
              >
                <span>Learned Routines</span>
                <span className="font-mono text-[10px] px-1.5 py-0.2 rounded bg-[#F4F3EE] text-[#6B6B66] tabular-nums">
                  {skills.length}
                </span>
              </button>
              <button
                type="button"
                onClick={() => onTabChange('audit')}
                className={`px-3 py-2 font-medium border-b-2 whitespace-nowrap inline-flex items-center gap-1.5 transition ${
                  activeTab === 'audit'
                    ? 'border-[#14532D] text-[#18181B]'
                    : 'border-transparent text-[#6B6B66] hover:text-[#18181B]'
                }`}
              >
                <span>Audit Trail &amp; FTS5</span>
                <span className="font-mono text-[10px] px-1.5 py-0.2 rounded bg-[#F4F3EE] text-[#6B6B66] tabular-nums">
                  {actions.length}
                </span>
              </button>
              <button
                type="button"
                onClick={() => onTabChange('context')}
                className={`px-3 py-2 font-medium border-b-2 whitespace-nowrap transition ${
                  activeTab === 'context'
                    ? 'border-[#14532D] text-[#18181B]'
                    : 'border-transparent text-[#6B6B66] hover:text-[#18181B]'
                }`}
              >
                Inbox &amp; Calendar
              </button>
            </div>

            {/* Body */}
            <div className="flex-1 overflow-y-auto p-5 space-y-4">
              {/* TAB 1: Profile & Safety Limits */}
              {activeTab === 'profile' && (
                <div className="space-y-4">
                  {/* Configurable Safety Limits */}
                  <div className="rounded-lg border border-[#E6E4DD] bg-[#FFFFFF] p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <h3 className="text-[12px] font-semibold uppercase tracking-wider text-[#18181B]">
                        Configurable Safety Limits
                      </h3>
                      <span className="font-mono text-[10px] text-[#6B6B66]">
                        USER.md policy
                      </span>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-end">
                      <label className="space-y-1 block">
                        <span className="text-[11px] font-medium text-[#6B6B66] block">
                          Max Single Payment (INR)
                        </span>
                        <input
                          type="number"
                          min={1}
                          value={maxPaymentInput}
                          onChange={(e) => setMaxPaymentInput(e.target.value)}
                          className="w-full font-mono tabular-nums bg-[#FAF9F6] border border-[#E6E4DD] rounded-md px-2.5 py-1.5 text-[12.5px] text-[#18181B] focus:outline-none focus:border-[#14532D]"
                        />
                      </label>

                      <label className="flex items-center gap-2 py-1.5 text-[12px] text-[#18181B] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={requireEmailApproval}
                          onChange={(e) => setRequireEmailApproval(e.target.checked)}
                          className="accent-[#14532D] w-4 h-4"
                        />
                        <span>Require approval for external emails</span>
                      </label>
                    </div>

                    <div className="flex justify-end">
                      <button
                        type="button"
                        disabled={savingLimits}
                        onClick={async () => {
                          const parsed = Number(maxPaymentInput)
                          if (Number.isNaN(parsed) || parsed <= 0) return
                          setSavingLimits(true)
                          try {
                            await onUpdateSafetyLimits(parsed, requireEmailApproval)
                          } finally {
                            setSavingLimits(false)
                          }
                        }}
                        className="px-3 py-1.5 rounded-md bg-[#14532D] hover:bg-[#166534] text-[#FFFFFF] text-[11.5px] font-medium disabled:opacity-50 transition"
                      >
                        {savingLimits ? 'Saving...' : 'Save Safety Limits'}
                      </button>
                    </div>
                  </div>

                  <div className="flex items-center justify-between">
                    <span className="font-mono text-[11px] text-[#6B6B66] tabular-nums">
                      Frozen Snapshot · hash:{memoryData?.frozen_snapshot?.raw_hash || '—'}
                    </span>
                    <button
                      type="button"
                      onClick={() => setShowRawProfile((prev) => !prev)}
                      className="font-mono text-[11px] px-2.5 py-1 rounded border border-[#E6E4DD] bg-[#FAF9F6] hover:border-[#18181B] text-[#18181B]"
                    >
                      {showRawProfile ? 'Rendered View' : 'Raw Markdown'}
                    </button>
                  </div>

                  <div className="rounded-lg border border-[#E6E4DD] bg-[#FAF9F6] p-4">
                    {showRawProfile ? (
                      <pre className="font-mono text-[12px] text-[#18181B] whitespace-pre-wrap leading-relaxed">
                        {memoryData?.user_profile || ''}
                      </pre>
                    ) : memoryData?.user_profile ? (
                      <MarkdownCard markdown={memoryData.user_profile} stripFrontmatter={false} />
                    ) : (
                      <p className="text-[12px] text-[#6B6B66]">Loading USER.md...</p>
                    )}
                  </div>
                </div>
              )}

              {/* TAB 2: Learned Routines (SKILL.md) */}
              {activeTab === 'skills' && (
                <div className="space-y-3">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {skills.map((skill) => {
                      const isSelected = activeSkill?.name === skill.name
                      return (
                        <button
                          key={skill.name}
                          type="button"
                          onClick={() => setSelectedSkillName(skill.name)}
                          className={`text-left rounded-lg border p-3 transition ${
                            isSelected
                              ? 'border-[#14532D] bg-[#FAF9F6]'
                              : 'border-[#E6E4DD] bg-[#FFFFFF] hover:bg-[#FAF9F6]'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2 min-w-0">
                            <span className="font-mono text-[12px] font-medium text-[#18181B] truncate min-w-0">
                              {skill.name}.md
                            </span>
                            {skill.is_newly_learned ? (
                              <span className="inline-flex items-center gap-1 text-[10px] font-medium px-1.5 py-0.5 rounded bg-[#ECFDF5] text-[#14532D] border border-[#BBF7D0] shrink-0">
                                <span className="w-1.5 h-1.5 rounded-full bg-[#14532D] animate-pulse" />
                                New
                              </span>
                            ) : (
                              <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-[#F4F3EE] text-[#6B6B66] border border-[#E6E4DD] shrink-0">
                                Starter
                              </span>
                            )}
                          </div>
                          <p className="text-[11px] text-[#6B6B66] mt-1 line-clamp-2">
                            {skill.trigger_pattern}
                          </p>
                        </button>
                      )
                    })}
                  </div>

                  {activeSkill && (
                    <div className="rounded-lg border border-[#E6E4DD] bg-[#FAF9F6] p-4 space-y-2">
                      <div className="flex items-center justify-between border-b border-[#E6E4DD] pb-1.5">
                        <span className="font-mono text-[11px] text-[#6B6B66]">
                          {activeSkill.path}
                        </span>
                        {activeSkill.is_newly_learned && (
                          <span className="text-[10px] font-medium px-2 py-0.5 rounded bg-[#ECFDF5] text-[#14532D] border border-[#BBF7D0]">
                            Auto-Learned Routine
                          </span>
                        )}
                      </div>
                      <MarkdownCard markdown={activeSkill.content} stripFrontmatter={true} />
                    </div>
                  )}
                </div>
              )}

              {/* TAB 3: Security & Audit Trail + FTS5 Memory Search */}
              {activeTab === 'audit' && (
                <div className="space-y-5">
                  {/* SQLite Action Log */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <h3 className="text-[12px] font-semibold uppercase tracking-wider text-[#6B6B66]">
                        SQLite ACTION_LOG Audit Trail
                      </h3>
                      <span className="font-mono text-[11px] text-[#6B6B66] tabular-nums">
                        {actions.length} entries
                      </span>
                    </div>

                    <div className="border border-[#E6E4DD] rounded-lg overflow-hidden">
                      {actions.length === 0 ? (
                        <div className="p-5 text-center text-[12px] text-[#6B6B66] bg-[#FAF9F6]">
                          No actions recorded yet.
                        </div>
                      ) : (
                        <div className="overflow-x-auto">
                          <table className="w-full text-left border-collapse">
                            <thead>
                              <tr className="bg-[#FAF9F6] border-b border-[#E6E4DD] text-[10px] font-semibold uppercase tracking-wider text-[#6B6B66]">
                                <th className="py-2 px-2.5">Time</th>
                                <th className="py-2 px-2.5">Action</th>
                                <th className="py-2 px-2.5">Key</th>
                                <th className="py-2 px-2.5 text-right">Status</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-[#F0EFE9] text-[11.5px]">
                              {actions.map((row) => {
                                const isExpanded = expandedAuditId === row.id
                                return (
                                  <React.Fragment key={row.id}>
                                    <tr
                                      onClick={() =>
                                        setExpandedAuditId(isExpanded ? null : row.id)
                                      }
                                      className="hover:bg-[#FAF9F6] cursor-pointer transition"
                                    >
                                      <td className="py-2 px-2.5 font-mono text-[10.5px] text-[#6B6B66] tabular-nums whitespace-nowrap">
                                        {new Date(row.timestamp).toLocaleTimeString([], {
                                          hour: '2-digit',
                                          minute: '2-digit',
                                          second: '2-digit',
                                        })}
                                      </td>
                                      <td className="py-2 px-2.5 text-[#18181B] whitespace-nowrap">
                                        <span className="font-mono text-[10.5px] text-[#6B6B66] mr-1 tabular-nums">
                                          #{row.id}
                                        </span>
                                        {row.action_type}
                                      </td>
                                      <td className="py-2 px-2.5 font-mono text-[10.5px] text-[#6B6B66] max-w-[140px] truncate">
                                        {row.idempotency_key}
                                      </td>
                                      <td className="py-2 px-2.5 text-right whitespace-nowrap">
                                        <span
                                          className={`inline-block font-mono text-[9.5px] font-medium px-1.5 py-0.5 rounded border ${auditStatusBadge(
                                            row.status,
                                          )}`}
                                        >
                                          {row.status}
                                        </span>
                                      </td>
                                    </tr>
                                    {isExpanded && (
                                      <tr className="bg-[#FAF9F6]">
                                        <td colSpan={4} className="p-2.5 border-t border-[#E6E4DD]">
                                          <pre className="font-mono text-[10.5px] text-[#18181B] overflow-x-auto">
                                            {JSON.stringify(row.payload, null, 2)}
                                          </pre>
                                        </td>
                                      </tr>
                                    )}
                                  </React.Fragment>
                                )
                              })}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* SQLite FTS5 Memory Search */}
                  <div className="space-y-2.5">
                    <h3 className="text-[12px] font-semibold uppercase tracking-wider text-[#6B6B66]">
                      SQLite FTS5 Memory Recall
                    </h3>
                    <form
                      onSubmit={(e) => {
                        e.preventDefault()
                        onExecuteMemorySearch(memorySearch)
                      }}
                      className="flex gap-2"
                    >
                      <input
                        type="text"
                        value={memorySearch}
                        onChange={(e) => onMemorySearchChange(e.target.value)}
                        placeholder="Search stored facts (e.g., Horizon, BESCOM, clinic)..."
                        className="flex-1 bg-[#FFFFFF] border border-[#E6E4DD] rounded-md px-3 py-1.5 text-[12px] text-[#18181B] placeholder:text-[#6B6B66] focus:outline-none focus:border-[#14532D]"
                      />
                      <button
                        type="submit"
                        className="px-3 py-1.5 rounded-md border border-[#E6E4DD] bg-[#FAF9F6] hover:bg-[#F4F3EE] text-[12px] font-medium text-[#18181B]"
                      >
                        Search
                      </button>
                    </form>

                    <div className="space-y-2">
                      {memoryData?.items.map((mem) => (
                        <div
                          key={mem.id}
                          className="rounded-md border border-[#E6E4DD] bg-[#FAF9F6] p-2.5 space-y-1"
                        >
                          <div className="flex items-center justify-between font-mono text-[10px] text-[#6B6B66]">
                            <span className="uppercase text-[#14532D]">{mem.category}</span>
                            <span>{mem.source}</span>
                          </div>
                          <p className="text-[12px] text-[#18181B] leading-snug">{mem.content}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {/* TAB 4: Live / Sandbox Inbox & Calendar Data */}
              {activeTab === 'context' && (
                <div className="space-y-5">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-medium text-[#6B6B66]">
                      Current Source
                    </span>
                    <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-[#FAF9F6] border border-[#E6E4DD] text-[#18181B]">
                      {appMode === 'live' ? 'LIVE APPS (COMPOSIO)' : 'SAMPLE SANDBOX'}
                    </span>
                  </div>

                  {/* Inbox */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#6B6B66]">
                      <span className="flex items-center gap-1.5">
                        <Inbox className="w-3.5 h-3.5" /> Inbox
                      </span>
                      <span className="font-mono tabular-nums">{workspace?.inbox.length ?? 0}</span>
                    </div>
                    {workspace?.inbox.length === 0 ? (
                      <p className="text-[12px] text-[#6B6B66]">
                        No inbox emails loaded for this mode.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {workspace?.inbox.map((mail) => (
                          <div
                            key={mail.id}
                            className="rounded-md border border-[#E6E4DD] bg-[#FAF9F6] p-2.5 space-y-1"
                          >
                            <p className="text-[12px] font-medium text-[#18181B]">
                              {mail.subject}
                            </p>
                            <p className="font-mono text-[10px] text-[#6B6B66] truncate">
                              {mail.sender}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Bills */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#6B6B66]">
                      <span className="flex items-center gap-1.5">
                        <CreditCard className="w-3.5 h-3.5" /> Upcoming Bills
                      </span>
                      <span className="font-mono tabular-nums">{workspace?.bills.length ?? 0}</span>
                    </div>
                    <div className="divide-y divide-[#E6E4DD] border border-[#E6E4DD] rounded-md bg-[#FFFFFF]">
                      {workspace?.bills.map((bill) => (
                        <div
                          key={bill.id}
                          className="px-3 py-2 flex items-center justify-between gap-2 text-[12px]"
                        >
                          <div>
                            <p className="font-medium text-[#18181B]">{bill.vendor}</p>
                            <p className="font-mono text-[10px] text-[#6B6B66] tabular-nums">
                              Due {bill.due_date} · {bill.status}
                            </p>
                          </div>
                          <span className="font-mono text-[12px] font-medium text-[#18181B] tabular-nums">
                            {bill.currency}{' '}
                            {bill.amount.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Calendar */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#6B6B66]">
                      <span className="flex items-center gap-1.5">
                        <Calendar className="w-3.5 h-3.5" /> Calendar
                      </span>
                      <span className="font-mono tabular-nums">
                        {workspace?.calendar.length ?? 0}
                      </span>
                    </div>
                    {workspace?.calendar.length === 0 ? (
                      <p className="text-[12px] text-[#6B6B66]">
                        No calendar events loaded for this mode.
                      </p>
                    ) : (
                      <div className="space-y-1.5">
                        {workspace?.calendar.map((evt) => (
                          <div
                            key={evt.id}
                            className="rounded-md border border-[#E6E4DD] bg-[#FAF9F6] px-3 py-2 space-y-0.5"
                          >
                            <p className="text-[12px] font-medium text-[#18181B]">{evt.title}</p>
                            <p className="font-mono text-[10px] text-[#6B6B66] tabular-nums">
                              {evt.start.slice(0, 16).replace('T', ' ')} · {evt.location}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  )
}
