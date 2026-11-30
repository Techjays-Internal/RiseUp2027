import { SendHorizontal } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { cn } from '../../utils/cn'

/** Auto-growing textarea; Enter sends, Shift+Enter adds a line. */
export default function ChatComposer({ onSend, disabled, busy, placeholder = 'Type a message…' }) {
  const [text, setText] = useState('')
  const ref = useRef(null)

  useEffect(() => {
    if (!busy && !disabled) ref.current?.focus()
  }, [busy, disabled])

  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [text])

  const send = async () => {
    const value = text.trim()
    if (!value || busy || disabled) return
    setText('')
    const restore = await onSend(value)
    if (restore) setText(restore)
  }

  return (
    <div className="border-t border-zinc-100 p-3">
      <div
        className={cn(
          'flex items-end gap-2 rounded-xl bg-white px-3 py-2 ring-1 ring-zinc-300 transition focus-within:ring-2 focus-within:ring-brand-600',
          disabled && 'bg-zinc-50',
        )}
      >
        <textarea
          ref={ref}
          rows={1}
          value={text}
          maxLength={2000}
          disabled={disabled}
          placeholder={placeholder}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              send()
            }
          }}
          className="scrollbar-thin max-h-40 flex-1 resize-none bg-transparent py-1 text-sm text-zinc-900 placeholder:text-zinc-400 focus:outline-none disabled:cursor-not-allowed"
        />
        <button
          type="button"
          onClick={send}
          disabled={disabled || busy || !text.trim()}
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-600 text-white transition hover:bg-brand-700 disabled:bg-zinc-200 disabled:text-zinc-400"
          aria-label="Send"
        >
          <SendHorizontal className="h-4 w-4" />
        </button>
      </div>
    </div>
  )
}
