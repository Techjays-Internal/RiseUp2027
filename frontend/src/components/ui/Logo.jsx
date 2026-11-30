import { Sunrise } from 'lucide-react'
import { APP_NAME } from '../../constants'
import { cn } from '../../utils/cn'

export default function Logo({ className, inverted = false }) {
  return (
    <span className={cn('inline-flex items-center gap-2.5', className)}>
      <span
        className={cn(
          'flex h-8 w-8 items-center justify-center rounded-lg',
          inverted ? 'bg-white/15 text-white ring-1 ring-white/25' : 'bg-brand-600 text-white',
        )}
      >
        <Sunrise className="h-4 w-4" />
      </span>
      <span className={cn('text-[15px] font-semibold tracking-tight', inverted ? 'text-white' : 'text-zinc-900')}>
        {APP_NAME}
      </span>
    </span>
  )
}
