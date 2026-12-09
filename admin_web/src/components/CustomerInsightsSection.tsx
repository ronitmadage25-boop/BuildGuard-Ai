import {
  Building2,
  CalendarCheck,
  ExternalLink,
  Home,
  IndianRupee,
  Sparkles,
  Users,
} from 'lucide-react'

import { HorizontalCountBarChart } from './AiIntelligenceCharts'
import { Button } from './ui/Button'
import { AlertBanner, EmptyState } from './ui/Feedback'
import { Badge, Card, Skeleton } from './ui/Primitives'
import { formatDateTime, formatINR } from '../lib/format'
import type { CustomerInsightsResponse } from '../types/api'

export function CustomerInsightsSection({
  data,
  loading,
  onViewConversation,
}: {
  data: CustomerInsightsResponse | null
  loading: boolean
  onViewConversation: (params: {
    recordingId: string
    businessCallId: string | null
    sourceType: string
  }) => void
}) {
  if (loading && !data) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((k) => (
            <Skeleton key={k} className="h-24 w-full" />
          ))}
        </div>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Skeleton className="h-64 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      </div>
    )
  }

  if (!data || data.analyzed_conversations_count === 0) {
    return (
      <Card className="p-8">
        <EmptyState
          icon={<Users className="h-6 w-6 text-[#2563EB]" />}
          title="No Customer Insights Available Yet"
          description="Structured buyer preferences, budgets, discussed projects, and site-visit signals appear automatically once business conversations finish analysis."
        />
      </Card>
    )
  }

  return (
    <div className="space-y-6">
      <AlertBanner tone="info" title="Advisory Customer Intelligence">
        {data.advisory_note}
      </AlertBanner>

      {/* Summary KPI Row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#64748B]">
            <span className="font-semibold">Analyzed Conversations</span>
            <Sparkles className="h-4 w-4 text-[#2563EB]" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
            {data.analyzed_conversations_count}
          </p>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#64748B]">
            <span className="font-semibold">Property Requirements Captured</span>
            <Home className="h-4 w-4 text-[#10B981]" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
            {data.conversations_with_requirements_count}
          </p>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#64748B]">
            <span className="font-semibold">Customer Budgets Discussed</span>
            <IndianRupee className="h-4 w-4 text-[#F59E0B]" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
            {data.conversations_with_budget_count}
          </p>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-[#64748B]">
            <span className="font-semibold">Booking &amp; Site-Visit Signals</span>
            <CalendarCheck className="h-4 w-4 text-[#2563EB]" />
          </div>
          <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
            {data.booking_or_site_visit_signals_count}
          </p>
        </Card>
      </div>

      {/* Aggregate Visualizations */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card className="p-5 space-y-3">
          <div>
            <h3 className="text-sm font-bold text-[#0F172A]">
              Most Discussed Property Configurations
            </h3>
            <p className="text-xs text-[#64748B]">
              Unit types and BHK formats mentioned during customer calls.
            </p>
          </div>
          <HorizontalCountBarChart
            data={data.configurations_distribution}
            barColor="#2563EB"
            emptyText="No structured BHK configuration mentions extracted yet."
          />
        </Card>

        <Card className="p-5 space-y-3">
          <div>
            <h3 className="text-sm font-bold text-[#0F172A]">
              Customer Budget Ranges
            </h3>
            <p className="text-xs text-[#64748B]">
              Distribution of stated buyer budgets (kept separate from salesperson quotes).
            </p>
          </div>
          <HorizontalCountBarChart
            data={data.budget_ranges_distribution}
            barColor="#10B981"
            emptyText="No stated customer budgets extracted yet."
          />
        </Card>

        <Card className="p-5 space-y-3">
          <div>
            <h3 className="text-sm font-bold text-[#0F172A]">
              Frequently Discussed Projects
            </h3>
            <p className="text-xs text-[#64748B]">
              Projects referenced in customer conversations and property matches.
            </p>
          </div>
          <HorizontalCountBarChart
            data={data.projects_distribution}
            barColor="#0B1F3A"
            emptyText="No specific projects identified in conversations yet."
          />
        </Card>

        <Card className="p-5 space-y-3">
          <div>
            <h3 className="text-sm font-bold text-[#0F172A]">
              Common Customer Requirements
            </h3>
            <p className="text-xs text-[#64748B]">
              Amenities, floor preferences, parking, and purchase needs raised on calls.
            </p>
          </div>
          <HorizontalCountBarChart
            data={data.requirements_distribution}
            barColor="#F59E0B"
            emptyText="No detailed requirement tags extracted yet."
          />
        </Card>
      </div>

      {/* Per-Conversation Customer Breakdown */}
      <Card className="p-5 space-y-4">
        <div>
          <h3 className="text-sm font-bold text-[#0F172A]">
            Recent Conversation Requirements &amp; Next Steps
          </h3>
          <p className="text-xs text-[#64748B]">
            Review customer budgets, project preferences, and follow-up discussions before updating CRM records manually.
          </p>
        </div>

        <div className="space-y-3">
          {data.items.map((item) => (
            <div
              key={item.recording_id}
              className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC]/60 p-4 space-y-2.5"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-bold text-[#0F172A]">
                      {item.customer_name || 'Unlinked Customer'}
                    </span>
                    {item.preferred_bhk && (
                      <Badge tone="primary">{item.preferred_bhk}</Badge>
                    )}
                    {item.site_visit_discussed && (
                      <Badge tone="success">Site Visit Discussed</Badge>
                    )}
                    {item.booking_interest && (
                      <Badge tone="warning">Booking Interest</Badge>
                    )}
                    {item.is_simulated_call && (
                      <Badge tone="neutral">Simulated Call</Badge>
                    )}
                    {item.source_type === 'MANUAL_UPLOAD' && (
                      <Badge tone="neutral">Historical Upload</Badge>
                    )}
                  </div>
                  <p className="mt-0.5 text-xs text-[#64748B]">
                    Salesperson: <strong className="text-[#0F172A]">{item.employee_name || 'Unassigned'}</strong> ·{' '}
                    {formatDateTime(item.recorded_at)}
                  </p>
                </div>

                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  leftIcon={<ExternalLink className="h-3.5 w-3.5" />}
                  onClick={() =>
                    onViewConversation({
                      recordingId: item.recording_id,
                      businessCallId: item.business_call_id,
                      sourceType: item.source_type,
                    })
                  }
                >
                  View Conversation
                </Button>
              </div>

              {item.conversation_summary && (
                <p className="text-xs text-[#334155] leading-relaxed">
                  {item.conversation_summary}
                </p>
              )}

              <div className="flex flex-wrap gap-3 text-xs">
                {(item.mentioned_budget_inr || item.mentioned_budget_text) && (
                  <span className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1 text-[#0F172A]">
                    <IndianRupee className="h-3.5 w-3.5 text-[#10B981]" />
                    <strong>Budget:</strong>{' '}
                    {item.mentioned_budget_inr
                      ? formatINR(item.mentioned_budget_inr)
                      : item.mentioned_budget_text}
                  </span>
                )}
                {item.discussed_projects.length > 0 && (
                  <span className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1 text-[#0F172A]">
                    <Building2 className="h-3.5 w-3.5 text-[#2563EB]" />
                    <strong>Projects:</strong> {item.discussed_projects.join(', ')}
                  </span>
                )}
              </div>

              {item.discussed_requirements.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {item.discussed_requirements.map((req, i) => (
                    <span
                      key={i}
                      className="rounded-md bg-white px-2 py-0.5 text-[11px] font-medium text-[#475569] border border-[#E2E8F0]"
                    >
                      {req}
                    </span>
                  ))}
                </div>
              )}

              {item.follow_up_commitments.length > 0 && (
                <div className="rounded-lg border border-blue-200 bg-blue-50/50 px-3 py-2 text-[11px] text-blue-950">
                  <strong>Follow-up Commitments Mentioned:</strong>{' '}
                  {item.follow_up_commitments.join(' · ')}
                </div>
              )}
            </div>
          ))}
        </div>
      </Card>
    </div>
  )
}
