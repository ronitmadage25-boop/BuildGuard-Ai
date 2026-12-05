import { useEffect, useState } from 'react'
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  Clock,
  Database,
  ShieldCheck,
  UserCheck,
  UserX,
  Users,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import { Button } from '../components/ui/Button'
import { AlertBanner } from '../components/ui/Feedback'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import { useAuth } from '../context/useAuth'
import { ApiError, employeesApi, systemApi } from '../lib/api'
import type { EmployeeItem, ReadinessResponse } from '../types/api'

const FUTURE_MODULES = [
  { name: 'Projects & Towers', phase: 'Phase 4', description: 'RERA-aligned project, building, and floor hierarchy.' },
  { name: 'Property Inventory & Approved Pricing', phase: 'Phase 4', description: 'Unit availability and versioned official flat price ledger.' },
  { name: 'Customers, Leads & Bookings', phase: 'Phase 4', description: 'Lead assignments, Excel import, site visits, and booking approvals.' },
  { name: 'Office-Gated Business Calling', phase: 'Phase 5', description: 'Authorized office-network calling and immutable recording archival.' },
  { name: 'AI Insights & Price Alerts', phase: 'Phase 6', description: 'Hindi/Marathi/English transcription and human-reviewed price alerts.' },
]

export function OverviewPage() {
  const { user } = useAuth()
  const [employees, setEmployees] = useState<EmployeeItem[] | null>(null)
  const [empError, setEmpError] = useState<string | null>(null)
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null)
  const [readinessError, setReadinessError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    employeesApi
      .list()
      .then((rows) => {
        if (active) setEmployees(rows)
      })
      .catch((err) => {
        if (!active) return
        setEmpError(
          err instanceof ApiError ? err.message : 'Failed to load employee metrics.',
        )
      })

    systemApi
      .readiness()
      .then((res) => {
        if (active) setReadiness(res)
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

  const totalCount = employees?.length ?? 0
  const activeCount = employees?.filter((e) => e.status === 'ACTIVE').length ?? 0
  const pendingCount =
    employees?.filter((e) => e.status === 'PENDING_ACTIVATION').length ?? 0
  const disabledCount = employees?.filter((e) => e.status === 'DISABLED').length ?? 0

  return (
    <div className="space-y-6">
      {/* Authenticated Company & Admin Banner */}
      <Card className="p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="primary">
                <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.8} />
                Authenticated Admin Session
              </Badge>
              <Badge tone="neutral">{user?.company.slug}</Badge>
            </div>
            <h2 className="pt-1 text-xl font-semibold text-[#0F172A]">
              Welcome, {user?.profile?.full_name || user?.email}
            </h2>
            <p className="text-sm text-[#64748B]">
              Managing <span className="font-medium text-[#0F172A]">{user?.company.name}</span>{' '}
              — all employee records and future modules are isolated to your company.
            </p>
          </div>

          <Link to="/employees">
            <Button leftIcon={<Users className="h-4 w-4" />}>
              Manage Employees
            </Button>
          </Link>
        </div>
      </Card>

      {empError && (
        <AlertBanner tone="error" title="Could not load employee metrics">
          {empError}
        </AlertBanner>
      )}

      {/* Real Employee Summary Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#64748B]">Total Employees</span>
            <Users className="h-4 w-4 text-[#2563EB]" strokeWidth={1.8} />
          </div>
          {employees === null && !empError ? (
            <Skeleton className="mt-3 h-8 w-16" />
          ) : (
            <p className="mt-2 text-2xl font-semibold text-[#0F172A]">{totalCount}</p>
          )}
          <p className="mt-1 text-xs text-[#64748B]">Across your organization</p>
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#64748B]">Active Accounts</span>
            <UserCheck className="h-4 w-4 text-[#10B981]" strokeWidth={1.8} />
          </div>
          {employees === null && !empError ? (
            <Skeleton className="mt-3 h-8 w-16" />
          ) : (
            <p className="mt-2 text-2xl font-semibold text-[#0F172A]">{activeCount}</p>
          )}
          <p className="mt-1 text-xs text-[#64748B]">Enabled for portal/mobile</p>
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#64748B]">Pending Activation</span>
            <Clock className="h-4 w-4 text-[#F59E0B]" strokeWidth={1.8} />
          </div>
          {employees === null && !empError ? (
            <Skeleton className="mt-3 h-8 w-16" />
          ) : (
            <p className="mt-2 text-2xl font-semibold text-[#0F172A]">{pendingCount}</p>
          )}
          <p className="mt-1 text-xs text-[#64748B]">Awaiting onboarding</p>
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-[#64748B]">Disabled Accounts</span>
            <UserX className="h-4 w-4 text-[#EF4444]" strokeWidth={1.8} />
          </div>
          {employees === null && !empError ? (
            <Skeleton className="mt-3 h-8 w-16" />
          ) : (
            <p className="mt-2 text-2xl font-semibold text-[#0F172A]">{disabledCount}</p>
          )}
          <p className="mt-1 text-xs text-[#64748B]">Access revoked</p>
        </Card>
      </div>

      {/* Infrastructure & Upcoming Modules */}
      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-5 p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#0F172A]">
              Platform Connectivity
            </h3>
            <Database className="h-4 w-4 text-[#2563EB]" strokeWidth={1.8} />
          </div>

          {readiness === null && !readinessError && (
            <div className="space-y-2">
              <Skeleton className="h-5 w-48" />
              <Skeleton className="h-4 w-full" />
            </div>
          )}

          {readiness && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 space-y-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-emerald-900">
                <CheckCircle2 className="h-4 w-4 text-[#10B981]" />
                {readiness.service}
              </div>
              <p className="text-xs text-emerald-800">
                API status: <span className="font-semibold">{readiness.status}</span> ·
                PostgreSQL: <span className="font-semibold">{readiness.database}</span>
              </p>
            </div>
          )}

          {readinessError && (
            <AlertBanner tone="error" title="Backend Connectivity Issue">
              {readinessError}
            </AlertBanner>
          )}

          <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-2 text-xs text-[#64748B]">
            <div className="flex items-center justify-between">
              <span>Authenticated Role</span>
              <span className="font-semibold text-[#0F172A]">{user?.role}</span>
            </div>
            <div className="flex items-center justify-between">
              <span>Company Status</span>
              <span className="font-semibold text-[#0F172A]">{user?.company.status}</span>
            </div>
            <div className="flex items-center justify-between">
              <span>Web Refresh Security</span>
              <span className="font-semibold text-[#0F172A]">HttpOnly Cookie + CSRF</span>
            </div>
          </div>
        </Card>

        <Card className="lg:col-span-7 p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-[#0F172A]">
                Module Implementation Roadmap
              </h3>
              <p className="text-xs text-[#64748B]">
                Only live authenticated employee management is enabled in Phase 3, Step 2.
              </p>
            </div>
            <Building2 className="h-4 w-4 text-[#64748B]" strokeWidth={1.8} />
          </div>

          <div className="divide-y divide-[#E2E8F0]">
            {FUTURE_MODULES.map((mod) => (
              <div
                key={mod.name}
                className="flex items-center justify-between gap-4 py-3 first:pt-1 last:pb-1"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium text-[#0F172A]">{mod.name}</p>
                  <p className="text-xs text-[#64748B]">{mod.description}</p>
                </div>
                <Badge tone="neutral" className="shrink-0">
                  {mod.phase} · Pending
                </Badge>
              </div>
            ))}
          </div>

          <div className="pt-2">
            <Link
              to="/employees"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8]"
            >
              <span>Open active Employee Management workspace</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </Card>
      </div>
    </div>
  )
}
