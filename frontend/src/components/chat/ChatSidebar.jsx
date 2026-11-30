import { Check, MessageSquare, Paperclip, Pencil, Plus, Trash2, X } from 'lucide-react'
import { useState } from 'react'
import { cn } from '../../utils/cn'
import { formatRelative } from '../../utils/format'
import Button from '../ui/Button.jsx'
import Spinner from '../ui/Spinner.jsx'

function SessionRow({ session, active, onOpen, onRename, onDelete }) {
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState(session.title)

  const save = async () => {
    const value = title.trim()
    if (value && value !== session.title) await onRename(session.id, value)
    setEditing(false)
  }

  if (editing) {
    return (
      <div className="flex items-center gap-1 rounded-lg bg-white px-2 py-1.5 ring-2 ring-brand-500">
        <input
          autoFocus
          value={title}
          maxLength={80}
          onChange={(e) => setTitle(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') save()
            if (e.key === 'Escape') setEditing(false)
          }}
          className="min-w-0 flex-1 bg-transparent text-sm focus:outline-none"
          aria-label="Chat title"
        />
        <button type="button" onClick={save} className="rounded p-1 text-brand-700 hover:bg-brand-50" aria-label="Save title">
          <Check className="h-3.5 w-3.5" />
        </button>
        <button type="button" onClick={() => setEditing(false)} className="rounded p-1 text-zinc-500 hover:bg-zinc-100" aria-label="Cancel">
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
    )
  }

  return (
    <div
      className={cn(
        'group flex items-center gap-2 rounded-lg px-2.5 py-2 transition-colors',
        active ? 'bg-brand-50 text-brand-900' : 'text-zinc-700 hover:bg-zinc-100',
      )}
    >
      <button type="button" onClick={() => onOpen(session.id)} className="min-w-0 flex-1 text-left">
        <p className="truncate text-sm font-medium">{session.title}</p>
        <p className="mt-0.5 flex items-center gap-1.5 text-[11px] text-zinc-400">
          {formatRelative(session.updated_at)}
          {session.dataset_ids.length > 0 && (
            <span className="inline-flex items-center gap-0.5">
              <Paperclip className="h-3 w-3" />
              {session.dataset_ids.length}
            </span>
          )}
        </p>
      </button>
      <div className={cn('flex shrink-0 gap-0.5', active ? 'flex' : 'hidden group-hover:flex')}>
        <button type="button" onClick={() => setEditing(true)} className="rounded p-1 text-zinc-400 hover:bg-white hover:text-zinc-700" aria-label="Rename chat" title="Rename">
          <Pencil className="h-3.5 w-3.5" />
        </button>
        <button
          type="button"
          onClick={() => window.confirm(`Delete “${session.title}”? This can't be undone.`) && onDelete(session.id)}
          className="rounded p-1 text-zinc-400 hover:bg-white hover:text-rose-600"
          aria-label="Delete chat"
          title="Delete"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  )
}

export default function ChatSidebar({ sessions, activeId, onNew, onOpen, onRename, onDelete, className }) {
  return (
    <aside className={cn('flex min-h-0 flex-col border-r border-zinc-200 bg-zinc-50/70', className)}>
      <div className="p-3">
        <Button className="w-full" leftIcon={Plus} onClick={onNew}>
          New chat
        </Button>
      </div>
      <div className="scrollbar-thin min-h-0 flex-1 space-y-0.5 overflow-y-auto px-2 pb-3">
        {sessions === null ? (
          <div className="flex justify-center py-8">
            <Spinner />
          </div>
        ) : sessions.length === 0 ? (
          <div className="px-3 py-8 text-center">
            <MessageSquare className="mx-auto h-5 w-5 text-zinc-300" />
            <p className="mt-2 text-xs text-zinc-500">No chats yet. Start one and attach a sales file.</p>
          </div>
        ) : (
          <>
            <p className="px-2.5 pt-1 pb-1.5 text-[11px] font-medium tracking-wide text-zinc-400 uppercase">Recent</p>
            {sessions.map((s) => (
              <SessionRow
                key={s.id}
                session={s}
                active={s.id === activeId}
                onOpen={onOpen}
                onRename={onRename}
                onDelete={onDelete}
              />
            ))}
          </>
        )}
      </div>
    </aside>
  )
}
