import { Sparkles } from 'lucide-react'

export default function SuggestionChips({ suggestions, onPick, disabled }) {
  if (!suggestions?.length) return null
  return (
    <div className="flex flex-wrap gap-2">
      {suggestions.map((s) => (
        <button
          key={s}
          type="button"
          disabled={disabled}
          onClick={() => onPick(s)}
          className="inline-flex items-center gap-1.5 rounded-full border border-zinc-200 bg-white px-3 py-1.5 text-xs text-zinc-700 transition hover:border-brand-300 hover:bg-brand-50 hover:text-brand-800 disabled:opacity-50"
        >
          <Sparkles className="h-3 w-3 text-brand-600" />
          {s}
        </button>
      ))}
    </div>
  )
}
