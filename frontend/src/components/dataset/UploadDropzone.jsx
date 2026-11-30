import { FileSpreadsheet, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { ACCEPTED_FILE_TYPES, MAX_UPLOAD_MB } from '../../constants'
import { cn } from '../../utils/cn'
import Alert from '../ui/Alert.jsx'
import Spinner from '../ui/Spinner.jsx'

export default function UploadDropzone({ onUpload, compact = false, hint, busyLabel = 'Reading your file…', errorTitle = "Couldn't use that file" }) {
  const inputRef = useRef(null)
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState(null)

  const handle = async (files) => {
    const file = files?.[0]
    if (!file || uploading) return
    setUploading(true)
    setError(null)
    try {
      await onUpload(file)
    } catch (e) {
      setError(e.message)
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="space-y-3">
      <div
        role="button"
        tabIndex={0}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          handle(e.dataTransfer.files)
        }}
        className={cn(
          'flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed text-center transition-colors',
          compact ? 'px-4 py-6' : 'px-6 py-14',
          dragging ? 'border-brand-500 bg-brand-50' : 'border-zinc-300 bg-zinc-50/50 hover:border-brand-400 hover:bg-brand-50/40',
        )}
      >
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED_FILE_TYPES}
          className="hidden"
          onChange={(e) => {
            handle(e.target.files)
            e.target.value = ''
          }}
        />
        {uploading ? (
          <Spinner label={busyLabel} />
        ) : (
          <>
            <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-brand-600 shadow-card ring-1 ring-zinc-200">
              {compact ? <Upload className="h-5 w-5" /> : <FileSpreadsheet className="h-6 w-6" />}
            </span>
            <p className="mt-4 text-sm font-medium text-zinc-900">
              <span className="text-brand-700">Click to upload</span> or drag and drop
            </p>
            <p className="mt-1 text-xs text-zinc-500">
              {hint || <>CSV or Excel up to {MAX_UPLOAD_MB} MB · a date column plus item &amp; quantity, or one column per item</>}
            </p>
          </>
        )}
      </div>
      {error && <Alert title={errorTitle}>{error}</Alert>}
    </div>
  )
}
