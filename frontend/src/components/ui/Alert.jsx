import { CircleAlert, CircleCheck, Info, TriangleAlert } from 'lucide-react'
import { cn } from '../../utils/cn'

const TONES = {
  error: ['border-rose-200 bg-rose-50 text-rose-800', CircleAlert],
  warning: ['border-amber-200 bg-amber-50 text-amber-900', TriangleAlert],
  info: ['border-sky-200 bg-sky-50 text-sky-900', Info],
  success: ['border-brand-200 bg-brand-50 text-brand-900', CircleCheck],
}

export default function Alert({ tone = 'error', title, children, className }) {
  const [style, Icon] = TONES[tone]
  return (
    <div role={tone === 'error' ? 'alert' : 'status'} className={cn('flex gap-3 rounded-xl border px-4 py-3 text-sm', style, className)}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0 space-y-1">
        {title && <p className="font-medium">{title}</p>}
        {children && <div className="text-[13px] leading-relaxed opacity-90">{children}</div>}
      </div>
    </div>
  )
}
