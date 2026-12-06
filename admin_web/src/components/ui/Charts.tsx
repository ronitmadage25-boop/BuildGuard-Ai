import { LEAD_STATUS_META, LEAD_STATUS_ORDER } from '../../lib/format'

interface DonutSegment {
  label: string
  value: number
  color: string
}

export function InventoryDonutChart({
  available,
  onHold,
  reserved,
  booked,
  sold,
}: {
  available: number
  onHold: number
  reserved: number
  booked: number
  sold: number
}) {
  const segments: DonutSegment[] = [
    { label: 'Available', value: available, color: '#10B981' },
    { label: 'On Hold', value: onHold, color: '#F59E0B' },
    { label: 'Reserved', value: reserved, color: '#2563EB' },
    { label: 'Booked', value: booked, color: '#0F172A' },
    { label: 'Sold', value: sold, color: '#94A3B8' },
  ]
  const total = segments.reduce((acc, s) => acc + s.value, 0)
  const radius = 56
  const strokeWidth = 18
  const circumference = 2 * Math.PI * radius

  let cumulativeOffset = 0

  return (
    <div className="flex flex-col items-center gap-6 sm:flex-row">
      <div className="relative flex h-40 w-40 shrink-0 items-center justify-center">
        <svg viewBox="0 0 148 148" className="h-full w-full -rotate-90" role="img" aria-label="Property availability breakdown">
          <circle
            cx="74"
            cy="74"
            r={radius}
            fill="none"
            stroke="#F1F5F9"
            strokeWidth={strokeWidth}
          />
          {total > 0 &&
            segments.map((segment) => {
              if (segment.value === 0) return null
              const dashLength = (segment.value / total) * circumference
              const dashOffset = -cumulativeOffset
              cumulativeOffset += dashLength
              return (
                <circle
                  key={segment.label}
                  cx="74"
                  cy="74"
                  r={radius}
                  fill="none"
                  stroke={segment.color}
                  strokeWidth={strokeWidth}
                  strokeDasharray={`${dashLength} ${circumference - dashLength}`}
                  strokeDashoffset={dashOffset}
                  strokeLinecap="butt"
                />
              )
            })}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="text-2xl font-bold text-[#0F172A]">{total}</span>
          <span className="text-[11px] font-medium text-[#64748B]">Total Units</span>
        </div>
      </div>

      <div className="grid w-full grid-cols-2 gap-2.5 sm:grid-cols-1">
        {segments.map((seg) => {
          const pct = total > 0 ? Math.round((seg.value / total) * 100) : 0
          return (
            <div key={seg.label} className="flex items-center justify-between text-xs">
              <div className="flex items-center gap-2">
                <span
                  className="h-2.5 w-2.5 rounded-full shrink-0"
                  style={{ backgroundColor: seg.color }}
                />
                <span className="font-medium text-[#0F172A]">{seg.label}</span>
              </div>
              <span className="tabular-nums text-[#64748B]">
                <strong className="font-semibold text-[#0F172A]">{seg.value}</strong> ({pct}%)
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

export function LeadPipelineChart({
  leadsByStatus,
}: {
  leadsByStatus: Record<string, number>
}) {
  const counts = LEAD_STATUS_ORDER.map((status) => ({
    status,
    count: leadsByStatus[status] ?? 0,
    meta: LEAD_STATUS_META[status],
  }))
  const maxCount = Math.max(1, ...counts.map((c) => c.count))
  const totalLeads = counts.reduce((acc, c) => acc + c.count, 0)

  if (totalLeads === 0) {
    return (
      <div className="rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] px-4 py-8 text-center text-xs text-[#64748B]">
        No leads recorded yet. Lead funnel counts will appear as customers are added.
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {counts.map(({ status, count, meta }) => {
        const widthPct = Math.round((count / maxCount) * 100)
        return (
          <div key={status} className="space-y-1">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-[#0F172A]">{meta.label}</span>
              <span className="tabular-nums font-semibold text-[#0F172A]">{count}</span>
            </div>
            <div className="h-2.5 w-full overflow-hidden rounded-full bg-[#F1F5F9]">
              <div
                className="h-full rounded-full transition-all duration-300"
                style={{
                  width: `${count > 0 ? Math.max(widthPct, 4) : 0}%`,
                  backgroundColor: meta.color,
                }}
              />
            </div>
          </div>
        )
      })}
    </div>
  )
}
