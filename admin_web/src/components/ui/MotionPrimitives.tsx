import { useEffect, useState, type ReactNode } from 'react'
import { motion, useReducedMotion } from 'motion/react'

export function PageTransition({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  const reduced = useReducedMotion()
  return (
    <motion.div
      initial={reduced ? false : { opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
      className={className}
    >
      {children}
    </motion.div>
  )
}

export function StaggerSection({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  const reduced = useReducedMotion()
  return (
    <motion.div
      initial={reduced ? false : 'hidden'}
      animate="visible"
      variants={{
        hidden: {},
        visible: {
          transition: {
            staggerChildren: 0.045,
          },
        },
      }}
      className={className}
    >
      {children}
    </motion.div>
  )
}

export function StaggerCard({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  const reduced = useReducedMotion()
  return (
    <motion.div
      variants={
        reduced
          ? undefined
          : {
              hidden: { opacity: 0, y: 10 },
              visible: {
                opacity: 1,
                y: 0,
                transition: { duration: 0.24, ease: [0.22, 1, 0.36, 1] },
              },
            }
      }
      className={className}
    >
      {children}
    </motion.div>
  )
}

export function NumberTicker({
  value,
  formatter,
  durationMs = 520,
}: {
  value: number
  formatter?: (n: number) => string
  durationMs?: number
}) {
  const reduced = useReducedMotion()
  const [display, setDisplay] = useState(value)

  useEffect(() => {
    if (reduced || durationMs <= 0) {
      return
    }
    let raf = 0
    const start = performance.now()
    const from = 0

    const step = (now: number) => {
      const elapsed = now - start
      const progress = Math.min(1, elapsed / durationMs)
      const eased = 1 - Math.pow(1 - progress, 3)
      setDisplay(from + (value - from) * eased)
      if (progress < 1) {
        raf = requestAnimationFrame(step)
      } else {
        setDisplay(value)
      }
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [value, durationMs, reduced])

  const shown = reduced || durationMs <= 0 ? value : display
  const formatted = formatter ? formatter(shown) : Math.round(shown).toLocaleString('en-IN')
  return <span className="tabular-nums">{formatted}</span>
}

export function AnimatedProgressBar({
  percent,
  colorClass = 'bg-gradient-to-r from-[#2563EB] to-[#3B82F6]',
  heightClass = 'h-2.5',
}: {
  percent: number
  colorClass?: string
  heightClass?: string
}) {
  const reduced = useReducedMotion()
  const clamped = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0))
  return (
    <div className={`w-full overflow-hidden rounded-full bg-slate-100 ${heightClass}`}>
      <motion.div
        initial={reduced ? { width: `${clamped}%` } : { width: 0 }}
        animate={{ width: `${clamped}%` }}
        transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
        className={`h-full rounded-full ${colorClass}`}
      />
    </div>
  )
}
