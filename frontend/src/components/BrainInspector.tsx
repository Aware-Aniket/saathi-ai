import React, { useState } from 'react'
import { ActionLogItem, InspectorTab, MemoryResponse, SkillItem } from '../types'
import { MarkdownCard } from './MarkdownCard'

interface BrainInspectorProps {
  activeTab: InspectorTab
  onTabChange: (tab: InspectorTab) => void
  memoryData: MemoryResponse | null
  memorySearch: string
  onMemorySearchChange: (q: string) => void
  onExecuteMemorySearch: (q: string) => void
  skills: SkillItem[]
  actions: ActionLogItem[]
}

export function BrainInspector({
  activeTab,
  onTabChange,
  memoryData,
  memorySearch,
  onMemorySearchChange,
  onExecuteMemorySearch,
  skills,
  actions,
}: BrainInspectorProps) {
  const [selectedSkillName, setSelectedSkillName] = useState<string | null>(null)
  const [expandedAuditId, setExpandedAuditId] = useState<number | null>(null)

  const activeSkill =
    skills.find((s) => s.name === selectedSkillName) || skills[0] || null

  const auditStatusBadge = (status: ActionLogItem['status']) => {
    switch (status) {
      case 'PENDING_APPROVAL':
        return 'bg-[#FEF3C7] text-[#B45309] border-[#FDE68A]'
      case 'EXECUTED':
        return 'bg-[#ECFDF5] text-[#14532D] border-[#BBF7D0]'
      case 'APPROVED':
        return 'bg-[#ECFDF5] text-[#166534] border-[#BBF7D0]'
      case 'REJECTED':
        return 'bg-[#FEE2E2] text-[#991B1B] border-[#FECACA]'
      case 'DRAFTED':
        return 'bg-[#F4F3EE] text-[#52525B] border-[#E6E4DD]'
    }
  }

  return (
    <section className="bg-[#FFFFFF] border border-[#E6E4DD] rounded-lg flex flex-col flex-1 min-h-[320px] shadow-[0_1px_2px_rgba(24,24,27,0.04)]">
      {/* Tab Bar */}
      <div className="px-5 pt-2.5 border-b border-[#E6E4DD] flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => onTabChange('snapshot')}
            className={`px-3 py-2 text-[12px] font-medium border-b-2 transition focus-visible:outline-2 focus-visible:outline-[#14532D] ${
              activeTab === 'snapshot'
                ? 'border-[#14532D] text-[#18181B]'
                : 'border-transparent text-[#6B6B66] hover:text-[#18181B]'
            }`}
          >
            USER.md Snapshot
          </button>
          <button
            type="button"
            onClick={() => onTabChange('skills')}
            className={`px-3 py-2 text-[12px] font-medium border-b-2 transition inline-flex items-center gap-1.5 focus-visible:outline-2 focus-visible:outline-[#14532D] ${
              activeTab === 'skills'
                ? 'border-[#14532D] text-[#18181B]'
                : 'border-transparent text-[#6B6B66] hover:text-[#18181B]'
            }`}
          >
            <span>Learned Skills</span>
            <span className="font-mono text-[10px] px-1.5 py-0.2 rounded bg-[#F4F3EE] text-[#6B6B66] tabular-nums">
              {skills.length}
            </span>
          </button>
          <button
            type="button"
            onClick={() => onTabChange('audit')}
            className={`px-3 py-2 text-[12px] font-medium border-b-2 transition inline-flex items-center gap-1.5 focus-visible:outline-2 focus-visible:outline-[#14532D] ${
              activeTab === 'audit'
                ? 'border-[#14532D] text-[#18181B]'
                : 'border-transparent text-[#6B6B66] hover:text-[#18181B]'
            }`}
          >
            <span>Audit Log</span>
            <span className="font-mono text-[10px] px-1.5 py-0.2 rounded bg-[#F4F3EE] text-[#6B6B66] tabular-nums">
              {actions.length}
            </span>
          </button>
        </div>

        <span className="font-mono text-[10px] text-[#6B6B66] hidden sm:inline">
          SQLite + FTS5 · saathi.db
        </span>
      </div>

      {/* Tab Body */}
      <div className="flex-1 overflow-y-auto p-4">
        {/* TAB 1: USER.md Snapshot + FTS5 Search */}
        {activeTab === 'snapshot' && (
          <div className="grid grid-cols-1 md:grid-cols-12 gap-4">
            <div className="md:col-span-7 rounded-md border border-[#E6E4DD] bg-[#FAF9F6] p-3.5 space-y-2">
              <div className="flex items-center justify-between gap-2 pb-1.5 border-b border-[#E6E4DD]">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-[#6B6B66]">
                  Frozen Context Snapshot
                </span>
                <span className="font-mono text-[10px] text-[#6B6B66] tabular-nums">
                  hash:{memoryData?.frozen_snapshot?.raw_hash || '—'}
                </span>
              </div>
              {memoryData?.user_profile ? (
                <MarkdownCard markdown={memoryData.user_profile} stripFrontmatter={false} />
              ) : (
                <p className="text-[12px] text-[#6B6B66]">Loading USER.md...</p>
              )}
            </div>

            <div className="md:col-span-5 space-y-2.5">
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  onExecuteMemorySearch(memorySearch)
                }}
                className="flex gap-1.5"
              >
                <input
                  type="text"
                  value={memorySearch}
                  onChange={(e) => onMemorySearchChange(e.target.value)}
                  placeholder="FTS5 memory search..."
                  className="flex-1 bg-[#FFFFFF] border border-[#E6E4DD] rounded px-2.5 py-1.5 text-[12px] text-[#18181B] placeholder:text-[#6B6B66] focus:outline-none focus:border-[#14532D]"
                />
                <button
                  type="submit"
                  className="px-2.5 py-1.5 rounded border border-[#E6E4DD] bg-[#FAF9F6] hover:bg-[#F4F3EE] text-[11px] font-medium text-[#18181B]"
                >
                  Search
                </button>
              </form>

              <div className="space-y-2 max-h-[240px] overflow-y-auto pr-0.5">
                {memoryData?.items.length === 0 ? (
                  <p className="text-[12px] text-[#6B6B66]">No matching memories.</p>
                ) : (
                  memoryData?.items.map((mem) => (
                    <div
                      key={mem.id}
                      className="rounded border border-[#E6E4DD] bg-[#FFFFFF] p-2.5 space-y-1"
                    >
                      <div className="flex items-center justify-between font-mono text-[10px] text-[#6B6B66]">
                        <span className="uppercase text-[#14532D]">{mem.category}</span>
                        <span>{mem.source}</span>
                      </div>
                      <p className="text-[12px] text-[#18181B] leading-snug">{mem.content}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: Learned Skills (SKILL.md) */}
        {activeTab === 'skills' && (
          <div className="grid grid-cols-1 md:grid-cols-12 gap-4">
            <div className="md:col-span-5 space-y-2 min-w-0">
              {skills.map((skill) => {
                const isSelected = activeSkill?.name === skill.name
                return (
                  <button
                    key={skill.name}
                    type="button"
                    onClick={() => setSelectedSkillName(skill.name)}
                    className={`w-full text-left rounded-md border p-3 transition focus-visible:outline-2 focus-visible:outline-[#14532D] ${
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
                        <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-[#ECFDF5] text-[#14532D] border border-[#BBF7D0] shrink-0">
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

            <div className="md:col-span-7 rounded-md border border-[#E6E4DD] bg-[#FAF9F6] p-3.5 max-h-[290px] overflow-y-auto min-w-0">
              {activeSkill ? (
                <div className="space-y-2">
                  <div className="flex items-center justify-between border-b border-[#E6E4DD] pb-1.5">
                    <span className="font-mono text-[11px] text-[#6B6B66]">
                      {activeSkill.path}
                    </span>
                    {activeSkill.is_newly_learned && (
                      <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-[#ECFDF5] text-[#14532D] border border-[#BBF7D0]">
                        Auto-Learned Workflow
                      </span>
                    )}
                  </div>
                  <MarkdownCard markdown={activeSkill.content} stripFrontmatter={true} />
                </div>
              ) : (
                <p className="text-[12px] text-[#6B6B66]">No SKILL.md files found.</p>
              )}
            </div>
          </div>
        )}

        {/* TAB 3: Stripe-Style Audit Log Ledger */}
        {activeTab === 'audit' && (
          <div className="border border-[#E6E4DD] rounded-md overflow-hidden">
            {actions.length === 0 ? (
              <div className="p-6 text-center text-[12px] text-[#6B6B66] bg-[#FAF9F6]">
                No entries in <code className="text-[#18181B]">action_log</code> yet. Run any errand to inspect the audit ledger.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="bg-[#FAF9F6] border-b border-[#E6E4DD] text-[10px] font-semibold uppercase tracking-wider text-[#6B6B66]">
                      <th className="py-2 px-3">Time</th>
                      <th className="py-2 px-3">Agent</th>
                      <th className="py-2 px-3">Action</th>
                      <th className="py-2 px-3">Idempotency Key</th>
                      <th className="py-2 px-3 text-right">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F0EFE9] text-[12px]">
                    {actions.map((row) => {
                      const isExpanded = expandedAuditId === row.id
                      return (
                        <React.Fragment key={row.id}>
                          <tr
                            onClick={() => setExpandedAuditId(isExpanded ? null : row.id)}
                            className="hover:bg-[#FAF9F6] cursor-pointer transition"
                          >
                            <td className="py-2 px-3 font-mono text-[11px] text-[#6B6B66] tabular-nums whitespace-nowrap">
                              {new Date(row.timestamp).toLocaleTimeString([], {
                                hour: '2-digit',
                                minute: '2-digit',
                                second: '2-digit',
                              })}
                            </td>
                            <td className="py-2 px-3 font-mono text-[11px] text-[#18181B] whitespace-nowrap">
                              {row.agent_name}
                            </td>
                            <td className="py-2 px-3 text-[#18181B] whitespace-nowrap">
                              <span className="font-mono text-[11px] text-[#6B6B66] mr-1.5 tabular-nums">
                                #{row.id}
                              </span>
                              {row.action_type}
                            </td>
                            <td className="py-2 px-3 font-mono text-[11px] text-[#6B6B66] max-w-[180px] truncate">
                              {row.idempotency_key}
                            </td>
                            <td className="py-2 px-3 text-right whitespace-nowrap">
                              <span
                                className={`inline-block font-mono text-[10px] font-medium px-2 py-0.5 rounded border ${auditStatusBadge(
                                  row.status,
                                )}`}
                              >
                                {row.status}
                              </span>
                            </td>
                          </tr>
                          {isExpanded && (
                            <tr className="bg-[#FAF9F6]">
                              <td colSpan={5} className="p-3 border-t border-[#E6E4DD]">
                                <pre className="font-mono text-[11px] text-[#18181B] overflow-x-auto">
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
        )}
      </div>
    </section>
  )
}
