import {
  Area,
  AreaChart,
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

import type {
  ChartCountItem,
  ChartDateSeriesPoint,
  EmployeeCallContextRow,
  StageDurationStat,
} from '../types/api'

const STAGE_SHORT_NAMES: Record<string, string> = {
  AUDIO_VALIDATION: 'Audio Check',
  TRANSCRIPTION: 'Transcription',
  SPEAKER_DIARIZATION: 'Speakers',
  TRANSCRIPT_QUALITY: 'Quality',
  CONVERSATION_ANALYSIS: 'Risk Review',
  PROPERTY_MATCHING: 'Matching',
  PRICE_VERIFICATION: 'Pricing',
  REPORT_GENERATION: 'Summary',
}

const PIE_PALETTE = ['#2563EB', '#F59E0B', '#EF4444', '#10B981', '#8B5CF6', '#64748B']

export function AnalysisVolumeTrendChart({ data }: { data: ChartDateSeriesPoint[] }) {
  if (!data.length) {
    return (
      <div className="flex h-52 items-center justify-center rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] text-xs text-[#64748B]">
        No analyzed recordings in the selected date window yet.
      </div>
    )
  }
  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
          <defs>
            <linearGradient id="aiVolBlue" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#2563EB" stopOpacity={0.28} />
              <stop offset="95%" stopColor="#2563EB" stopOpacity={0.02} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
          <XAxis dataKey="date" tick={{ fill: '#64748B', fontSize: 11 }} axisLine={false} tickLine={false} />
          <YAxis allowDecimals={false} tick={{ fill: '#64748B', fontSize: 11 }} axisLine={false} tickLine={false} />
          <Tooltip
            contentStyle={{ borderRadius: 10, border: '1px solid #E2E8F0', fontSize: 12 }}
          />
          <Area
            type="monotone"
            dataKey="recordings_analyzed"
            name="Analyzed Conversations"
            stroke="#2563EB"
            strokeWidth={2}
            fill="url(#aiVolBlue)"
          />
          <Area
            type="monotone"
            dataKey="conversations_requiring_review"
            name="Requiring Review"
            stroke="#F59E0B"
            strokeWidth={2}
            fill="transparent"
          />
          <Area
            type="monotone"
            dataKey="completed_reviews"
            name="Completed Reviews"
            stroke="#10B981"
            strokeWidth={2}
            fill="transparent"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}

export function HorizontalCountBarChart({
  data,
  barColor = '#2563EB',
  emptyText = 'No recorded events yet.',
}: {
  data: ChartCountItem[]
  barColor?: string
  emptyText?: string
}) {
  const clean = data.filter((d) => d.count > 0)
  if (!clean.length) {
    return (
      <div className="flex h-52 items-center justify-center rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] text-xs text-[#64748B]">
        {emptyText}
      </div>
    )
  }
  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={clean} layout="vertical" margin={{ top: 4, right: 16, left: 10, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#E2E8F0" />
          <XAxis type="number" allowDecimals={false} tick={{ fill: '#64748B', fontSize: 11 }} axisLine={false} tickLine={false} />
          <YAxis
            type="category"
            dataKey="label"
            width={130}
            tick={{ fill: '#0F172A', fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip contentStyle={{ borderRadius: 10, border: '1px solid #E2E8F0', fontSize: 12 }} />
          <Bar dataKey="count" name="Count" radius={[0, 6, 6, 0]} maxBarSize={20} fill={barColor} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function ReviewStatusDonutChart({ data }: { data: ChartCountItem[] }) {
  const nonZero = data.filter((d) => d.count > 0)
  const total = nonZero.reduce((acc, d) => acc + d.count, 0)

  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row">
      <div className="relative h-44 w-44 shrink-0">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={total > 0 ? nonZero : [{ label: 'None', count: 1 }]}
              dataKey="count"
              nameKey="label"
              cx="50%"
              cy="50%"
              innerRadius={48}
              outerRadius={70}
              paddingAngle={total > 0 ? 3 : 0}
              stroke="none"
            >
              {(total > 0 ? nonZero : [{ label: 'None', count: 1 }]).map((seg, i) => (
                <Cell
                  key={seg.label}
                  fill={total > 0 ? PIE_PALETTE[i % PIE_PALETTE.length] : '#F1F5F9'}
                />
              ))}
            </Pie>
            {total > 0 && (
              <Tooltip contentStyle={{ borderRadius: 10, border: '1px solid #E2E8F0', fontSize: 12 }} />
            )}
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-xl font-bold tabular-nums text-[#0F172A]">{total}</span>
          <span className="text-[10px] font-medium text-[#64748B]">Total Items</span>
        </div>
      </div>
      <div className="grid w-full grid-cols-1 gap-2">
        {nonZero.length === 0 ? (
          <p className="text-xs text-[#64748B]">No findings recorded in this window.</p>
        ) : (
          nonZero.map((seg, i) => (
            <div key={seg.label} className="flex items-center justify-between text-xs">
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{ backgroundColor: PIE_PALETTE[i % PIE_PALETTE.length] }}
                />
                <span className="truncate font-medium text-[#0F172A]">{seg.label}</span>
              </div>
              <span className="font-semibold tabular-nums text-[#0F172A]">{seg.count}</span>
            </div>
          ))
        )}
      </div>
    </div>
  )
}

export function StageDurationBarChart({ data }: { data: StageDurationStat[] }) {
  if (!data.length) {
    return (
      <div className="flex h-52 items-center justify-center rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] text-xs text-[#64748B]">
        Stage duration timings appear after automated pipelines execute.
      </div>
    )
  }
  const formatted = data.map((d) => ({
    name: STAGE_SHORT_NAMES[d.stage_name] ?? d.stage_name,
    seconds: d.average_duration_seconds,
    samples: d.sample_count,
  }))
  return (
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={formatted} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
          <XAxis dataKey="name" tick={{ fill: '#64748B', fontSize: 11 }} axisLine={false} tickLine={false} />
          <YAxis tick={{ fill: '#64748B', fontSize: 11 }} axisLine={false} tickLine={false} />
          <Tooltip
            formatter={(val) => [`${val}s`, 'Avg Duration']}
            contentStyle={{ borderRadius: 10, border: '1px solid #E2E8F0', fontSize: 12 }}
          />
          <Bar dataKey="seconds" fill="#0B1F3A" radius={[6, 6, 0, 0]} maxBarSize={28} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function EmployeeCallContextTable({ rows }: { rows: EmployeeCallContextRow[] }) {
  if (!rows.length) {
    return (
      <p className="text-xs text-[#64748B]">
        No employee-linked recordings have been ingested yet.
      </p>
    )
  }
  return (
    <div className="space-y-2">
      <p className="text-[11px] text-[#64748B]">
        Factual volume context only: employees with more recorded calls naturally accumulate more review items. All findings require human review.
      </p>
      <div className="overflow-x-auto rounded-xl border border-[#E2E8F0]">
        <table className="min-w-full divide-y divide-[#E2E8F0] text-xs">
          <thead className="bg-[#F8FAFC] text-[#475569]">
            <tr>
              <th className="px-3 py-2 text-left font-semibold">Employee</th>
              <th className="px-3 py-2 text-right font-semibold">Recorded Calls</th>
              <th className="px-3 py-2 text-right font-semibold">Pending Reviews</th>
              <th className="px-3 py-2 text-right font-semibold">Confirmed Findings</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E2E8F0] bg-white">
            {rows.map((r) => (
              <tr key={r.employee_id}>
                <td className="px-3 py-2 font-medium text-[#0F172A]">{r.employee_name}</td>
                <td className="px-3 py-2 text-right tabular-nums text-[#334155]">
                  {r.recorded_calls_count}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-amber-700 font-semibold">
                  {r.pending_review_findings_count}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-rose-700 font-semibold">
                  {r.confirmed_findings_count}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
