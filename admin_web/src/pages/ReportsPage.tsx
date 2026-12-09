import { useCallback, useEffect, useState } from 'react'
import {
  BarChart3,
  Download,
  IndianRupee,
  Printer,
  RefreshCw,
  Users,
} from 'lucide-react'

import { BrandMark } from '../components/BrandMark'
import { Button } from '../components/ui/Button'
import { InventoryDonutChart, LeadPipelineChart } from '../components/ui/Charts'
import { NumberTicker, StaggerCard, StaggerSection } from '../components/ui/MotionPrimitives'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import { BRAND_CONFIG } from '../config/branding'
import { useAuth } from '../context/useAuth'
import { ApiError, dashboardApi } from '../lib/api'
import { formatINR, formatINRCompact, toNumber } from '../lib/format'
import type { AdminDashboardSummary } from '../types/api'

export function ReportsPage() {
  const { user } = useAuth()
  const [generatedDate] = useState(() => new Date().toLocaleDateString('en-IN'))
  const [summary, setSummary] = useState<AdminDashboardSummary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadReports = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await dashboardApi.summary()
      setSummary(data)
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Failed to load analytics reports.',
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    dashboardApi
      .summary()
      .then((data) => {
        if (!active) return
        setSummary(data)
        setError(null)
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiError ? err.message : 'Failed to load analytics reports.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  function handleExportCsv() {
    if (!summary) return
    const headers = [
      'Salesperson',
      'Email',
      'Assigned Leads',
      'Active Leads',
      'Converted Leads',
      'Upcoming Follow-ups',
      'Overdue Follow-ups',
      'Pending Bookings',
      'Approved Bookings',
      'Booked Property Value (INR)',
      'Collected Revenue (INR)',
    ]
    const rows = summary.salesperson_breakdown.map((sp) => [
      `"${sp.full_name.replace(/"/g, '""')}"`,
      `"${sp.email}"`,
      sp.assigned_leads_total,
      sp.active_leads,
      sp.converted_leads,
      sp.upcoming_follow_ups,
      sp.overdue_follow_ups,
      sp.pending_bookings,
      sp.approved_bookings,
      toNumber(sp.booked_property_value_inr).toFixed(2),
      toNumber(sp.collected_revenue_inr).toFixed(2),
    ])
    const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n')
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `buildguard-sales-report-${new Date().toISOString().slice(0, 10)}.csv`
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-6">
      {/* Branded Printable Report Header */}
      <div className="hidden print:flex items-center justify-between border-b-2 border-[#021F3A] pb-4">
        <BrandMark variant="horizontal" imgClassName="h-11 w-auto" />
        <div className="text-right">
          <p className="text-sm font-bold text-[#0F172A]">
            {user?.company.name ?? 'Portfolio Company'}
          </p>
          <p className="text-xs text-[#64748B]">
            Executive Sales &amp; Accountability Report · Generated {generatedDate}
          </p>
        </div>
      </div>

      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between print:hidden">
        <div>
          <h2 className="text-lg font-semibold text-[#0F172A]">
            Executive Reports &amp; Team Accountability
          </h2>
          <p className="text-xs text-[#64748B]">
            {BRAND_CONFIG.productName} — Server-aggregated inventory value, conversion throughput, and
            salesperson performance metrics.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant="outline"
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            onClick={() => void loadReports()}
            isLoading={loading}
          >
            Refresh
          </Button>
          <Button
            size="sm"
            variant="outline"
            leftIcon={<Printer className="h-3.5 w-3.5" />}
            disabled={!summary}
            onClick={() => window.print()}
          >
            Print Report
          </Button>
          <Button
            size="sm"
            variant="outline"
            leftIcon={<Download className="h-3.5 w-3.5" />}
            disabled={!summary || summary.salesperson_breakdown.length === 0}
            onClick={handleExportCsv}
          >
            Export CSV
          </Button>
        </div>
      </div>

      {error && (
        <AlertBanner
          tone="error"
          action={
            <Button size="sm" variant="outline" onClick={() => void loadReports()}>
              Retry
            </Button>
          }
        >
          {error}
        </AlertBanner>
      )}

      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-36 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : !summary ? null : (
        <>
          {/* Financial Breakdown Cards */}
          <StaggerSection className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StaggerCard>
              <Card interactive className="p-5">
                <p className="text-xs font-semibold text-[#64748B]">
                  Booked Property Value
                </p>
                <p className="mt-2 text-2xl font-bold text-[#0F172A]">
                  <NumberTicker
                    value={toNumber(summary.booked_property_value_inr)}
                    formatter={(n) => formatINRCompact(n)}
                  />
                </p>
                <p className="mt-1 text-xs text-[#64748B]">
                  {formatINR(summary.booked_property_value_inr)} approved value
                </p>
              </Card>
            </StaggerCard>
            <StaggerCard>
              <Card interactive className="p-5">
                <p className="text-xs font-semibold text-[#64748B]">
                  Pending Booking Value
                </p>
                <p className="mt-2 text-2xl font-bold text-[#0F172A]">
                  <NumberTicker
                    value={toNumber(summary.pending_booking_value_inr)}
                    formatter={(n) => formatINRCompact(n)}
                  />
                </p>
                <p className="mt-1 text-xs text-[#64748B]">
                  {summary.pending_booking_approvals} awaiting admin review
                </p>
              </Card>
            </StaggerCard>
            <StaggerCard>
              <Card interactive className="p-5">
                <p className="text-xs font-semibold text-[#64748B]">
                  Requested Booking Tokens
                </p>
                <p className="mt-2 text-2xl font-bold text-[#0F172A]">
                  <NumberTicker
                    value={toNumber(summary.requested_booking_amount_inr)}
                    formatter={(n) => formatINR(n)}
                  />
                </p>
                <p className="mt-1 text-xs text-[#64748B]">
                  Submitted earnest money quotes
                </p>
              </Card>
            </StaggerCard>
            <StaggerCard>
              <Card interactive className="p-5 border-blue-200 bg-gradient-to-br from-blue-50/70 to-white">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold text-[#64748B]">
                    Collected Revenue
                  </p>
                  <IndianRupee className="h-4 w-4 text-[#2563EB]" />
                </div>
                <p className="mt-2 text-2xl font-bold text-[#0F172A]">
                  <NumberTicker
                    value={toNumber(summary.collected_revenue_inr)}
                    formatter={(n) => formatINR(n)}
                  />
                </p>
                <p className="mt-1 text-xs font-medium text-[#2563EB]">
                  Verified receipt ledger
                </p>
              </Card>
            </StaggerCard>
          </StaggerSection>

          <AlertBanner tone="info" title="Financial Accounting Distinction">
            {summary.revenue_classification_note}
          </AlertBanner>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <Card className="p-6">
              <h3 className="mb-4 text-base font-semibold text-[#0F172A]">
                Inventory Stock Allocation
              </h3>
              <InventoryDonutChart
                available={summary.available_units}
                onHold={summary.on_hold_units}
                reserved={summary.reserved_units}
                booked={summary.booked_units}
                sold={summary.sold_units}
              />
            </Card>

            <Card className="p-6">
              <h3 className="mb-4 text-base font-semibold text-[#0F172A]">
                CRM Lead Funnel Metrics
              </h3>
              <LeadPipelineChart leadsByStatus={summary.leads_by_status} />
            </Card>
          </div>

          {/* Salesperson Breakdown */}
          <Card className="overflow-hidden">
            <div className="flex items-center justify-between border-b border-[#E2E8F0] px-6 py-4">
              <div className="flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-[#2563EB]" />
                <h3 className="text-base font-semibold text-[#0F172A]">
                  Salesperson Performance Summary
                </h3>
              </div>
              <Badge tone="neutral">
                {summary.salesperson_breakdown.length} Salesperson(s)
              </Badge>
            </div>

            {summary.salesperson_breakdown.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  icon={<Users className="h-5 w-5" />}
                  title="No salesperson metrics available yet"
                  description="Provision salesperson accounts and assign leads to view team conversion, follow-up discipline, and booking output."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-sm">
                  <thead className="bg-[#F8FAFC] text-xs font-semibold uppercase tracking-wider text-[#64748B]">
                    <tr>
                      <th className="px-4 py-3">Salesperson</th>
                      <th className="px-4 py-3">Leads (Active / Conv)</th>
                      <th className="px-4 py-3">Follow-ups (Upc / Overdue)</th>
                      <th className="px-4 py-3">Bookings (Pend / Appr)</th>
                      <th className="px-4 py-3">Booked Value</th>
                      <th className="px-4 py-3">Collected</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0] bg-white">
                    {summary.salesperson_breakdown.map((sp) => (
                      <tr key={sp.salesperson_id} className="hover:bg-[#F8FAFC]">
                        <td className="px-4 py-3.5">
                          <p className="font-semibold text-[#0F172A]">
                            {sp.full_name}
                          </p>
                          <p className="text-xs text-[#64748B]">{sp.email}</p>
                        </td>
                        <td className="px-4 py-3.5 text-xs tabular-nums">
                          <strong>{sp.assigned_leads_total}</strong> total (
                          {sp.active_leads} active /{' '}
                          <span className="text-[#10B981] font-semibold">
                            {sp.converted_leads} converted
                          </span>
                          )
                        </td>
                        <td className="px-4 py-3.5 text-xs tabular-nums">
                          {sp.upcoming_follow_ups} upcoming /{' '}
                          <span
                            className={
                              sp.overdue_follow_ups > 0
                                ? 'font-semibold text-[#EF4444]'
                                : ''
                            }
                          >
                            {sp.overdue_follow_ups} overdue
                          </span>
                        </td>
                        <td className="px-4 py-3.5 text-xs tabular-nums">
                          {sp.pending_bookings} pending /{' '}
                          <strong className="text-[#0F172A]">
                            {sp.approved_bookings} approved
                          </strong>
                        </td>
                        <td className="px-4 py-3.5 text-xs font-semibold tabular-nums text-[#0F172A]">
                          {formatINR(sp.booked_property_value_inr)}
                        </td>
                        <td className="px-4 py-3.5 text-xs tabular-nums text-[#64748B]">
                          {formatINR(sp.collected_revenue_inr)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  )
}
