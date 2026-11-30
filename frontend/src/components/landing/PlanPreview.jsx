import { Brain, CalendarDays, TrendingDown } from 'lucide-react'

const ROWS = [
  { item: 'Whole Milk', unit: 'L', make: 52, usual: 60, pct: 74 },
  { item: 'Bread Loaf', unit: 'pcs', make: 44, usual: 55, pct: 63 },
  { item: 'Eggs', unit: 'trays', make: 17, usual: 16, pct: 80 },
  { item: 'Bananas', unit: 'kg', make: 19.5, usual: 25, pct: 56 },
]

/** Static product preview for the landing page (illustrative numbers). */
export default function PlanPreview() {
  return (
    <div className="relative">
      <div className="rounded-3xl border border-zinc-200 bg-white p-2 shadow-pop">
        <div className="rounded-2xl border border-zinc-100 bg-zinc-50/60 p-5">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-zinc-500">Tomorrow's plan · Green Basket Grocers</p>
              <p className="mt-0.5 flex items-center gap-1.5 text-sm font-semibold text-zinc-900">
                <CalendarDays className="h-4 w-4 text-brand-600" /> Saturday
              </p>
            </div>
            <span className="rounded-full bg-brand-50 px-2.5 py-1 text-xs font-medium text-brand-700 ring-1 ring-brand-200">
              TimesFM forecast
            </span>
          </div>

          <ul className="mt-5 space-y-3">
            {ROWS.map((r) => (
              <li key={r.item} className="rounded-xl bg-white p-3 ring-1 ring-zinc-200/70">
                <div className="flex items-baseline justify-between">
                  <span className="text-sm font-medium text-zinc-800">{r.item}</span>
                  <span className="text-sm font-semibold text-brand-700">
                    {r.make} <span className="text-xs font-normal text-zinc-500">{r.unit}</span>
                  </span>
                </div>
                <div className="mt-2 h-1.5 rounded-full bg-zinc-100">
                  <div className="h-1.5 rounded-full bg-brand-500" style={{ width: `${r.pct}%` }} />
                </div>
                <p className="mt-1.5 text-[11px] text-zinc-500">You usually order {r.usual}</p>
              </li>
            ))}
          </ul>
        </div>
      </div>

      <div className="absolute -bottom-6 -left-4 hidden w-64 rounded-2xl border border-zinc-200 bg-white p-4 shadow-pop sm:block">
        <div className="flex items-center gap-2 text-xs font-medium text-zinc-500">
          <Brain className="h-4 w-4 text-brand-600" /> Remembered
        </div>
        <p className="mt-2 text-sm leading-snug text-zinc-700">
          “Saturday market brings extra footfall” — so dairy is up, but bread has been over-ordered by ~10 loaves.
        </p>
        <p className="mt-2 flex items-center gap-1 text-xs font-medium text-brand-700">
          <TrendingDown className="h-3.5 w-3.5" /> 18% less waste this month
        </p>
      </div>
    </div>
  )
}
