import { cn } from '../../utils/cn'

export function Card({ className, children, ...props }) {
  return (
    <section className={cn('rounded-2xl border border-zinc-200/80 bg-white shadow-card', className)} {...props}>
      {children}
    </section>
  )
}

export function CardHeader({ title, description, icon: Icon, actions, className }) {
  return (
    <header className={cn('flex items-start justify-between gap-4 border-b border-zinc-100 px-5 py-4', className)}>
      <div className="flex min-w-0 items-start gap-3">
        {Icon && (
          <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
            <Icon className="h-4 w-4" />
          </span>
        )}
        <div className="min-w-0">
          <h2 className="truncate text-sm font-semibold text-zinc-900">{title}</h2>
          {description && <p className="mt-0.5 text-xs text-zinc-500">{description}</p>}
        </div>
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </header>
  )
}

export function CardBody({ className, children }) {
  return <div className={cn('px-5 py-4', className)}>{children}</div>
}
