import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { LEAD_STATUS_META, LEAD_STATUS_ORDER } from '../../lib/format'

const LEAD_STAGE_HEX: Record<string, string> = {
  NEW: '#2563EB',
  CONTACTED: '#3B82F6',
  SITE_VISIT: '#8B5CF6',
  NEGOTIATION: '#F59E0B',
  CONVERTED: '#10B981',
  LOST: '#94A3B8',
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
  const segments = [
    { name: 'Available', value: available, color: '#10B981' },
    { name: 'On Hold', value: onHold, color: '#F59E0B' },
    { name: 'Reserved', value: reserved, color: '#3B82F6' },
    { name: 'Booked', value: booked, color: '#0B1F3A' },
    { name: 'Sold', value: sold, color: '#94A3B8' },
  ]
  const total = segments.reduce((acc, s) => acc + s.value, 0)
  const nonZero = segments.filter((s) => s.value > 0)

  return (
    <div className="flex flex-col items-center gap-5 sm:flex-row">
      <div className="relative h-44 w-44 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={total > 0 ? nonZero : [{ name: 'Empty', value: 1, color: '#F1F5F9' }]}
              dataKey="value"
              nameKey="name"
              cx="50%"
              cy="50%"
              innerRadius={52}
              outerRadius={74}
              paddingAngle={total > 0 ? 3 : 0}
              stroke="none"
              isAnimationActive
              animationDuration={550}
            >
              {(total > 0 ? nonZero : [{ name: 'Empty', value: 1, color: '#F1F5F9' }]).map((seg) => (
                <Cell key={seg.name} fill={seg.color} />
              ))}
            </Pie>
            {total > 0 && (
              <Tooltip
                formatter={(val) => [`${val} units`, 'Units']}
                contentStyle={{
                  borderRadius: 10,
                  border: '1px solid #E2E8F0',
                  fontSize: 12,
                  boxShadow: '0 4px 14px rgba(15,23,42,0.08)',
                }}
              />
            )}
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="text-2xl font-bold tabular-nums text-[#0F172A]">{total}</span>
          <span className="text-[11px] font-medium text-[#64748B]">Total Units</span>
        </div>
      </div>

      <div className="grid w-full grid-cols-2 gap-2.5 sm:grid-cols-1">
        {segments.map((seg) => {
          const pct = total > 0 ? Math.round((seg.value / total) * 100) : 0
          return (
            <div key={seg.name} className="flex items-center justify-between text-xs">
              <div className="flex items-center gap-2">
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{ backgroundColor: seg.color }}
                />
                <span className="font-medium text-[#0F172A]">{seg.name}</span>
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
  const data = LEAD_STATUS_ORDER.map((status) => ({
    status,
    name: LEAD_STATUS_META[status].label,
    count: leadsByStatus[status] ?? 0,
    color: LEAD_STAGE_HEX[status] || '#2563EB',
  }))
  const totalLeads = data.reduce((acc, c) => acc + c.count, 0)

  if (totalLeads === 0) {
    return (
      <div className="rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] px-4 py-8 text-center text-xs text-[#64748B]">
        No leads recorded yet. Lead funnel metrics will appear automatically as customers are added.
      </div>
    )
  }

  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 12, left: -18, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
          <XAxis
            dataKey="name"
            tick={{ fontSize: 11, fill: '#64748B' }}
            axisLine={{ stroke: '#E2E8F0' }}
            tickLine={false}
          />
          <YAxis
            allowDecimals={false}
            tick={{ fontSize: 11, fill: '#64748B' }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            cursor={{ fill: '#F8FAFC' }}
            formatter={(value) => [`${value} leads`, 'Pipeline']}
            contentStyle={{
              borderRadius: 10,
              border: '1px solid #E2E8F0',
              fontSize: 12,
              boxShadow: '0 4px 14px rgba(15,23,42,0.08)',
            }}
          />
          <Bar dataKey="count" radius={[6, 6, 0, 0]} maxBarSize={40} isAnimationActive animationDuration={550}>
            {data.map((entry) => (
              <Cell key={entry.status} fill={entry.color} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function ProjectProgressBarChart({
  projects,
}: {
  projects: Array<{ name: string; progress: number }>
}) {
  if (projects.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] px-4 py-8 text-center text-xs text-[#64748B]">
        No active construction projects available yet.
      </div>
    )
  }

  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={projects}
          layout="vertical"
          margin={{ top: 6, right: 20, left: 10, bottom: 6 }}
        >
          <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#E2E8F0" />
          <XAxis
            type="number"
            domain={[0, 100]}
            tickFormatter={(v) => `${v}%`}
            tick={{ fontSize: 11, fill: '#64748B' }}
            axisLine={{ stroke: '#E2E8F0' }}
            tickLine={false}
          />
          <YAxis
            type="category"
            dataKey="name"
            width={110}
            tick={{ fontSize: 11, fill: '#0F172A', fontWeight: 500 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            formatter={(val) => [`${val}%`, 'Overall Progress']}
            contentStyle={{
              borderRadius: 10,
              border: '1px solid #E2E8F0',
              fontSize: 12,
            }}
          />
          <Bar
            dataKey="progress"
            fill="#2563EB"
            radius={[0, 6, 6, 0]}
            maxBarSize={24}
            isAnimationActive
            animationDuration={550}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
