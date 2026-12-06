import type { SelectHTMLAttributes, TextareaHTMLAttributes } from 'react'

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string
  error?: string
  hint?: string
}

export function Select({
  id,
  label,
  error,
  hint,
  className = '',
  children,
  ...props
}: SelectProps) {
  const errorId = error && id ? `${id}-error` : undefined
  const hintId = hint && id ? `${id}-hint` : undefined

  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-[#0F172A]">
        {label}
      </label>
      <select
        id={id}
        aria-invalid={Boolean(error)}
        aria-describedby={errorId || hintId}
        className={`block w-full rounded-lg border bg-white px-3.5 py-2.5 text-sm text-[#0F172A] transition-colors focus:outline-none focus:ring-2 ${
          error
            ? 'border-[#EF4444] focus:border-[#EF4444] focus:ring-[#EF4444]/20'
            : 'border-[#E2E8F0] focus:border-[#2563EB] focus:ring-[#2563EB]/20'
        } ${className}`}
        {...props}
      >
        {children}
      </select>
      {error && (
        <p id={errorId} role="alert" className="text-xs font-medium text-[#EF4444]">
          {error}
        </p>
      )}
      {!error && hint && (
        <p id={hintId} className="text-xs text-[#64748B]">
          {hint}
        </p>
      )}
    </div>
  )
}

interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string
  error?: string
  hint?: string
}

export function Textarea({
  id,
  label,
  error,
  hint,
  className = '',
  rows = 3,
  ...props
}: TextareaProps) {
  const errorId = error && id ? `${id}-error` : undefined
  const hintId = hint && id ? `${id}-hint` : undefined

  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-[#0F172A]">
        {label}
      </label>
      <textarea
        id={id}
        rows={rows}
        aria-invalid={Boolean(error)}
        aria-describedby={errorId || hintId}
        className={`block w-full rounded-lg border bg-white px-3.5 py-2.5 text-sm text-[#0F172A] placeholder:text-slate-400 transition-colors focus:outline-none focus:ring-2 ${
          error
            ? 'border-[#EF4444] focus:border-[#EF4444] focus:ring-[#EF4444]/20'
            : 'border-[#E2E8F0] focus:border-[#2563EB] focus:ring-[#2563EB]/20'
        } ${className}`}
        {...props}
      />
      {error && (
        <p id={errorId} role="alert" className="text-xs font-medium text-[#EF4444]">
          {error}
        </p>
      )}
      {!error && hint && (
        <p id={hintId} className="text-xs text-[#64748B]">
          {hint}
        </p>
      )}
    </div>
  )
}
