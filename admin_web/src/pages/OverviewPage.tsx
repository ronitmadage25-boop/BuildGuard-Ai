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
  RefreshCw,
  ShieldCheck,
  Users,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import { Button } from '../components/ui/Button'
import { InventoryDonutChart, LeadPipelineChart } from '../components/ui/Charts'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import { useAuth } from '../context/useAuth'
import {
  ApiError,
  auditLogsApi,
  dashboardApi,
  projectsApi,
  systemApi,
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
} from '../types/api'

const FUTURE_MODULES = [
  {
    name: 'Office-Gated Business Calling',
    phase: 'Phase 5',
    description: 'Authorized office-network calling and immutable recording archival.',
    to: '/calls',
  },
  {
    name: 'AI Insights & Price Alerts',
    phase: 'Phase 6',
    description: 'Hindi/Marathi/English transcription and human-reviewed price alerts.',
    to: '/ai-insights',
  },
]

export function OverviewPage() {
  const { user } = useAuth()
  const [summary, setSummary] = useState<AdminDashboardSummary | null>(null)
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

    return () => {
      active = false
    }
  }, [])

  const bookedAndSoldCount =
    (summary?.booked_units ?? 0) + (summary?.sold_units ?? 0)
  const avgProgress = toNumber(summary?.average_construction_progress_percent)

  return (
    <div className="space-y-6">
      {/* Authenticated Executive Header */}
      <Card className="p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="primary">
                <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.8} />
                Authenticated Admin Session
              </Badge>
              <Badge tone="neutral">{user?.company.slug}</Badge>
              {readiness && (
                <Badge tone="success">
                  <Database className="h-3 w-3" />
                  PostgreSQL Connected
                </Badge>
              )}
            </div>
            <h2 className="pt-1 text-xl font-semibold text-[#0F172A]">
              Welcome back, {user?.profile?.full_name || user?.email}
            </h2>
            <p className="text-sm text-[#64748B]">
              Real-time portfolio oversight for{' '}
              <span className="font-medium text-[#0F172A]">
                {user?.company.name}
              </span>{' '}
              — all inventory, pricing, leads, bookings, and construction records
              are strictly isolated to your organization.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <Button
              variant="outline"
              size="sm"
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              onClick={() => void loadDashboard()}
              isLoading={loading}
            >
              Refresh
            </Button>
            <Link to="/bookings">
              <Button variant="outline" size="sm">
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
      </Card>

      {error && (
        <AlertBanner
          tone="error"
          title="Could not load dashboard summary"
          action={
            <Button
              size="sm"
              variant="outline"
              onClick={() => void loadDashboard()}
            >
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
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {loading ? (
            Array.from({ length: 6 }).map((_, idx) => (
              <Card key={idx} className="p-5 space-y-3">
                <Skeleton className="h-4 w-32" />
                <Skeleton className="h-8 w-24" />
                <Skeleton className="h-3 w-40" />
              </Card>
            ))
          ) : (
            <>
              <KpiCard
                label="Total Projects"
                value={String(summary?.total_projects ?? 0)}
                helper={`${summary?.published_projects ?? 0} published for sales team`}
                icon={<FolderKanban className="h-4 w-4 text-[#2563EB]" />}
                to="/projects"
              />
              <KpiCard
                label="Available Properties"
                value={String(summary?.available_units ?? 0)}
                helper={`Out of ${summary?.total_units ?? 0} total units (${summary?.on_hold_units ?? 0} on hold)`}
                icon={<Building2 className="h-4 w-4 text-[#10B981]" />}
                to="/inventory"
              />
              <KpiCard
                label="Booked & Sold Units"
                value={String(bookedAndSoldCount)}
                helper={`${summary?.booked_units ?? 0} booked, ${summary?.sold_units ?? 0} sold · ${summary?.reserved_units ?? 0} reserved`}
                icon={<CheckCircle2 className="h-4 w-4 text-[#0F172A]" />}
                to="/inventory"
              />
              <KpiCard
                label="Active Sales Leads"
                value={String(summary?.active_leads ?? 0)}
                helper={`${summary?.total_customers ?? 0} customers · ${summary?.overdue_follow_ups ?? 0} overdue follow-ups`}
                icon={<Users className="h-4 w-4 text-[#2563EB]" />}
                tone={
                  (summary?.overdue_follow_ups ?? 0) > 0 ? 'warning' : 'default'
                }
                to="/leads"
              />
              <KpiCard
                label="Pending Booking Approvals"
                value={String(summary?.pending_booking_approvals ?? 0)}
                helper={`Pending value: ${formatINRCompact(summary?.pending_booking_value_inr)}`}
                icon={
                  (summary?.pending_booking_approvals ?? 0) > 0 ? (
                    <AlertTriangle className="h-4 w-4 text-[#F59E0B]" />
                  ) : (
                    <ClipboardCheck className="h-4 w-4 text-[#10B981]" />
                  )
                }
                tone={
                  (summary?.pending_booking_approvals ?? 0) > 0
                    ? 'warning'
                    : 'default'
                }
                to="/bookings"
              />
              <KpiCard
                label="Booked Property Value"
                value={formatINRCompact(summary?.booked_property_value_inr)}
                helper={`Collected payments: ${formatINR(summary?.collected_revenue_inr)}`}
                icon={<IndianRupee className="h-4 w-4 text-[#10B981]" />}
                to="/reports"
              />
            </>
          )}
        </div>
      </section>

      {/* Revenue Classification Disclaimer */}
      {summary?.revenue_classification_note && (
        <AlertBanner tone="info" title="Revenue & Booking Value Classification">
          {summary.revenue_classification_note} Requested booking token
          amounts currently total{' '}
          <strong>{formatINR(summary.requested_booking_amount_inr)}</strong>,
          while settled receipts are{' '}
          <strong>{formatINR(summary.collected_revenue_inr)}</strong>.
        </AlertBanner>
      )}

      {/* Charts: Inventory Donut & Lead Pipeline */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card className="p-6">
          <div className="mb-5 flex items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold text-[#0F172A]">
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
            <Skeleton className="h-40 w-full" />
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
              <h3 className="text-base font-semibold text-[#0F172A]">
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
            <Skeleton className="h-40 w-full" />
          ) : (
            <LeadPipelineChart leadsByStatus={summary?.leads_by_status ?? {}} />
          )}
        </Card>
      </div>

      {/* Construction Progress & Recent Business Activity */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
        <Card className="p-6 xl:col-span-3">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold text-[#0F172A]">
                Construction Progress Overview
              </h3>
              <p className="text-xs text-[#64748B]">
                Portfolio average completion:{' '}
                <strong className="text-[#0F172A]">
                  {avgProgress.toFixed(1)}%
                </strong>
              </p>
            </div>
            <Link
              to="/construction"
              className="inline-flex items-center gap-1 text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8]"
            >
              Site Updates <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {loading ? (
            <div className="space-y-3">
              <Skeleton className="h-14 w-full" />
              <Skeleton className="h-14 w-full" />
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
                    className="block rounded-xl border border-[#E2E8F0] p-4 transition-colors hover:border-[#2563EB]/50 hover:bg-[#F8FAFC]"
                  >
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
                        <span className="text-xs font-semibold tabular-nums text-[#0F172A]">
                          {progress.toFixed(0)}%
                        </span>
                      </div>
                    </div>
                    <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-[#2563EB] transition-all duration-300"
                        style={{ width: `${progress}%` }}
                      />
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
              <h3 className="text-base font-semibold text-[#0F172A]">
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

      {/* Upcoming Phases (Honestly labeled) */}
      <Card className="p-6">
        <div className="flex flex-col gap-1 border-b border-[#E2E8F0] pb-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="text-base font-semibold text-[#0F172A]">
              Scheduled Platform Capabilities
            </h3>
            <p className="text-xs text-[#64748B]">
              Telecom calling and AI call auditing modules remain cleanly
              separated until Phases 5 and 6.
            </p>
          </div>
          <Badge tone="neutral">Phases 5–6 Pending</Badge>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
          {FUTURE_MODULES.map((mod) => (
            <Link
              key={mod.name}
              to={mod.to}
              className="flex flex-col justify-between rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 transition-colors hover:border-[#2563EB]/40"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[#0F172A]">
                    {mod.name}
                  </span>
                  <Badge tone="warning">{mod.phase}</Badge>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-[#64748B]">
                  {mod.description}
                </p>
              </div>
              <span className="mt-3 inline-flex items-center gap-1 text-[11px] font-medium text-[#2563EB]">
                View module status <ArrowRight className="h-3 w-3" />
              </span>
            </Link>
          ))}
        </div>
      </Card>
    </div>
  )
}

function KpiCard({
  label,
  value,
  helper,
  icon,
  to,
  tone = 'default',
}: {
  label: string
  value: string
  helper: string
  icon: React.ReactNode
  to: string
  tone?: 'default' | 'warning'
}) {
  return (
    <Link to={to} className="block group">
      <Card
        className={`p-5 transition-all duration-150 group-hover:border-[#2563EB]/50 group-hover:shadow-sm ${
          tone === 'warning' ? 'border-amber-200 bg-amber-50/20' : ''
        }`}
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium text-[#64748B]">{label}</span>
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#E2E8F0] bg-[#F8FAFC]">
            {icon}
          </div>
        </div>
        <p className="mt-3 text-2xl font-bold tracking-tight text-[#0F172A] tabular-nums">
          {value}
        </p>
        <p className="mt-1.5 truncate text-xs text-[#64748B]">{helper}</p>
      </Card>
    </Link>
  )
}
