import { forwardRef } from 'react'
import { cn } from '../../utils/cn'

const base =
  'block w-full rounded-lg border-0 bg-white px-3 text-sm text-zinc-900 shadow-sm ring-1 ring-inset ring-zinc-300 ' +
  'placeholder:text-zinc-400 focus:ring-2 focus:ring-inset focus:ring-brand-600 focus:outline-none ' +
  'disabled:cursor-not-allowed disabled:bg-zinc-50 disabled:text-zinc-500'

export const Input = forwardRef(function Input({ className, icon: Icon, invalid, ...props }, ref) {
  return (
    <div className="relative">
      {Icon && <Icon className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-zinc-400" />}
      <input
        ref={ref}
        className={cn(base, 'h-10', Icon && 'pl-9', invalid && 'ring-rose-400 focus:ring-rose-500', className)}
        {...props}
      />
    </div>
  )
})

export const Textarea = forwardRef(function Textarea({ className, ...props }, ref) {
  return <textarea ref={ref} className={cn(base, 'py-2.5', className)} {...props} />
})

export function Field({ label, hint, error, htmlFor, children }) {
  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={htmlFor} className="block text-sm font-medium text-zinc-800">
          {label}
        </label>
      )}
      {children}
      {error ? (
        <p className="text-xs text-rose-600">{error}</p>
      ) : (
        hint && <p className="text-xs text-zinc-500">{hint}</p>
      )}
    </div>
  )
}
