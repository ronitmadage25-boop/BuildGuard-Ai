import type { ReactNode } from 'react'
import { Clock } from 'lucide-react'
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
    <Card className="p-8 max-w-3xl">
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] text-[#2563EB]">
          {icon}
        </div>
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-semibold text-[#0F172A]">{title}</h2>
            <Badge tone="warning">
              <Clock className="h-3 w-3" />
              {phase} — Development Placeholder
            </Badge>
          </div>
          <p className="mt-0.5 text-sm text-[#64748B]">{summary}</p>
        </div>
      </div>

      <div className="mt-6 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-5">
        <p className="text-xs font-semibold uppercase tracking-wider text-[#64748B]">
          Planned Capabilities (Not Yet Implemented)
        </p>
        <ul className="mt-3 space-y-2 text-sm text-[#0F172A]">
          {capabilities.map((cap) => (
            <li key={cap} className="flex items-start gap-2">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#2563EB]" />
              <span>{cap}</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-[#E2E8F0] pt-5">
        <p className="text-xs text-[#64748B]">
          No simulated metrics or placeholder records are displayed prior to backend
          integration.
        </p>
        <Link to="/employees">
          <Button variant="outline" size="sm">
            Go to Employee Management
          </Button>
        </Link>
      </div>
    </Card>
  )
}
