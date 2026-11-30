import { Lightbulb, TriangleAlert } from 'lucide-react'
import { formatWeekday } from '../../utils/format'
import Alert from '../ui/Alert.jsx'
import Badge from '../ui/Badge.jsx'
import RecommendationTable from './RecommendationTable.jsx'

function Notes({ title, items, icon: Icon, tone }) {
  if (!items?.length) return null
  return (
    <div className="rounded-xl border border-zinc-200 p-4">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-zinc-900">
        <Icon className={tone} />
        {title}
      </h3>
      <ul className="mt-2.5 space-y-1.5 text-[13px] leading-relaxed text-zinc-600">
        {items.map((t, i) => (
          <li key={i} className="flex gap-2">
            <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-zinc-400" />
            {t}
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function ReportView({ job }) {
  const { forecast, report, raw_answer: raw } = job
  if (!forecast) return null

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-xs font-medium text-zinc-500">Plan for</p>
          <p className="text-lg font-semibold tracking-tight text-zinc-900">{formatWeekday(forecast.target_date)}</p>
        </div>
        <Badge tone={forecast.fallback_reason ? 'warning' : 'info'}>{forecast.model}</Badge>
      </div>

      {forecast.fallback_reason && (
        <Alert tone="warning" title="Used the simple forecast">
          {forecast.fallback_reason}
        </Alert>
      )}

      {report ? (
        <p className="rounded-xl bg-brand-50 px-4 py-3.5 text-sm leading-relaxed text-brand-950 ring-1 ring-brand-100">
          {report.summary}
        </p>
      ) : (
        <Alert tone="warning" title="Showing the forecast only">
          The planner's answer couldn't be read as a structured plan.
          {raw && <pre className="mt-2 max-h-40 overflow-auto text-xs whitespace-pre-wrap">{raw}</pre>}
        </Alert>
      )}

      <RecommendationTable forecast={forecast} report={report} />

      <div className="grid gap-4 md:grid-cols-2">
        <Notes title="Insights" items={report?.insights} icon={Lightbulb} tone="h-4 w-4 text-brand-600" />
        <Notes title="Watch out" items={report?.warnings} icon={TriangleAlert} tone="h-4 w-4 text-amber-500" />
      </div>
    </div>
  )
}
