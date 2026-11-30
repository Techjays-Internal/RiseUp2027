import { CircleCheck, Circle } from 'lucide-react'
import { cn } from '../../utils/cn'
import Badge from '../ui/Badge.jsx'

const FIELDS = [
  ['owner_name', 'Your name', true],
  ['business_name', 'Business name', true],
  ['business_type', 'Business type', true],
  ['city', 'City / area'],
  ['opening_hours', 'Opening hours'],
  ['preferred_language', 'Language'],
]

export default function ProfileSummary({ profile, showProgress = true }) {
  const p = profile || {}
  const required = FIELDS.filter((f) => f[2])
  const done = required.filter(([k]) => p[k]).length

  return (
    <div className="space-y-5">
      {showProgress && (
        <div>
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-zinc-700">Required details</span>
            <span className="text-zinc-500">
              {done}/{required.length}
            </span>
          </div>
          <div className="mt-2 h-1.5 rounded-full bg-zinc-100">
            <div
              className="h-1.5 rounded-full bg-brand-500 transition-all duration-500"
              style={{ width: `${(done / required.length) * 100}%` }}
            />
          </div>
        </div>
      )}

      <dl className="space-y-3">
        {FIELDS.map(([key, label, isRequired]) => (
          <div key={key} className="flex items-start gap-3">
            {p[key] ? (
              <CircleCheck className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
            ) : (
              <Circle className={cn('mt-0.5 h-4 w-4 shrink-0', isRequired ? 'text-zinc-300' : 'text-zinc-200')} />
            )}
            <div className="min-w-0">
              <dt className="text-xs text-zinc-500">{label}</dt>
              <dd className={cn('text-sm', p[key] ? 'font-medium text-zinc-900' : 'text-zinc-400')}>
                {p[key] || (isRequired ? 'Needed' : 'Optional')}
              </dd>
            </div>
          </div>
        ))}
      </dl>

      <div>
        <p className="mb-2 text-xs text-zinc-500">Main products</p>
        {p.items?.length ? (
          <ul className="flex flex-wrap gap-1.5">
            {p.items.map((it) => (
              <li key={it.name}>
                <Badge tone={it.perishable ? 'warning' : 'neutral'}>
                  {it.name}
                  {it.unit && <span className="opacity-60">· {it.unit}</span>}
                </Badge>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-zinc-400">None yet</p>
        )}
        {p.items?.some((i) => i.perishable) && (
          <p className="mt-2 text-[11px] text-zinc-400">Amber = perishable (unsold stock spoils or loses value)</p>
        )}
      </div>

      {p.notes && <p className="rounded-lg bg-zinc-50 px-3 py-2 text-xs leading-relaxed text-zinc-600">{p.notes}</p>}
    </div>
  )
}
