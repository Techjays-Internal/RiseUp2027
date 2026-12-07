// Tiny toast system. Call toast('Saved', 'ok') anywhere; <Toaster/> (mounted once in Layout) shows them
// bottom-centre. Pass ms = 0 to keep a toast until the user dismisses it.
import { useEffect, useState, type ReactNode } from 'react'

export type ToastKind = 'info' | 'ok' | 'warn' | 'error'
interface Item { id: number; message: string; kind: ToastKind; leaving: boolean }

const LEAVE_MS = 200 // matches the exit animation in theme.css
const MAX_VISIBLE = 4

let nextId = 1
const listeners = new Set<(items: Item[]) => void>()
let items: Item[] = []

function emit() {
  for (const l of listeners) l(items)
}

function dismiss(id: number) {
  const target = items.find((i) => i.id === id)
  if (!target || target.leaving) return
  items = items.map((i) => (i.id === id ? { ...i, leaving: true } : i))
  emit()
  window.setTimeout(() => {
    items = items.filter((i) => i.id !== id)
    emit()
  }, LEAVE_MS)
}

export function toast(message: string, kind: ToastKind = 'info', ms = 4000): void {
  const item: Item = { id: nextId++, message, kind, leaving: false }
  items = [...items, item]
  emit()
  const live = items.filter((i) => !i.leaving)
  if (live.length > MAX_VISIBLE) dismiss(live[0].id)
  if (ms > 0 && Number.isFinite(ms)) window.setTimeout(() => dismiss(item.id), ms)
}

const ICONS: Record<ToastKind, ReactNode> = {
  ok: (
    <>
      <circle cx="10" cy="10" r="7.5" />
      <path d="M6.75 10.25l2.25 2.25 4.25-4.5" />
    </>
  ),
  warn: (
    <>
      <path d="M8.7 3.6a1.5 1.5 0 0 1 2.6 0l6.1 10.6a1.5 1.5 0 0 1-1.3 2.3H3.9a1.5 1.5 0 0 1-1.3-2.3z" />
      <path d="M10 8v3.5" />
      <path d="M10 14.2v.1" />
    </>
  ),
  error: (
    <>
      <circle cx="10" cy="10" r="7.5" />
      <path d="M10 6.25v4.5" />
      <path d="M10 13.6v.1" />
    </>
  ),
  info: (
    <>
      <circle cx="10" cy="10" r="7.5" />
      <path d="M10 9.25v4.5" />
      <path d="M10 6.4v.1" />
    </>
  ),
}

export function Toaster() {
  const [list, setList] = useState<Item[]>(items)
  useEffect(() => {
    listeners.add(setList)
    setList(items)
    return () => { listeners.delete(setList) }
  }, [])
  return (
    <div className="toast-stack" role="status" aria-live="polite">
      {list.map((t) => (
        <div key={t.id} className={`toast toast-${t.kind}${t.leaving ? ' toast-leaving' : ''}`}>
          <svg
            className="toast-icon"
            viewBox="0 0 20 20"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            {ICONS[t.kind]}
          </svg>
          <span className="toast-message">{t.message}</span>
          <button type="button" className="toast-close" aria-label="Dismiss notification" onClick={() => dismiss(t.id)}>
            <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden="true">
              <path d="M4 4l8 8M12 4l-8 8" />
            </svg>
          </button>
        </div>
      ))}
    </div>
  )
}
