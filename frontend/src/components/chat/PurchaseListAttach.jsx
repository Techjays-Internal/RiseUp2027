import { LoaderCircle, ShoppingCart, X } from 'lucide-react'
import { useRef, useState } from 'react'
import { ACCEPTED_FILE_TYPES } from '../../constants'
import { uploadPurchaseList } from '../../services/marketplaceService'

/** Purchase-list chips + an upload button (CSV/Excel of items to buy) for the chat header. */
export default function PurchaseListAttach({ lists, onChange, onError, disabled }) {
  const inputRef = useRef(null)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState(null)

  const upload = async (file) => {
    if (!file) return
    setUploading(true)
    setError(null)
    try {
      const created = await uploadPurchaseList(file)
      await onChange([...lists, created])
    } catch (e) {
      setError(e.message)
      onError?.(e.message)
    } finally {
      setUploading(false)
    }
  }

  return (
    <>
      {lists.map((l) => (
        <span
          key={l.id}
          className="inline-flex items-center gap-1.5 rounded-lg bg-amber-50 py-1 pr-1 pl-2 text-xs text-amber-900 ring-1 ring-amber-200"
          title={l.lines.map((x) => `${x.item} × ${x.quantity}`).join(', ')}
        >
          <ShoppingCart className="h-3.5 w-3.5" />
          <span className="max-w-[12rem] truncate">{l.filename}</span>
          <span className="text-amber-700/70">· {l.lines.length} items</span>
          <button
            type="button"
            disabled={disabled}
            onClick={() => onChange(lists.filter((x) => x.id !== l.id))}
            className="rounded p-0.5 text-amber-700/60 hover:bg-amber-100 hover:text-amber-900"
            aria-label={`Remove ${l.filename}`}
          >
            <X className="h-3 w-3" />
          </button>
        </span>
      ))}
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED_FILE_TYPES}
        className="hidden"
        onChange={(e) => {
          upload(e.target.files?.[0])
          e.target.value = ''
        }}
      />
      <button
        type="button"
        disabled={disabled || uploading}
        onClick={() => inputRef.current?.click()}
        className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-medium text-zinc-500 transition-colors hover:bg-zinc-100 hover:text-zinc-800"
        title="Upload a list of items to buy (CSV/Excel: item, quantity, unit)"
      >
        {uploading ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <ShoppingCart className="h-3.5 w-3.5" />}
        Purchase list
      </button>
      {error && <span className="text-[11px] text-rose-600">{error}</span>}
    </>
  )
}
