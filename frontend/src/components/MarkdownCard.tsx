import React from 'react'

interface MarkdownCardProps {
  markdown: string
  stripFrontmatter?: boolean
}

function renderInline(text: string): React.ReactNode[] {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g)
  return parts.map((part, idx) => {
    if (part.startsWith('`') && part.endsWith('`') && part.length >= 2) {
      return (
        <code
          key={idx}
          className="font-mono text-[11px] bg-[#F4F3EE] text-[#18181B] px-1 py-0.5 rounded border border-[#E6E4DD]"
        >
          {part.slice(1, -1)}
        </code>
      )
    }
    if (part.startsWith('**') && part.endsWith('**') && part.length >= 4) {
      return (
        <strong key={idx} className="font-semibold text-[#18181B]">
          {part.slice(2, -2)}
        </strong>
      )
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>
  })
}

export function MarkdownCard({ markdown, stripFrontmatter = true }: MarkdownCardProps) {
  let content = markdown.trim()
  if (stripFrontmatter && content.startsWith('---')) {
    const endIdx = content.indexOf('\n---', 3)
    if (endIdx !== -1) {
      content = content.slice(endIdx + 4).trim()
    }
  }

  const lines = content.split(/\r?\n/)

  return (
    <div className="space-y-1.5 text-[13px] leading-relaxed text-[#18181B]">
      {lines.map((rawLine, index) => {
        const line = rawLine.trim()
        if (!line) {
          return <div key={index} className="h-1" />
        }
        if (line.startsWith('### ')) {
          return (
            <h4 key={index} className="text-xs font-semibold uppercase tracking-wide text-[#6B6B66] pt-2">
              {renderInline(line.slice(4))}
            </h4>
          )
        }
        if (line.startsWith('## ')) {
          return (
            <h3
              key={index}
              className="text-xs font-semibold uppercase tracking-wider text-[#6B6B66] pt-2.5 pb-0.5 border-b border-[#E6E4DD]"
            >
              {renderInline(line.slice(3))}
            </h3>
          )
        }
        if (line.startsWith('# ')) {
          return (
            <h2 key={index} className="text-sm font-semibold text-[#18181B] pt-1">
              {renderInline(line.slice(2))}
            </h2>
          )
        }
        if (line.startsWith('- ') || line.startsWith('* ')) {
          return (
            <div key={index} className="flex items-start gap-2 pl-1 text-[#18181B]">
              <span className="text-[#6B6B66] select-none mt-0.5">•</span>
              <span>{renderInline(line.slice(2))}</span>
            </div>
          )
        }
        const numberedMatch = line.match(/^(\d+\.)\s+(.*)$/)
        if (numberedMatch) {
          return (
            <div key={index} className="flex items-start gap-2 pl-1 text-[#18181B]">
              <span className="font-mono text-[11px] text-[#6B6B66] tabular-nums mt-0.5 shrink-0">
                {numberedMatch[1]}
              </span>
              <span>{renderInline(numberedMatch[2])}</span>
            </div>
          )
        }
        return (
          <p key={index} className="text-[#18181B]">
            {renderInline(line)}
          </p>
        )
      })}
    </div>
  )
}
