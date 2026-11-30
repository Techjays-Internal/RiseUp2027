import { cn } from '../../utils/cn'

export default function StatCard({ label, value, hint, icon: Icon, tone = 'neutral' }) {
  return (
    <div className="rounded-2xl border border-zinc-200/80 bg-white p-4 shadow-card">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium text-zinc-500">{label}</p>
        {Icon && (
          <Icon className={cn('h-4 w-4', tone === 'warning' ? 'text-amber-500' : tone === 'brand' ? 'text-brand-600' : 'text-zinc-400')} />
        )}
      </div>
      <p className="mt-2 truncate text-xl font-semibold tracking-tight text-zinc-900">{value}</p>
      {hint && <p className="mt-0.5 truncate text-xs text-zinc-500">{hint}</p>}
    </div>
  )
}
