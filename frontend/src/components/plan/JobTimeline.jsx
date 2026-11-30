import { CircleAlert, CircleCheck, Dot, LoaderCircle } from 'lucide-react'
import { ACTIVE_JOB_STATUSES } from '../../constants'
import { durationSeconds, formatTime } from '../../utils/format'
import { StatusBadge } from '../ui/Badge.jsx'

const TOOL_NAMES = {
  profile_data: 'Profiling your data',
  recent_trends: 'Checking recent trends',
  forecast_tomorrow: 'Forecasting with TimesFM',
  waste_report: 'Reviewing waste',
}

function describe(step) {
  const name = step.message.replace(/ done$/, '')
  return TOOL_NAMES[name] || step.message
}

/** Collapses tool_start/tool_end pairs into one row each. */
function toRows(steps) {
  const rows = []
  for (const s of steps) {
    if (s.kind === 'tool_end') {
      const name = s.message.replace(/ done$/, '')
      const open = [...rows].reverse().find((r) => r.tool === name && r.state === 'running')
      if (open) {
        open.state = 'done'
        continue
      }
    }
    rows.push({
      at: s.at,
      label: describe(s),
      tool: s.kind === 'tool_start' ? s.message : null,
      state: s.kind === 'tool_start' ? 'running' : s.kind === 'error' ? 'error' : 'info',
    })
  }
  return rows
}

export default function JobTimeline({ job }) {
  const active = ACTIVE_JOB_STATUSES.includes(job.status)
  const rows = toRows(job.steps)
  const secs = durationSeconds(job.started_at || job.created_at, job.finished_at)

  return (
    <div className="rounded-xl border border-zinc-200 bg-zinc-50/60 p-4">
      <div className="mb-3 flex items-center justify-between">
        <StatusBadge status={job.status} />
        <span className="text-xs text-zinc-500">{active ? `${secs}s · running in the background` : `Finished in ${secs}s`}</span>
      </div>
      <ol className="space-y-2">
        {rows.map((r, i) => (
          <li key={i} className="flex items-center gap-2.5 text-sm">
            {r.state === 'running' && (active ? <LoaderCircle className="h-4 w-4 animate-spin text-amber-500" /> : <Dot className="h-4 w-4 text-zinc-400" />)}
            {r.state === 'done' && <CircleCheck className="h-4 w-4 text-brand-600" />}
            {r.state === 'error' && <CircleAlert className="h-4 w-4 text-rose-500" />}
            {r.state === 'info' && <Dot className="h-4 w-4 text-zinc-400" />}
            <span className={r.state === 'error' ? 'text-rose-700' : 'text-zinc-700'}>{r.label}</span>
            <span className="ml-auto text-[11px] text-zinc-400 tabular-nums">{formatTime(r.at)}</span>
          </li>
        ))}
      </ol>
    </div>
  )
}
