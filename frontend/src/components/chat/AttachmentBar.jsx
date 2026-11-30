import { Check, FileSpreadsheet, Paperclip, Upload, X } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { MAX_ATTACHED_FILES, ROUTES } from '../../constants'
import { cn } from '../../utils/cn'
import { formatDate } from '../../utils/format'

/** Attached-file chips + a picker to attach / detach any of the user's uploaded files. */
export default function AttachmentBar({ files, allFiles, onChange, disabled }) {
  const [open, setOpen] = useState(false)
  const attached = new Set(files.map((f) => f.id))
  const full = attached.size >= MAX_ATTACHED_FILES

  const toggle = (id) => {
    const next = attached.has(id) ? files.map((f) => f.id).filter((x) => x !== id) : [...files.map((f) => f.id), id]
    onChange(next)
  }

  return (
    <div className="relative flex flex-wrap items-center gap-1.5">
      {files.map((f) => (
        <span
          key={f.id}
          className="inline-flex items-center gap-1.5 rounded-lg bg-white py-1 pr-1 pl-2 text-xs text-zinc-700 ring-1 ring-zinc-200"
          title={`${formatDate(f.start_date, { short: true })} – ${formatDate(f.end_date, { short: true })} · ${f.item_count} products`}
        >
          <FileSpreadsheet className="h-3.5 w-3.5 text-brand-600" />
          <span className="max-w-[12rem] truncate">{f.filename}</span>
          <button
            type="button"
            onClick={() => toggle(f.id)}
            disabled={disabled}
            className="rounded p-0.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
            aria-label={`Detach ${f.filename}`}
          >
            <X className="h-3 w-3" />
          </button>
        </span>
      ))}

      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        disabled={disabled}
        className={cn(
          'inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-medium transition-colors',
          files.length ? 'text-zinc-500 hover:bg-zinc-100 hover:text-zinc-800' : 'bg-brand-50 text-brand-800 ring-1 ring-brand-200 hover:bg-brand-100',
        )}
      >
        <Paperclip className="h-3.5 w-3.5" />
        {files.length ? 'Attach' : 'Attach a sales file'}
      </button>

      {open && (
        <>
          <button type="button" className="fixed inset-0 z-10 cursor-default" onClick={() => setOpen(false)} aria-label="Close" />
          <div className="absolute top-full left-0 z-20 mt-2 w-80 rounded-xl border border-zinc-200 bg-white p-2 shadow-pop">
            <p className="px-2 pt-1 pb-2 text-xs text-zinc-500">
              Attach up to {MAX_ATTACHED_FILES} files. The assistant can compare them.
            </p>
            {allFiles.length === 0 ? (
              <p className="px-2 py-3 text-sm text-zinc-500">No files uploaded yet.</p>
            ) : (
              <ul className="scrollbar-thin max-h-64 overflow-y-auto">
                {allFiles.map((f) => {
                  const on = attached.has(f.id)
                  return (
                    <li key={f.id}>
                      <button
                        type="button"
                        disabled={!on && full}
                        onClick={() => toggle(f.id)}
                        className="flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left hover:bg-zinc-50 disabled:opacity-40"
                      >
                        <span
                          className={cn(
                            'flex h-4 w-4 shrink-0 items-center justify-center rounded border',
                            on ? 'border-brand-600 bg-brand-600 text-white' : 'border-zinc-300',
                          )}
                        >
                          {on && <Check className="h-3 w-3" />}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm font-medium text-zinc-800">{f.filename}</span>
                          <span className="block text-[11px] text-zinc-500">
                            {f.days} days · {f.item_count} products · {formatDate(f.end_date, { short: true })}
                          </span>
                        </span>
                      </button>
                    </li>
                  )
                })}
              </ul>
            )}
            <Link
              to={ROUTES.app}
              className="mt-1 flex items-center gap-2 rounded-lg border-t border-zinc-100 px-2 pt-2.5 pb-1.5 text-xs font-medium text-brand-700 hover:text-brand-800"
            >
              <Upload className="h-3.5 w-3.5" /> Upload a new file on the Dashboard
            </Link>
          </div>
        </>
      )}
    </div>
  )
}
