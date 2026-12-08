import { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Building2,
  CheckCircle2,
  ClipboardCheck,
  Database,
  FolderKanban,
  HardHat,
  IndianRupee,
  PhoneCall,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Users,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import { getProjectShowcaseImage, heroResidenceImg } from '../assets'
import { Button } from '../components/ui/Button'
import {
  InventoryDonutChart,
  LeadPipelineChart,
  ProjectProgressBarChart,
} from '../components/ui/Charts'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import {
  AnimatedProgressBar,
  NumberTicker,
  StaggerCard,
  StaggerSection,
} from '../components/ui/MotionPrimitives'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import { useAuth } from '../context/useAuth'
import {
  ApiError,
  auditLogsApi,
  dashboardApi,
  projectsApi,
  systemApi,
  transcriptionApi,
} from '../lib/api'
import {
  formatDateTime,
  formatINR,
  formatINRCompact,
  formatStatusLabel,
  PROJECT_STATUS_META,
  toNumber,
} from '../lib/format'
import type {
  AdminDashboardSummary,
  AuditLogItem,
  ProjectItem,
  ReadinessResponse,
  UnifiedIntelligenceOverviewResponse,
} from '../types/api'

export function OverviewPage() {
  const { user } = useAuth()
  const [summary, setSummary] = useState<AdminDashboardSummary | null>(null)
  const [aiOverview, setAiOverview] =
    useState<UnifiedIntelligenceOverviewResponse | null>(null)
  const [projects, setProjects] = useState<ProjectItem[]>([])
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([])
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [readinessError, setReadinessError] = useState<string | null>(null)

  const fetchDashboardData = useCallback(async () => {
    try {
      const [summaryRes, projectsRes, logsRes] = await Promise.all([
        dashboardApi.summary(),
        projectsApi.list({ page: 1, page_size: 6 }),
        auditLogsApi.list({ page: 1, page_size: 8 }),
      ])
      setSummary(summaryRes)
      setProjects(projectsRes.items)
      setAuditLogs(logsRes.items)
      setError(null)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to load dashboard analytics from server.',
      )
    } finally {
      setLoading(false)
    }

    try {
      const ready = await systemApi.readiness()
      setReadiness(ready)
      setReadinessError(null)
    } catch (err) {
      setReadinessError(
        err instanceof ApiError ? err.message : 'Database readiness check failed.',
      )
    }
  }, [])

  const loadDashboard = useCallback(async () => {
    setLoading(true)
    await fetchDashboardData()
  }, [fetchDashboardData])

  useEffect(() => {
    let active = true
    Promise.all([
      dashboardApi.summary(),
      projectsApi.list({ page: 1, page_size: 6 }),
      auditLogsApi.list({ page: 1, page_size: 8 }),
    ])
      .then(([summaryRes, projectsRes, logsRes]) => {
        if (!active) return
        setSummary(summaryRes)
        setProjects(projectsRes.items)
        setAuditLogs(logsRes.items)
        setError(null)
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load dashboard analytics from server.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    systemApi
      .readiness()
      .then((ready) => {
        if (!active) return
        setReadiness(ready)
        setReadinessError(null)
      })
      .catch((err) => {
        if (!active) return
        setReadinessError(
          err instanceof ApiError ? err.message : 'Database readiness check failed.',
        )
      })

    transcriptionApi
      .getIntelligenceOverview()
      .then((ai) => {
        if (active) setAiOverview(ai)
      })
      .catch(() => {
        // Non-blocking AI summary refresh
      })

    return () => {
      active = false
    }
  }, [])

  const bookedAndSoldCount =
    (summary?.booked_units ?? 0) + (summary?.sold_units ?? 0)
  const avgProgress = toNumber(summary?.average_construction_progress_percent)
  const bookedValueNum = toNumber(summary?.booked_property_value_inr)

  return (
    <div className="space-y-6">
      {/* Executive Hero Banner */}
      <div className="relative overflow-hidden rounded-2xl border border-slate-800/40 bg-gradient-to-br from-[#0B1F3A] via-[#0F172A] to-[#1E3A8A] p-6 text-white shadow-elevated">
        <img
          src={heroResidenceImg}
          alt=""
          aria-hidden="true"
          className="pointer-events-none absolute right-0 top-0 h-full w-80 object-cover opacity-15"
        />
        <div className="relative z-10 flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-2 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-0.5 text-xs font-semibold text-blue-200 ring-1 ring-white/15">
                <ShieldCheck className="h-3.5 w-3.5 text-[#3B82F6]" strokeWidth={1.8} />
                Authenticated Admin Session
              </span>
              <span className="inline-flex items-center rounded-full bg-white/10 px-2.5 py-0.5 text-xs font-medium text-slate-200">
                {user?.company.slug}
              </span>
              {readiness && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-xs font-semibold text-emerald-200 ring-1 ring-emerald-400/30">
                  <Database className="h-3 w-3" />
                  PostgreSQL Connected
                </span>
              )}
            </div>
            <h2 className="text-2xl font-bold tracking-tight text-white">
              Welcome back, {user?.profile?.full_name || user?.email}
            </h2>
            <p className="text-xs sm:text-sm text-slate-300 leading-relaxed">
              Portfolio intelligence &amp; compliance control for{' '}
              <span className="font-semibold text-white">{user?.company.name}</span>.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <Button
              variant="outline"
              size="sm"
              className="border-white/20 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              onClick={() => void loadDashboard()}
              isLoading={loading}
            >
              Refresh
            </Button>
            <Link to="/bookings">
              <Button
                variant="outline"
                size="sm"
                className="border-white/20 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              >
                Review Bookings
                {summary && summary.pending_booking_approvals > 0
                  ? ` (${summary.pending_booking_approvals})`
                  : ''}
              </Button>
            </Link>
            <Link to="/projects">
              <Button size="sm" leftIcon={<FolderKanban className="h-4 w-4" />}>
                Manage Projects
              </Button>
            </Link>
          </div>
        </div>
      </div>

      {error && (
        <AlertBanner
          tone="error"
          title="Could not load dashboard summary"
          action={
            <Button size="sm" variant="outline" onClick={() => void loadDashboard()}>
              Retry
            </Button>
          }
        >
          {error}
        </AlertBanner>
      )}

      {readinessError && (
        <AlertBanner tone="warning" title="Database Readiness Check">
          {readinessError}
        </AlertBanner>
      )}

      {/* Primary KPI Grid */}
      <section aria-label="Portfolio Metrics">
        {loading ? (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 6 }).map((_, idx) => (
              <Card key={idx} className="p-5 space-y-3">
                <Skeleton className="h-4 w-32" />
                <Skeleton className="h-8 w-24" />
                <Skeleton className="h-3 w-40" />
              </Card>
            ))}
          </div>
        ) : (
          <StaggerSection className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            <StaggerCard>
              <KpiCard
                label="Booked Property Value"
                rawValue={bookedValueNum}
                formatter={(n) => formatINRCompact(n)}
                helper={`Collected receipts: ${formatINR(summary?.collected_revenue_inr)}`}
                icon={<IndianRupee className="h-4 w-4 text-white" />}
                iconBg="bg-gradient-to-br from-[#2563EB] to-[#1D4ED8]"
                highlight
                to="/reports"
              />
            </StaggerCard>
            <StaggerCard>
              <KpiCard
                label="Total Projects"
                rawValue={summary?.total_projects ?? 0}
                helper={`${summary?.published_projects ?? 0} published for sales team`}
                icon={<FolderKanban className="h-4 w-4 text-[#2563EB]" />}
                iconBg="bg-blue-50"
                to="/projects"
              />
            </StaggerCard>
            <StaggerCard>
              <KpiCard
                label="Available Properties"
                rawValue={summary?.available_units ?? 0}
                helper={`Out of ${summary?.total_units ?? 0} units (${summary?.on_hold_units ?? 0} on hold)`}
                icon={<Building2 className="h-4 w-4 text-[#10B981]" />}
                iconBg="bg-emerald-50"
                to="/inventory"
              />
            </StaggerCard>
            <StaggerCard>
              <KpiCard
                label="Booked & Sold Units"
                rawValue={bookedAndSoldCount}
                helper={`${summary?.booked_units ?? 0} booked, ${summary?.sold_units ?? 0} sold · ${summary?.reserved_units ?? 0} reserved`}
                icon={<CheckCircle2 className="h-4 w-4 text-[#0F172A]" />}
                iconBg="bg-slate-100"
                to="/inventory"
              />
            </StaggerCard>
            <StaggerCard>
              <KpiCard
                label="Active Sales Leads"
                rawValue={summary?.active_leads ?? 0}
                helper={`${summary?.total_customers ?? 0} customers · ${summary?.overdue_follow_ups ?? 0} overdue`}
                icon={<Users className="h-4 w-4 text-[#2563EB]" />}
                iconBg="bg-blue-50"
                tone={(summary?.overdue_follow_ups ?? 0) > 0 ? 'warning' : 'default'}
                to="/leads"
              />
            </StaggerCard>
            <StaggerCard>
              <KpiCard
                label="Pending Booking Approvals"
                rawValue={summary?.pending_booking_approvals ?? 0}
                helper={`Pending value: ${formatINRCompact(summary?.pending_booking_value_inr)}`}
                icon={
                  (summary?.pending_booking_approvals ?? 0) > 0 ? (
                    <AlertTriangle className="h-4 w-4 text-[#F59E0B]" />
                  ) : (
                    <ClipboardCheck className="h-4 w-4 text-[#10B981]" />
                  )
                }
                iconBg={
                  (summary?.pending_booking_approvals ?? 0) > 0
                    ? 'bg-amber-50'
                    : 'bg-emerald-50'
                }
                tone={
                  (summary?.pending_booking_approvals ?? 0) > 0
                    ? 'warning'
                    : 'default'
                }
                to="/bookings"
              />
            </StaggerCard>
          </StaggerSection>
        )}
      </section>

      {summary?.revenue_classification_note && (
        <AlertBanner tone="info" title="Revenue & Booking Value Classification">
          {summary.revenue_classification_note} Requested booking token amounts
          currently total <strong>{formatINR(summary.requested_booking_amount_inr)}</strong>,
          while settled receipts are{' '}
          <strong>{formatINR(summary.collected_revenue_inr)}</strong>.
        </AlertBanner>
      )}

      {/* Charts: Recharts Inventory Donut & Lead Pipeline */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card className="p-6">
          <div className="mb-5 flex items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-bold text-[#0F172A]">
                Property Availability Summary
              </h3>
              <p className="text-xs text-[#64748B]">
                Live status distribution across all company units
              </p>
            </div>
            <Link
              to="/inventory"
              className="inline-flex items-center gap-1 text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8]"
            >
              Open Inventory <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {loading ? (
            <Skeleton className="h-44 w-full" />
          ) : (
            <InventoryDonutChart
              available={summary?.available_units ?? 0}
              onHold={summary?.on_hold_units ?? 0}
              reserved={summary?.reserved_units ?? 0}
              booked={summary?.booked_units ?? 0}
              sold={summary?.sold_units ?? 0}
            />
          )}
        </Card>

        <Card className="p-6">
          <div className="mb-5 flex items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-bold text-[#0F172A]">
                Lead Conversion Pipeline
              </h3>
              <p className="text-xs text-[#64748B]">
                {summary?.upcoming_follow_ups ?? 0} upcoming follow-ups ·{' '}
                {summary?.overdue_follow_ups ?? 0} overdue
              </p>
            </div>
            <Link
              to="/leads"
              className="inline-flex items-center gap-1 text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8]"
            >
              View Pipeline <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {loading ? (
            <Skeleton className="h-44 w-full" />
          ) : (
            <LeadPipelineChart leadsByStatus={summary?.leads_by_status ?? {}} />
          )}
        </Card>
      </div>

      {/* Construction Progress & Recent Business Activity */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
        <Card className="p-6 xl:col-span-3 space-y-5">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-bold text-[#0F172A]">
                Construction Progress Overview
              </h3>
              <p className="text-xs text-[#64748B]">
                Portfolio average completion:{' '}
                <strong className="text-[#0F172A]">{avgProgress.toFixed(1)}%</strong>
              </p>
            </div>
            <Link
              to="/construction"
              className="inline-flex items-center gap-1 text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8]"
            >
              Site Updates <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {!loading && projects.length > 0 && (
            <ProjectProgressBarChart
              projects={projects.map((p) => ({
                name: p.name.length > 18 ? `${p.name.slice(0, 16)}…` : p.name,
                progress: Math.round(toNumber(p.construction_progress_percent)),
              }))}
            />
          )}

          {loading ? (
            <div className="space-y-3">
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
            </div>
          ) : projects.length === 0 ? (
            <EmptyState
              icon={<HardHat className="h-5 w-5" />}
              title="No active projects yet"
              description="Create your first real estate project to manage wings, floors, unit pricing, and verified site milestones."
              action={
                <Link to="/projects">
                  <Button size="sm">Create Project</Button>
                </Link>
              }
            />
          ) : (
            <div className="space-y-3">
              {projects.map((proj) => {
                const progress = Math.min(
                  100,
                  Math.max(0, toNumber(proj.construction_progress_percent)),
                )
                const meta = PROJECT_STATUS_META[proj.status] ?? {
                  label: formatStatusLabel(proj.status),
                  tone: 'neutral',
                }
                return (
                  <Link
                    key={proj.id}
                    to={`/projects/${proj.id}`}
                    className="flex items-center gap-3.5 rounded-xl border border-[#E2E8F0] p-3.5 transition-all hover:border-[#2563EB]/40 hover:bg-[#F8FAFC]"
                  >
                    <img
                      src={getProjectShowcaseImage(proj.project_type)}
                      alt={proj.name}
                      className="h-14 w-16 shrink-0 rounded-lg object-cover border border-[#E2E8F0]"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-[#0F172A]">
                            {proj.name}
                          </p>
                          <p className="text-xs text-[#64748B]">
                            {proj.code} · {proj.city}, {proj.state}
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          <Badge tone={meta.tone}>{meta.label}</Badge>
                          <span className="text-xs font-bold tabular-nums text-[#0F172A]">
                            {progress.toFixed(0)}%
                          </span>
                        </div>
                      </div>
                      <div className="mt-2.5">
                        <AnimatedProgressBar percent={progress} heightClass="h-2" />
                      </div>
                    </div>
                  </Link>
                )
              })}
            </div>
          )}
        </Card>

        <Card className="p-6 xl:col-span-2">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-bold text-[#0F172A]">
                Recent Business Activity
              </h3>
              <p className="text-xs text-[#64748B]">
                Immutable company audit events
              </p>
            </div>
            <Activity className="h-4 w-4 text-[#64748B]" />
          </div>

          {loading ? (
            <div className="space-y-3">
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </div>
          ) : auditLogs.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] p-6 text-center text-xs text-[#64748B]">
              No audit activity recorded yet for this workspace.
            </div>
          ) : (
            <ul className="divide-y divide-[#E2E8F0]">
              {auditLogs.map((entry) => (
                <li key={entry.id} className="py-3 first:pt-0 last:pb-0">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-xs font-semibold text-[#0F172A]">
                        {formatStatusLabel(entry.action)}
                      </p>
                      <p className="mt-0.5 text-[11px] text-[#64748B]">
                        {formatStatusLabel(entry.resource_type)}
                        {entry.actor_role ? ` · ${entry.actor_role}` : ''}
                      </p>
                    </div>
                    <span className="shrink-0 text-[11px] text-[#64748B]">
                      {formatDateTime(entry.created_at)}
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {/* Operations & Phase 6 Readiness Strip */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Link to="/calls">
          <Card interactive className="p-5 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3.5">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-[#2563EB]">
                <PhoneCall className="h-5 w-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h4 className="text-sm font-bold text-[#0F172A]">
                    Calls &amp; Recordings Governance
                  </h4>
                  <Badge tone="success">Active</Badge>
                </div>
                <p className="mt-0.5 text-xs text-[#64748B]">
                  Monitor team business calls, office CIDR rules, and admin recording playback.
                </p>
              </div>
            </div>
            <ArrowRight className="h-4 w-4 shrink-0 text-[#64748B]" />
          </Card>
        </Link>

        <Link to="/ai-insights">
          <Card interactive className="p-5 space-y-3">
            <div className="flex items-center justify-between gap-4">
              <div className="flex items-center gap-3.5">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-amber-50 text-[#F59E0B]">
                  <Sparkles className="h-5 w-5" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <h4 className="text-sm font-bold text-[#0F172A]">
                      Unified AI Intelligence Center
                    </h4>
                    <Badge tone="primary">Phase 6.5</Badge>
                  </div>
                  <p className="mt-0.5 text-xs text-[#64748B]">
                    Automated local pipeline, findings review, and database-grounded price audits.
                  </p>
                </div>
              </div>
              <ArrowRight className="h-4 w-4 shrink-0 text-[#64748B]" />
            </div>
            {aiOverview && (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-2 border-t border-[#E2E8F0] text-xs">
                <div>
                  <span className="text-[11px] text-[#64748B]">Awaiting Analysis</span>
                  <p className="font-bold text-[#0F172A] tabular-nums">
                    {aiOverview.awaiting_analysis_recordings}
                  </p>
                </div>
                <div>
                  <span className="text-[11px] text-[#64748B]">Pending Reviews</span>
                  <p className="font-bold text-amber-700 tabular-nums">
                    {aiOverview.pending_reviews}
                  </p>
                </div>
                <div>
                  <span className="text-[11px] text-[#64748B]">High Priority</span>
                  <p className="font-bold text-rose-700 tabular-nums">
                    {aiOverview.high_priority_findings}
                  </p>
                </div>
                <div>
                  <span className="text-[11px] text-[#64748B]">Price Discrepancies</span>
                  <p className="font-bold text-[#2563EB] tabular-nums">
                    {aiOverview.price_discrepancy_count}
                  </p>
                </div>
              </div>
            )}
          </Card>
        </Link>
      </div>
    </div>
  )
}

function KpiCard({
  label,
  rawValue,
  formatter,
  helper,
  icon,
  iconBg,
  to,
  tone = 'default',
  highlight = false,
}: {
  label: string
  rawValue: number
  formatter?: (n: number) => string
  helper: string
  icon: React.ReactNode
  iconBg: string
  to: string
  tone?: 'default' | 'warning'
  highlight?: boolean
}) {
  return (
    <Link to={to} className="block group">
      <Card
        interactive
        className={`p-5 ${
          highlight
            ? 'border-blue-200 bg-gradient-to-br from-blue-50/70 to-white'
            : tone === 'warning'
              ? 'border-amber-200 bg-amber-50/25'
              : ''
        }`}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-semibold text-[#64748B]">{label}</span>
          <div className={`flex h-9 w-9 items-center justify-center rounded-xl ${iconBg}`}>
            {icon}
          </div>
        </div>
        <p className="mt-3 text-2xl font-bold tracking-tight text-[#0F172A]">
          <NumberTicker value={rawValue} formatter={formatter} />
        </p>
        <p className="mt-1.5 truncate text-xs text-[#64748B]">{helper}</p>
      </Card>
    </Link>
  )
}
