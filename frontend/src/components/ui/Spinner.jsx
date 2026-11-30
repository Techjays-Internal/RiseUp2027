import { LoaderCircle } from 'lucide-react'
import { cn } from '../../utils/cn'

export default function Spinner({ className, label }) {
  return (
    <span className="inline-flex items-center gap-2 text-zinc-500" role="status">
      <LoaderCircle className={cn('h-5 w-5 animate-spin', className)} />
      {label && <span className="text-sm">{label}</span>}
    </span>
  )
}

export function FullPageSpinner() {
  return (
    <div className="flex min-h-screen items-center justify-center">
      <Spinner className="h-6 w-6 text-brand-600" />
    </div>
  )
}
