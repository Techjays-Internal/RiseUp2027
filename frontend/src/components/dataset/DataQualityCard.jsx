import { ChevronDown, Code, ShieldCheck, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { cn } from '../../utils/cn'
import Badge from '../ui/Badge.jsx'
import { Card } from '../ui/Card.jsx'

/** Compact, expandable report of what the cleaning step found and fixed for a ready file. */
export default function DataQualityCard({ cleaning }) {
  const [open, setOpen] = useState(false)
  if (!cleaning?.method) return null
  const byAgent = cleaning.method === 'agent'
  const Icon = byAgent ? Sparkles : ShieldCheck

  return (
    <Card>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full items-center gap-3 px-5 py-3.5 text-left"
      >
        <span className={cn('flex h-8 w-8 shrink-0 items-center justify-center rounded-lg', byAgent ? 'bg-amber-50 text-amber-600' : 'bg-brand-50 text-brand-700')}>
          <Icon className="h-4 w-4" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-zinc-900">
            {byAgent ? `Data cleaned · ${cleaning.actions?.length || 0} fixes` : 'Data checked · no problems found'}
          </p>
          <p className="truncate text-xs text-zinc-500">{cleaning.summary}</p>
        </div>
        <Badge tone={byAgent ? 'warning' : 'brand'}>{byAgent ? 'Cleaned by agent' : 'Validated'}</Badge>
        <ChevronDown className={cn('h-4 w-4 text-zinc-400 transition-transform', open && 'rotate-180')} />
      </button>

      {open && (
        <div className="space-y-4 border-t border-zinc-100 px-5 py-4 text-sm">
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-xs text-zinc-500">
            {cleaning.rows_before != null && <span>Rows uploaded: <b className="text-zinc-800">{cleaning.rows_before.toLocaleString()}</b></span>}
            {cleaning.rows_after != null && <span>Clean product-days: <b className="text-zinc-800">{cleaning.rows_after.toLocaleString()}</b></span>}
            {byAgent && <span>Attempts: <b className="text-zinc-800">{cleaning.attempts}</b></span>}
          </div>
          {cleaning.issues?.length > 0 && (
            <div>
              <p className="mb-1.5 text-xs font-medium text-zinc-500">Problems found</p>
              <ul className="list-disc space-y-0.5 pl-5 text-[13px] text-zinc-700">
                {cleaning.issues.map((i) => (
                  <li key={i}>{i}</li>
                ))}
              </ul>
            </div>
          )}
          {cleaning.actions?.length > 0 && (
            <div>
              <p className="mb-1.5 text-xs font-medium text-zinc-500">What was fixed</p>
              <ul className="list-disc space-y-0.5 pl-5 text-[13px] text-zinc-700">
                {cleaning.actions.map((a) => (
                  <li key={a}>{a}</li>
                ))}
              </ul>
            </div>
          )}
          {cleaning.code && (
            <details className="rounded-lg border border-zinc-200 text-xs">
              <summary className="flex cursor-pointer items-center gap-1.5 px-3 py-2 text-zinc-500 select-none hover:text-zinc-800">
                <Code className="h-3.5 w-3.5" /> Cleaning code (ran in the sandbox)
              </summary>
              <pre className="scrollbar-thin overflow-x-auto rounded-b-lg bg-zinc-950 px-3 py-2.5 font-mono text-[11px] leading-relaxed text-zinc-100">
                {cleaning.code}
              </pre>
            </details>
          )}
        </div>
      )}
    </Card>
  )
}
