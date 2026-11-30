import { ChevronDown, FileSpreadsheet, Plus } from 'lucide-react'
import Button from '../ui/Button.jsx'

export default function DatasetPicker({ datasets, selectedId, onSelect, onUploadClick }) {
  return (
    <div className="flex items-center gap-2">
      <div className="relative">
        <FileSpreadsheet className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-400" />
        <select
          value={selectedId || ''}
          onChange={(e) => onSelect(e.target.value)}
          className="h-10 max-w-[16rem] appearance-none truncate rounded-lg border-0 bg-white py-0 pr-9 pl-9 text-sm font-medium text-zinc-800 shadow-sm ring-1 ring-zinc-300 ring-inset focus:ring-2 focus:ring-brand-600 focus:outline-none"
          aria-label="Choose a sales file"
        >
          {datasets.map((d) => (
            <option key={d.id} value={d.id}>
              {d.filename}
              {d.status === 'cleaning' ? ' · cleaning…' : d.status === 'failed' ? ' · failed' : ` · ${d.days}d`}
            </option>
          ))}
        </select>
        <ChevronDown className="pointer-events-none absolute top-1/2 right-3 h-4 w-4 -translate-y-1/2 text-zinc-400" />
      </div>
      <Button variant="secondary" leftIcon={Plus} onClick={onUploadClick}>
        <span className="hidden sm:inline">Upload</span>
      </Button>
    </div>
  )
}
