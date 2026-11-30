import { Table2 } from 'lucide-react'
import { useState } from 'react'
import { cn } from '../../utils/cn'
import { Card } from '../ui/Card.jsx'

/**
 * Card wrapper for a chart with a "Table" toggle (every value stays reachable
 * without hover), an optional legend, and a note line.
 * `table` = { columns: [label...], rows: [[cell...]...] }
 */
export function ChartCard({ title, subtitle, legend, note, table, className, children }) {
  const [showTable, setShowTable] = useState(false)
  return (
    <Card className={cn('flex flex-col', className)}>
      <header className="flex items-start justify-between gap-3 px-5 pt-4">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-zinc-900">{title}</h3>
          {subtitle && <p className="mt-0.5 text-xs text-zinc-500">{subtitle}</p>}
        </div>
        {table && (
          <button
            type="button"
            onClick={() => setShowTable((v) => !v)}
            aria-pressed={showTable}
            className={cn(
              'inline-flex shrink-0 items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors',
              showTable ? 'bg-zinc-900 text-white' : 'text-zinc-500 hover:bg-zinc-100 hover:text-zinc-800',
            )}
          >
            <Table2 className="h-3.5 w-3.5" /> Table
          </button>
        )}
      </header>
      {legend && <div className="flex flex-wrap gap-x-4 gap-y-1 px-5 pt-2">{legend}</div>}
      <div className="flex-1 px-3 pt-2 pb-3">
        {showTable && table ? <DataTable {...table} /> : children}
      </div>
      {note && <p className="border-t border-zinc-100 px-5 py-2.5 text-[11px] text-zinc-500">{note}</p>}
    </Card>
  )
}

export function LegendItem({ color, label, kind = 'line' }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-zinc-600">
      {kind === 'line' ? (
        <span className="h-0.5 w-3.5 rounded-full" style={{ background: color }} />
      ) : (
        <span className="h-2.5 w-2.5 rounded-sm" style={{ background: color }} />
      )}
      {label}
    </span>
  )
}

function DataTable({ columns, rows }) {
  return (
    <div className="scrollbar-thin max-h-72 overflow-auto px-2">
      <table className="min-w-full text-xs">
        <thead className="sticky top-0 bg-white">
          <tr className="text-left text-zinc-500">
            {columns.map((c, i) => (
              <th key={c} className={cn('py-1.5 pr-3 font-medium', i > 0 && 'text-right')}>
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100 tabular-nums">
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((cell, j) => (
                <td key={j} className={cn('py-1.5 pr-3', j === 0 ? 'text-zinc-800' : 'text-right text-zinc-600')}>
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
