import type { ReactNode } from 'react'
import { Clock, ShieldAlert, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Button } from '../components/ui/Button'
import { Badge, Card } from '../components/ui/Primitives'

export function ModulePlaceholderPage({
  title,
  phase,
  summary,
  capabilities,
  icon,
}: {
  title: string
  phase: string
  summary: string
  capabilities: string[]
  icon: ReactNode
}) {
  return (
    <div className="space-y-6 max-w-4xl">
      <Card className="p-6 sm:p-8 space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#E2E8F0] pb-5">
          <div className="flex items-start gap-3.5">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-[#2563EB] to-[#0B1F3A] text-white shadow-sm">
              {icon}
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-xl font-bold text-[#0F172A]">{title}</h2>
                <Badge tone="warning">
                  <Clock className="h-3 w-3" />
                  {phase} — Upcoming Feature
                </Badge>
              </div>
              <p className="mt-1 text-sm text-[#64748B]">{summary}</p>
            </div>
          </div>
          <Link to="/calls">
            <Button variant="outline" size="sm">
              Open Call Recordings
            </Button>
          </Link>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-[#E2E8F0] bg-[#F8FAFC] p-5 space-y-3">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#0F172A]">
              <Sparkles className="h-4 w-4 text-[#2563EB]" />
              Planned Phase 6 Pipeline
            </div>
            <ul className="space-y-2.5 text-sm text-[#0F172A]">
              {capabilities.map((cap) => (
                <li key={cap} className="flex items-start gap-2.5">
                  <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#2563EB]" />
                  <span>{cap}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="rounded-2xl border border-amber-200 bg-amber-50/40 p-5 space-y-3">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-900">
              <ShieldAlert className="h-4 w-4 text-amber-600" />
              Strict Anti-Fabrication Policy
            </div>
            <p className="text-xs leading-relaxed text-amber-900/90">
              BuildGuard AI never displays mock AI transcripts, invented risk scores, or synthetic fraud alerts prior to Phase 6 integration. Every recorded business call currently archived in PostgreSQL remains strictly Admin-only and ready for Phase 6 review.
            </p>
            <div className="rounded-xl border border-amber-200 bg-white px-3.5 py-2.5 text-xs text-[#64748B]">
              Recording Status Hook: <strong className="text-[#0F172A]">PENDING_PHASE_6</strong>
            </div>
          </div>
        </div>
      </Card>
    </div>
  )
}
