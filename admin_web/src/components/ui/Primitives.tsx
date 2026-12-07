import type { ReactNode } from 'react'

type BadgeTone = 'success' | 'warning' | 'error' | 'primary' | 'navy' | 'neutral'

const toneClasses: Record<BadgeTone, string> = {
  success: 'bg-emerald-50 text-emerald-700 border-emerald-200/80',
  warning: 'bg-amber-50 text-amber-700 border-amber-200/80',
  error: 'bg-red-50 text-red-700 border-red-200/80',
  primary: 'bg-blue-50 text-[#2563EB] border-blue-200/80',
  navy: 'bg-[#0F172A] text-white border-[#0F172A]',
  neutral: 'bg-slate-100 text-[#64748B] border-[#E2E8F0]',
}

export function Badge({
  tone = 'neutral',
  children,
  className = '',
}: {
  tone?: BadgeTone
  children: ReactNode
  className?: string
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold tracking-tight ${toneClasses[tone]} ${className}`}
    >
      {children}
    </span>
  )
}

export function Card({
  children,
  className = '',
  interactive = false,
}: {
  children: ReactNode
  className?: string
  interactive?: boolean
}) {
  return (
    <div
      className={`rounded-2xl border border-[#E2E8F0] bg-white shadow-card ${
        interactive
          ? 'transition-all duration-200 hover:-translate-y-0.5 hover:border-slate-300 hover:shadow-elevated'
          : ''
      } ${className}`}
    >
      {children}
    </div>
  )
}

export function Skeleton({ className = '' }: { className?: string }) {
  return (
    <div
      className={`skeleton-shimmer rounded-lg ${className}`}
      aria-hidden="true"
    />
  )
}
