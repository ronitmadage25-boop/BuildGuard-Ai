import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  CalendarClock,
  CheckCircle2,
  Columns3,
  List,
  MessageSquarePlus,
  Phone,
  Plus,
  Search,
  UserCheck,
  Users,
} from 'lucide-react'

import { Button } from '../components/ui/Button'
import { Drawer } from '../components/ui/Drawer'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import { Select, Textarea } from '../components/ui/FormControls'
import { Input } from '../components/ui/Input'
import { Modal } from '../components/ui/Modal'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import {
  ApiError,
  customersApi,
  employeesApi,
  leadsApi,
  projectsApi,
} from '../lib/api'
import {
  formatDateTime,
  formatINRCompact,
  formatStatusLabel,
  LEAD_PRIORITY_META,
  LEAD_STATUS_META,
  LEAD_STATUS_ORDER,
} from '../lib/format'
import type {
  CustomerItem,
  EmployeeItem,
  LeadDetailItem,
  LeadItem,
  LeadPriority,
  LeadStatus,
  PreferredChannel,
  ProjectItem,
  PurchasePurpose,
} from '../types/api'

const CUSTOMER_SOURCES = ['WALK_IN', 'WEBSITE', 'REFERRAL', 'BROKER', 'PHONE', 'CAMPAIGN']
const PROPERTY_REQUIREMENT_OPTIONS = [
  '1 RK',
  '1 BHK',
  '2 BHK',
  '3 BHK',
  '4 BHK',
  'COMMERCIAL',
  'OTHER',
]
const PURCHASE_TIMELINE_OPTIONS = [
  'Immediate',
  '1-3 Months',
  '3-6 Months',
  '6+ Months',
]

export function LeadsPage() {
  const [section, setSection] = useState<'leads' | 'customers'>('leads')
  const [viewMode, setViewMode] = useState<'list' | 'kanban'>('list')

  const [leads, setLeads] = useState<LeadItem[]>([])
  const [leadsTotal, setLeadsTotal] = useState(0)
  const [customers, setCustomers] = useState<CustomerItem[]>([])
  const [customersTotal, setCustomersTotal] = useState(0)
  const [employees, setEmployees] = useState<EmployeeItem[]>([])
  const [projects, setProjects] = useState<ProjectItem[]>([])

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<LeadStatus | ''>('')
  const [priorityFilter, setPriorityFilter] = useState<LeadPriority | ''>('')
  const [salespersonFilter, setSalespersonFilter] = useState('')
  const [followUpMode, setFollowUpMode] = useState<'ALL' | 'OVERDUE' | 'UPCOMING'>('ALL')
  const [sourceFilter, setSourceFilter] = useState('')
  const [page, setPage] = useState(1)

  const [selectedLead, setSelectedLead] = useState<LeadDetailItem | null>(null)
  const [selectedCustomer, setSelectedCustomer] = useState<CustomerItem | null>(null)
  const [createCustomerOpen, setCreateCustomerOpen] = useState(false)
  const [editCustomer, setEditCustomer] = useState<CustomerItem | null>(null)
  const [createLeadOpen, setCreateLeadOpen] = useState(false)
  const [createLeadCustomerId, setCreateLeadCustomerId] = useState<string>('')
  const [nowMs, setNowMs] = useState(() => Date.now())

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 60000)
    return () => window.clearInterval(id)
  }, [])

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const nowIso = new Date().toISOString()
      const [custRes, leadRes, empRows, projRes] = await Promise.all([
        customersApi.list({
          source: sourceFilter || undefined,
          assigned_to_user_id: section === 'customers' ? salespersonFilter || undefined : undefined,
          search: section === 'customers' ? search.trim() || undefined : undefined,
          page: section === 'customers' ? page : 1,
          page_size: 50,
        }),
        leadsApi.list({
          status: statusFilter || undefined,
          priority: priorityFilter || undefined,
          assigned_to_user_id: salespersonFilter || undefined,
          follow_up_before: followUpMode === 'OVERDUE' ? nowIso : undefined,
          follow_up_after: followUpMode === 'UPCOMING' ? nowIso : undefined,
          search: section === 'leads' ? search.trim() || undefined : undefined,
          sort_by: followUpMode === 'ALL' ? 'newest' : 'follow_up_asc',
          page: section === 'leads' ? page : 1,
          page_size: 50,
        }),
        employeesApi.list(),
        projectsApi.list({ page: 1, page_size: 100 }),
      ])
      setCustomers(custRes.items)
      setCustomersTotal(custRes.total)
      setLeads(leadRes.items)
      setLeadsTotal(leadRes.total)
      setEmployees(empRows)
      setProjects(projRes.items)
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to load customers and leads.',
      )
    } finally {
      setLoading(false)
    }
  }, [
    section,
    sourceFilter,
    search,
    statusFilter,
    priorityFilter,
    salespersonFilter,
    followUpMode,
    page,
  ])

  useEffect(() => {
    let active = true
    const nowIso = new Date().toISOString()
    Promise.all([
      customersApi.list({
        source: sourceFilter || undefined,
        assigned_to_user_id: section === 'customers' ? salespersonFilter || undefined : undefined,
        search: section === 'customers' ? search.trim() || undefined : undefined,
        page: section === 'customers' ? page : 1,
        page_size: 50,
      }),
      leadsApi.list({
        status: statusFilter || undefined,
        priority: priorityFilter || undefined,
        assigned_to_user_id: salespersonFilter || undefined,
        follow_up_before: followUpMode === 'OVERDUE' ? nowIso : undefined,
        follow_up_after: followUpMode === 'UPCOMING' ? nowIso : undefined,
        search: section === 'leads' ? search.trim() || undefined : undefined,
        sort_by: followUpMode === 'ALL' ? 'newest' : 'follow_up_asc',
        page: section === 'leads' ? page : 1,
        page_size: 50,
      }),
      employeesApi.list(),
      projectsApi.list({ page: 1, page_size: 100 }),
    ])
      .then(([custRes, leadRes, empRows, projRes]) => {
        if (!active) return
        setCustomers(custRes.items)
        setCustomersTotal(custRes.total)
        setLeads(leadRes.items)
        setLeadsTotal(leadRes.total)
        setEmployees(empRows)
        setProjects(projRes.items)
        setError(null)
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load customers and leads.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [
    section,
    sourceFilter,
    search,
    statusFilter,
    priorityFilter,
    salespersonFilter,
    followUpMode,
    page,
  ])

  const customerMap = useMemo(
    () => new Map(customers.map((c) => [c.id, c])),
    [customers],
  )
  const employeeMap = useMemo(
    () => new Map(employees.map((e) => [e.id, e])),
    [employees],
  )
  const projectMap = useMemo(
    () => new Map(projects.map((p) => [p.id, p])),
    [projects],
  )
  const activeSalespersons = useMemo(
    () => employees.filter((e) => e.role === 'SALESPERSON' && e.status === 'ACTIVE'),
    [employees],
  )

  async function openLeadDetail(leadId: string) {
    try {
      const detail = await leadsApi.get(leadId)
      setSelectedLead(detail)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to open lead.')
    }
  }

  async function handleQuickStageChange(leadId: string, nextStatus: LeadStatus) {
    try {
      await leadsApi.update(leadId, { status: nextStatus })
      setFeedback(`Lead moved to ${LEAD_STATUS_META[nextStatus].label}.`)
      await loadData()
      if (selectedLead?.id === leadId) {
        await openLeadDetail(leadId)
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to update lead stage.')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-[#0F172A]">
            Customers & Sales Lead Pipeline
          </h2>
          <p className="text-xs text-[#64748B]">
            Track prospective homebuyers, assign leads to field executives, and
            enforce follow-up schedules.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-[#E2E8F0] bg-white p-0.5">
            <button
              type="button"
              onClick={() => {
                setSection('leads')
                setPage(1)
              }}
              className={`rounded-md px-3 py-1.5 text-xs font-medium ${
                section === 'leads'
                  ? 'bg-[#0F172A] text-white'
                  : 'text-[#64748B] hover:text-[#0F172A]'
              }`}
            >
              Leads ({leadsTotal})
            </button>
            <button
              type="button"
              onClick={() => {
                setSection('customers')
                setPage(1)
              }}
              className={`rounded-md px-3 py-1.5 text-xs font-medium ${
                section === 'customers'
                  ? 'bg-[#0F172A] text-white'
                  : 'text-[#64748B] hover:text-[#0F172A]'
              }`}
            >
              Customers ({customersTotal})
            </button>
          </div>

          <Button
            variant="outline"
            size="sm"
            leftIcon={<Plus className="h-4 w-4" />}
            onClick={() => setCreateCustomerOpen(true)}
          >
            Add Customer
          </Button>
          <Button
            size="sm"
            leftIcon={<Plus className="h-4 w-4" />}
            onClick={() => {
              setCreateLeadCustomerId(customers[0]?.id || '')
              setCreateLeadOpen(true)
            }}
          >
            Create Lead
          </Button>
        </div>
      </div>

      {feedback && <AlertBanner tone="success">{feedback}</AlertBanner>}
      {error && (
        <AlertBanner
          tone="error"
          action={
            <Button size="sm" variant="outline" onClick={() => void loadData()}>
              Retry
            </Button>
          }
        >
          {error}
        </AlertBanner>
      )}

      {/* Filters */}
      <Card className="p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]" />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
              placeholder={
                section === 'leads'
                  ? 'Search buyer name, phone, or lead notes...'
                  : 'Search customer name, phone, email, or location...'
              }
              className="w-full rounded-lg border border-[#E2E8F0] bg-white py-2.5 pl-9 pr-3 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
            />
          </div>

          {section === 'leads' ? (
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Filter by lead status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as LeadStatus | '')}
                className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#0F172A]"
              >
                <option value="">All Stages</option>
                {LEAD_STATUS_ORDER.map((s) => (
                  <option key={s} value={s}>
                    {LEAD_STATUS_META[s].label}
                  </option>
                ))}
              </select>

              <select
                aria-label="Filter by priority"
                value={priorityFilter}
                onChange={(e) =>
                  setPriorityFilter(e.target.value as LeadPriority | '')
                }
                className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#0F172A]"
              >
                <option value="">All Priorities</option>
                <option value="HIGH">High</option>
                <option value="MEDIUM">Medium</option>
                <option value="LOW">Low</option>
              </select>

              <select
                aria-label="Filter by salesperson"
                value={salespersonFilter}
                onChange={(e) => setSalespersonFilter(e.target.value)}
                className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#0F172A]"
              >
                <option value="">All Assignees</option>
                {activeSalespersons.map((sp) => (
                  <option key={sp.id} value={sp.id}>
                    {sp.full_name}
                  </option>
                ))}
              </select>

              <select
                aria-label="Follow-up window"
                value={followUpMode}
                onChange={(e) =>
                  setFollowUpMode(e.target.value as 'ALL' | 'OVERDUE' | 'UPCOMING')
                }
                className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#0F172A]"
              >
                <option value="ALL">Any Follow-up</option>
                <option value="OVERDUE">Overdue Follow-ups</option>
                <option value="UPCOMING">Upcoming Follow-ups</option>
              </select>

              <div className="inline-flex rounded-lg border border-[#E2E8F0] bg-white p-0.5">
                <button
                  type="button"
                  onClick={() => setViewMode('list')}
                  className={`rounded-md p-1.5 ${
                    viewMode === 'list'
                      ? 'bg-[#0F172A] text-white'
                      : 'text-[#64748B]'
                  }`}
                  aria-label="List view"
                >
                  <List className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode('kanban')}
                  className={`rounded-md p-1.5 ${
                    viewMode === 'kanban'
                      ? 'bg-[#0F172A] text-white'
                      : 'text-[#64748B]'
                  }`}
                  aria-label="Pipeline board view"
                >
                  <Columns3 className="h-4 w-4" />
                </button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Filter customers by source"
                value={sourceFilter}
                onChange={(e) => {
                  setSourceFilter(e.target.value)
                  setPage(1)
                }}
                className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#0F172A]"
              >
                <option value="">All Sources</option>
                {CUSTOMER_SOURCES.map((src) => (
                  <option key={src} value={src}>
                    {formatStatusLabel(src)}
                  </option>
                ))}
              </select>
              <select
                aria-label="Filter customers by owner"
                value={salespersonFilter}
                onChange={(e) => {
                  setSalespersonFilter(e.target.value)
                  setPage(1)
                }}
                className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#0F172A]"
              >
                <option value="">All Owners</option>
                {activeSalespersons.map((sp) => (
                  <option key={sp.id} value={sp.id}>
                    {sp.full_name}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
      </Card>

      {/* Main Workspace */}
      {loading ? (
        <Card className="p-6 space-y-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-14 w-full" />
          ))}
        </Card>
      ) : section === 'leads' ? (
        leads.length === 0 ? (
          <EmptyState
            icon={<Users className="h-5 w-5" />}
            title="Your customer leads will appear here."
            description="Register a customer profile first or clear active filters to track leads and follow-ups."
            action={
              <Button
                size="sm"
                onClick={() => {
                  setCreateLeadCustomerId(customers[0]?.id || '')
                  setCreateLeadOpen(true)
                }}
              >
                Create Lead
              </Button>
            }
          />
        ) : viewMode === 'list' ? (
          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-sm">
                <thead className="bg-[#F8FAFC] text-xs font-semibold uppercase tracking-wider text-[#64748B]">
                  <tr>
                    <th className="px-4 py-3">Customer</th>
                    <th className="px-4 py-3">Project Interest</th>
                    <th className="px-4 py-3">Stage</th>
                    <th className="px-4 py-3">Priority</th>
                    <th className="px-4 py-3">Assignee</th>
                    <th className="px-4 py-3">Next Follow-up</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0] bg-white">
                  {leads.map((lead) => {
                    const customer = customerMap.get(lead.customer_id)
                    const assignee = lead.assigned_to_user_id
                      ? employeeMap.get(lead.assigned_to_user_id)
                      : undefined
                    const project = lead.interested_project_id
                      ? projectMap.get(lead.interested_project_id)
                      : undefined
                    const stageMeta = LEAD_STATUS_META[lead.status]
                    const prioMeta = LEAD_PRIORITY_META[lead.priority]
                    const isOverdue =
                      lead.next_follow_up_at &&
                      new Date(lead.next_follow_up_at).getTime() < nowMs &&
                      !['CONVERTED', 'LOST'].includes(lead.status)

                    return (
                      <tr
                        key={lead.id}
                        onClick={() => void openLeadDetail(lead.id)}
                        className="cursor-pointer transition-colors hover:bg-[#F8FAFC]"
                      >
                        <td className="px-4 py-3.5">
                          <p className="font-semibold text-[#0F172A]">
                            {customer?.full_name || 'Customer'}
                          </p>
                          <p className="text-xs text-[#64748B]">
                            {customer?.primary_phone || lead.customer_id.slice(0, 8)}
                          </p>
                        </td>
                        <td className="px-4 py-3.5 text-xs text-[#0F172A]">
                          {project ? project.name : 'General Inquiry'}
                        </td>
                        <td className="px-4 py-3.5">
                          <Badge tone={stageMeta.tone}>{stageMeta.label}</Badge>
                        </td>
                        <td className="px-4 py-3.5">
                          <Badge tone={prioMeta.tone}>{prioMeta.label}</Badge>
                        </td>
                        <td className="px-4 py-3.5 text-xs text-[#0F172A]">
                          {assignee ? (
                            assignee.full_name
                          ) : (
                            <span className="text-[#F59E0B] font-medium">
                              Unassigned
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3.5 text-xs">
                          <span
                            className={
                              isOverdue
                                ? 'font-semibold text-[#EF4444]'
                                : 'text-[#64748B]'
                            }
                          >
                            {formatDateTime(lead.next_follow_up_at)}
                            {isOverdue ? ' (Overdue)' : ''}
                          </span>
                        </td>
                        <td
                          className="px-4 py-3.5 text-right"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void openLeadDetail(lead.id)}
                          >
                            Manage
                          </Button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </Card>
        ) : (
          <div className="flex gap-4 overflow-x-auto pb-3">
            {LEAD_STATUS_ORDER.map((colStatus) => {
              const colLeads = leads.filter((l) => l.status === colStatus)
              const meta = LEAD_STATUS_META[colStatus]
              return (
                <div
                  key={colStatus}
                  className="w-72 shrink-0 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 space-y-3"
                >
                  <div className="flex items-center justify-between">
                    <Badge tone={meta.tone}>{meta.label}</Badge>
                    <span className="text-xs font-semibold text-[#64748B]">
                      {colLeads.length}
                    </span>
                  </div>
                  <div className="space-y-2.5">
                    {colLeads.length === 0 ? (
                      <p className="rounded-lg border border-dashed border-[#E2E8F0] py-6 text-center text-[11px] text-[#64748B]">
                        Empty stage
                      </p>
                    ) : (
                      colLeads.map((lead) => {
                        const cust = customerMap.get(lead.customer_id)
                        const assignee = lead.assigned_to_user_id
                          ? employeeMap.get(lead.assigned_to_user_id)
                          : undefined
                        return (
                          <div
                            key={lead.id}
                            className="rounded-xl border border-[#E2E8F0] bg-white p-3.5 shadow-2xs space-y-2"
                          >
                            <div className="flex items-start justify-between gap-2">
                              <button
                                type="button"
                                onClick={() => void openLeadDetail(lead.id)}
                                className="text-left text-sm font-semibold text-[#0F172A] hover:text-[#2563EB]"
                              >
                                {cust?.full_name || 'Customer'}
                              </button>
                              <Badge tone={LEAD_PRIORITY_META[lead.priority].tone}>
                                {lead.priority}
                              </Badge>
                            </div>
                            <p className="text-xs text-[#64748B]">
                              {assignee ? assignee.full_name : 'Unassigned'}
                            </p>
                            {lead.next_follow_up_at && (
                              <p className="flex items-center gap-1 text-[11px] text-[#64748B]">
                                <CalendarClock className="h-3 w-3" />
                                {formatDateTime(lead.next_follow_up_at)}
                              </p>
                            )}
                            <select
                              aria-label="Move stage"
                              value={lead.status}
                              onChange={(e) =>
                                void handleQuickStageChange(
                                  lead.id,
                                  e.target.value as LeadStatus,
                                )
                              }
                              className="w-full rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-1 text-[11px] text-[#0F172A]"
                            >
                              {LEAD_STATUS_ORDER.map((s) => (
                                <option key={s} value={s}>
                                  {LEAD_STATUS_META[s].label}
                                </option>
                              ))}
                            </select>
                          </div>
                        )
                      })
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        )
      ) : customers.length === 0 ? (
        <EmptyState
          icon={<Phone className="h-5 w-5" />}
          title="No customers registered yet"
          description="Add prospective buyers with contact details, budget range, and preferred property type."
          action={
            <Button size="sm" onClick={() => setCreateCustomerOpen(true)}>
              Add Customer
            </Button>
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-sm">
              <thead className="bg-[#F8FAFC] text-xs font-semibold uppercase tracking-wider text-[#64748B]">
                <tr>
                  <th className="px-4 py-3">Buyer</th>
                  <th className="px-4 py-3">Contact</th>
                  <th className="px-4 py-3">Budget &amp; Need</th>
                  <th className="px-4 py-3">Owner &amp; Creator</th>
                  <th className="px-4 py-3">Source &amp; Consent</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] bg-white">
                {customers.map((customer) => (
                  <tr
                    key={customer.id}
                    onClick={() => setSelectedCustomer(customer)}
                    className="cursor-pointer transition-colors hover:bg-[#F8FAFC]"
                  >
                    <td className="px-4 py-3.5">
                      <p className="font-semibold text-[#0F172A]">
                        {customer.full_name}
                      </p>
                      <p className="text-xs text-[#64748B]">
                        {customer.preferred_location || 'Location flexible'}
                      </p>
                    </td>
                    <td className="px-4 py-3.5 text-xs">
                      <p className="font-medium text-[#0F172A]">
                        {customer.primary_phone}
                      </p>
                      <p className="text-[#64748B]">
                        {customer.alternate_phone || customer.email || 'No email / alt phone'}
                      </p>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-[#0F172A]">
                      <p className="font-medium tabular-nums">
                        {customer.budget_min || customer.budget_max
                          ? `${customer.budget_min ? formatINRCompact(customer.budget_min) : '—'} – ${customer.budget_max ? formatINRCompact(customer.budget_max) : '—'}`
                          : 'Budget flexible'}
                      </p>
                      <p className="text-[#64748B]">
                        {customer.preferred_property_type || 'Any unit'}
                        {customer.purchase_purpose
                          ? ` · ${formatStatusLabel(customer.purchase_purpose)}`
                          : ''}
                      </p>
                    </td>
                    <td className="px-4 py-3.5 text-xs">
                      <p className="font-medium text-[#0F172A]">
                        {customer.assigned_to_name || 'Unassigned'}
                      </p>
                      <p className="text-[#64748B]">
                        By {customer.created_by_name || 'Admin'}
                      </p>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex flex-wrap gap-1.5">
                        <Badge tone="neutral">
                          {formatStatusLabel(customer.source)}
                        </Badge>
                        <Badge tone={customer.contact_consent ? 'success' : 'warning'}>
                          {customer.contact_consent ? 'Consent OK' : 'No Consent'}
                        </Badge>
                      </div>
                    </td>
                    <td
                      className="px-4 py-3.5 text-right"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <div className="inline-flex gap-1.5">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            setCreateLeadCustomerId(customer.id)
                            setCreateLeadOpen(true)
                          }}
                        >
                          + Lead
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => setEditCustomer(customer)}
                        >
                          Edit
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Lead Detail Drawer */}
      {selectedLead && (
        <LeadDetailDrawer
          key={selectedLead.id + selectedLead.updated_at}
          lead={selectedLead}
          employees={activeSalespersons}
          employeeMap={employeeMap}
          projects={projects}
          onClose={() => setSelectedLead(null)}
          onUpdated={async () => {
            await openLeadDetail(selectedLead.id)
            await loadData()
          }}
        />
      )}

      {/* Customer Detail Drawer */}
      {selectedCustomer && (
        <CustomerDetailDrawer
          key={selectedCustomer.id + selectedCustomer.updated_at}
          customer={selectedCustomer}
          salespersons={activeSalespersons}
          onClose={() => setSelectedCustomer(null)}
          onCreateLead={() => {
            setCreateLeadCustomerId(selectedCustomer.id)
            setSelectedCustomer(null)
            setCreateLeadOpen(true)
          }}
          onEditProfile={() => {
            setEditCustomer(selectedCustomer)
            setSelectedCustomer(null)
          }}
          onReassigned={async (updated) => {
            setSelectedCustomer(updated)
            setFeedback(`Customer "${updated.full_name}" assigned cleanly.`)
            await loadData()
          }}
        />
      )}

      {/* Modals */}
      {(createCustomerOpen || editCustomer) && (
        <CustomerFormModal
          key={editCustomer?.id ?? 'new-customer'}
          open
          customer={editCustomer}
          projects={projects}
          salespersons={activeSalespersons}
          onClose={() => {
            setCreateCustomerOpen(false)
            setEditCustomer(null)
          }}
          onSaved={async (saved) => {
            setCreateCustomerOpen(false)
            setEditCustomer(null)
            setFeedback(`Customer "${saved.full_name}" saved.`)
            await loadData()
          }}
        />
      )}

      {createLeadOpen && (
        <CreateLeadModal
          key={createLeadCustomerId || 'new-lead'}
          open
          customers={customers}
          projects={projects}
          salespersons={activeSalespersons}
          defaultCustomerId={createLeadCustomerId}
          onClose={() => setCreateLeadOpen(false)}
          onCreated={async () => {
            setCreateLeadOpen(false)
            setFeedback('New sales lead created.')
            await loadData()
          }}
        />
      )}
    </div>
  )
}

function LeadDetailDrawer({
  lead,
  employees,
  employeeMap,
  projects,
  onClose,
  onUpdated,
}: {
  lead: LeadDetailItem | null
  employees: EmployeeItem[]
  employeeMap: Map<string, EmployeeItem>
  projects: ProjectItem[]
  onClose: () => void
  onUpdated: () => Promise<void>
}) {
  const [assigneeId, setAssigneeId] = useState(
    lead?.assigned_to_user_id || employees[0]?.id || '',
  )
  const [assignNote, setAssignNote] = useState('')
  const [status, setStatus] = useState<LeadStatus>(lead?.status || 'NEW')
  const [priority, setPriority] = useState<LeadPriority>(lead?.priority || 'MEDIUM')
  const [followUpAt, setFollowUpAt] = useState(() =>
    lead?.next_follow_up_at
      ? new Date(lead.next_follow_up_at).toISOString().slice(0, 16)
      : '',
  )
  const [activityNote, setActivityNote] = useState('')
  const [activityType, setActivityType] = useState<
    'NOTE_ADDED' | 'FOLLOW_UP_SCHEDULED' | 'FOLLOW_UP_COMPLETED'
  >('NOTE_ADDED')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!lead) return null

  const projectMap = new Map(projects.map((p) => [p.id, p]))
  const interestedProject = lead.interested_project_id
    ? projectMap.get(lead.interested_project_id)
    : undefined

  async function handleAssign(e: FormEvent) {
    e.preventDefault()
    if (!lead || !assigneeId) return
    setSaving(true)
    setError(null)
    try {
      await leadsApi.assign(lead.id, {
        assigned_to_user_id: assigneeId,
        note: assignNote.trim() || null,
      })
      setAssignNote('')
      await onUpdated()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Assignment failed.')
    } finally {
      setSaving(false)
    }
  }

  async function handleUpdateLead(e: FormEvent) {
    e.preventDefault()
    if (!lead) return
    setSaving(true)
    setError(null)
    try {
      await leadsApi.update(lead.id, {
        status,
        priority,
        next_follow_up_at: followUpAt ? new Date(followUpAt).toISOString() : null,
      })
      await onUpdated()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Update failed.')
    } finally {
      setSaving(false)
    }
  }

  async function handleAddActivity(e: FormEvent) {
    e.preventDefault()
    if (!lead || !activityNote.trim()) return
    setSaving(true)
    setError(null)
    try {
      await leadsApi.addActivity(lead.id, {
        activity_type: activityType,
        note: activityNote.trim(),
        follow_up_at:
          activityType === 'FOLLOW_UP_SCHEDULED' && followUpAt
            ? new Date(followUpAt).toISOString()
            : null,
      })
      setActivityNote('')
      await onUpdated()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to log note.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Drawer
      open
      onClose={onClose}
      title={lead.customer.full_name}
      subtitle={`${lead.customer.primary_phone} · ${interestedProject ? interestedProject.name : 'General Inquiry'}`}
      widthClass="max-w-2xl"
    >
      <div className="space-y-6">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        {/* Customer Info Card */}
        <Card className="p-4 bg-[#F8FAFC] text-xs space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-[#0F172A]">Buyer Profile</span>
            <div className="flex gap-1.5">
              <Badge tone={LEAD_STATUS_META[lead.status].tone}>
                {LEAD_STATUS_META[lead.status].label}
              </Badge>
              <Badge tone={LEAD_PRIORITY_META[lead.priority].tone}>
                {lead.priority}
              </Badge>
            </div>
          </div>
          <p className="text-[#64748B]">
            Budget:{' '}
            <strong className="text-[#0F172A]">
              {lead.customer.budget_min
                ? formatINRCompact(lead.customer.budget_min)
                : '—'}{' '}
              –{' '}
              {lead.customer.budget_max
                ? formatINRCompact(lead.customer.budget_max)
                : '—'}
            </strong>{' '}
            · Preference: {lead.customer.preferred_property_type || 'Any'}
          </p>
          {lead.customer.requirements && (
            <p className="text-[#64748B]">{lead.customer.requirements}</p>
          )}
        </Card>

        {/* Salesperson Assignment */}
        <form onSubmit={handleAssign} className="rounded-xl border border-[#E2E8F0] p-4 space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-[#0F172A]">
            <UserCheck className="h-4 w-4 text-[#2563EB]" />
            Assign / Reassign Salesperson
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Select
              id="lead-assign-user"
              label="Assigned Executive"
              value={assigneeId}
              onChange={(e) => setAssigneeId(e.target.value)}
            >
              {employees.map((sp) => (
                <option key={sp.id} value={sp.id}>
                  {sp.full_name}
                </option>
              ))}
            </Select>
            <Input
              id="lead-assign-note"
              label="Handover Note"
              value={assignNote}
              onChange={(e) => setAssignNote(e.target.value)}
              placeholder="Optional instructions"
            />
          </div>
          <div className="flex justify-end">
            <Button size="sm" type="submit" isLoading={saving} disabled={!assigneeId}>
              Save Assignment
            </Button>
          </div>
        </form>

        {/* Stage & Follow-up Update */}
        <form onSubmit={handleUpdateLead} className="rounded-xl border border-[#E2E8F0] p-4 space-y-3">
          <p className="text-xs font-semibold text-[#0F172A]">
            Pipeline Stage & Follow-up Schedule
          </p>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Select
              id="lead-stage"
              label="Stage"
              value={status}
              onChange={(e) => setStatus(e.target.value as LeadStatus)}
            >
              {LEAD_STATUS_ORDER.map((s) => (
                <option key={s} value={s}>
                  {LEAD_STATUS_META[s].label}
                </option>
              ))}
            </Select>
            <Select
              id="lead-priority"
              label="Priority"
              value={priority}
              onChange={(e) => setPriority(e.target.value as LeadPriority)}
            >
              <option value="HIGH">High</option>
              <option value="MEDIUM">Medium</option>
              <option value="LOW">Low</option>
            </Select>
            <Input
              id="lead-followup"
              label="Next Follow-up"
              type="datetime-local"
              value={followUpAt}
              onChange={(e) => setFollowUpAt(e.target.value)}
            />
          </div>
          <div className="flex justify-end">
            <Button size="sm" type="submit" variant="outline" isLoading={saving}>
              Update Stage / Schedule
            </Button>
          </div>
        </form>

        {/* Add Activity */}
        <form onSubmit={handleAddActivity} className="rounded-xl border border-[#E2E8F0] p-4 space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-[#0F172A]">
            <MessageSquarePlus className="h-4 w-4 text-[#2563EB]" />
            Log Follow-up Activity
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Select
              id="act-type"
              label="Activity Type"
              value={activityType}
              onChange={(e) =>
                setActivityType(
                  e.target.value as
                    | 'NOTE_ADDED'
                    | 'FOLLOW_UP_SCHEDULED'
                    | 'FOLLOW_UP_COMPLETED',
                )
              }
            >
              <option value="NOTE_ADDED">Note Added</option>
              <option value="FOLLOW_UP_SCHEDULED">Follow-up Scheduled</option>
              <option value="FOLLOW_UP_COMPLETED">Follow-up Completed</option>
            </Select>
            <div className="sm:col-span-2">
              <Input
                id="act-note"
                label="Summary Note"
                required
                value={activityNote}
                onChange={(e) => setActivityNote(e.target.value)}
                placeholder="Visited sample flat, prefers east-facing 2 BHK..."
              />
            </div>
          </div>
          <div className="flex justify-end">
            <Button size="sm" type="submit" isLoading={saving}>
              Append Activity
            </Button>
          </div>
        </form>

        {/* Immutable Timeline */}
        <div className="space-y-2.5">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-[#64748B]">
            Immutable Activity Timeline ({lead.activities.length})
          </h4>
          {lead.activities.length === 0 ? (
            <p className="text-xs text-[#64748B]">No activities logged yet.</p>
          ) : (
            <ul className="space-y-2">
              {lead.activities.map((act) => {
                const actor = act.actor_user_id
                  ? employeeMap.get(act.actor_user_id)
                  : undefined
                return (
                  <li
                    key={act.id}
                    className="rounded-xl border border-[#E2E8F0] p-3 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 font-semibold text-[#0F172A]">
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#2563EB]" />
                        {formatStatusLabel(act.activity_type)}
                        {act.previous_status && act.new_status
                          ? `: ${act.previous_status} → ${act.new_status}`
                          : ''}
                      </span>
                      <span className="text-[#64748B]">
                        {formatDateTime(act.created_at)}
                      </span>
                    </div>
                    {act.note && <p className="text-[#0F172A]">{act.note}</p>}
                    <p className="text-[11px] text-[#64748B]">
                      By {actor ? actor.full_name : 'System / Admin'}
                      {act.follow_up_at
                        ? ` · Follow-up: ${formatDateTime(act.follow_up_at)}`
                        : ''}
                    </p>
                  </li>
                )
              })}
            </ul>
          )}
        </div>
      </div>
    </Drawer>
  )
}

function CustomerDetailDrawer({
  customer,
  salespersons,
  onClose,
  onCreateLead,
  onEditProfile,
  onReassigned,
}: {
  customer: CustomerItem
  salespersons: EmployeeItem[]
  onClose: () => void
  onCreateLead: () => void
  onEditProfile: () => void
  onReassigned: (updated: CustomerItem) => Promise<void>
}) {
  const [assigneeId, setAssigneeId] = useState(
    customer.assigned_to_user_id || salespersons[0]?.id || '',
  )
  const [reassignOpenLeads, setReassignOpenLeads] = useState(true)
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleAssign(e: FormEvent) {
    e.preventDefault()
    if (!assigneeId) return
    setSaving(true)
    setError(null)
    try {
      const updated = await customersApi.assign(customer.id, {
        assigned_to_user_id: assigneeId,
        reassign_open_leads: reassignOpenLeads,
        note: note.trim() || null,
      })
      setNote('')
      await onReassigned(updated)
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to reassign customer.',
      )
    } finally {
      setSaving(false)
    }
  }

  return (
    <Drawer
      open
      onClose={onClose}
      title={customer.full_name}
      subtitle={`${customer.primary_phone} · ${customer.preferred_channel}`}
    >
      <div className="space-y-5 text-xs">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        <div className="flex flex-wrap gap-2">
          <Badge tone="neutral">{formatStatusLabel(customer.source)}</Badge>
          <Badge tone={customer.contact_consent ? 'success' : 'warning'}>
            {customer.contact_consent ? 'Contact Consent Given' : 'Consent Withheld'}
          </Badge>
          {customer.purchase_purpose && (
            <Badge tone="primary">
              {formatStatusLabel(customer.purchase_purpose)}
            </Badge>
          )}
        </div>

        <Card className="p-4 space-y-2">
          <div className="flex justify-between gap-2">
            <span className="text-[#64748B]">Primary / Alt Phone</span>
            <span className="font-medium text-[#0F172A]">
              {customer.primary_phone}
              {customer.alternate_phone ? ` / ${customer.alternate_phone}` : ''}
            </span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-[#64748B]">Email</span>
            <span className="font-medium text-[#0F172A]">{customer.email || '—'}</span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-[#64748B]">Budget</span>
            <span className="font-medium text-[#0F172A]">
              {customer.budget_min ? formatINRCompact(customer.budget_min) : '—'} –{' '}
              {customer.budget_max ? formatINRCompact(customer.budget_max) : '—'}
            </span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-[#64748B]">Preferred Type</span>
            <span className="font-medium text-[#0F172A]">
              {customer.preferred_property_type || '—'}
            </span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-[#64748B]">Preferred Location</span>
            <span className="font-medium text-[#0F172A]">
              {customer.preferred_location || '—'}
            </span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-[#64748B]">Timeline</span>
            <span className="font-medium text-[#0F172A]">
              {customer.expected_purchase_timeline || '—'}
            </span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-[#64748B]">Assigned To</span>
            <span className="font-medium text-[#0F172A]">
              {customer.assigned_to_name || 'Unassigned'}
            </span>
          </div>
          <div className="flex justify-between gap-2">
            <span className="text-[#64748B]">Created By</span>
            <span className="font-medium text-[#0F172A]">
              {customer.created_by_name || '—'} · {formatDateTime(customer.created_at)}
            </span>
          </div>
        </Card>

        {customer.requirements && (
          <div>
            <p className="font-semibold text-[#0F172A]">Requirements</p>
            <p className="mt-1 text-[#64748B] leading-relaxed">
              {customer.requirements}
            </p>
          </div>
        )}
        {customer.notes && (
          <div>
            <p className="font-semibold text-[#0F172A]">Notes</p>
            <p className="mt-1 text-[#64748B] leading-relaxed">{customer.notes}</p>
          </div>
        )}

        <form onSubmit={handleAssign} className="rounded-xl border border-[#E2E8F0] p-3.5 space-y-3">
          <div className="flex items-center gap-2 font-semibold text-[#0F172A]">
            <UserCheck className="h-4 w-4 text-[#2563EB]" />
            Assign / Reassign Customer Ownership
          </div>
          <Select
            id="cust-reassign-user"
            label="Assigned Salesperson"
            value={assigneeId}
            onChange={(e) => setAssigneeId(e.target.value)}
          >
            {salespersons.map((sp) => (
              <option key={sp.id} value={sp.id}>
                {sp.full_name}
              </option>
            ))}
          </Select>
          <Input
            id="cust-reassign-note"
            label="Transfer Note (optional)"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Reason for territory / owner change"
          />
          <label className="flex items-center gap-2 text-xs text-[#0F172A]">
            <input
              type="checkbox"
              checked={reassignOpenLeads}
              onChange={(e) => setReassignOpenLeads(e.target.checked)}
              className="h-4 w-4 rounded border-[#E2E8F0] text-[#2563EB]"
            />
            Also transfer open leads for this buyer
          </label>
          <Button size="sm" type="submit" isLoading={saving} disabled={!assigneeId}>
            Save Owner Assignment
          </Button>
        </form>

        <div className="flex gap-2">
          <Button size="sm" onClick={onCreateLead}>
            Create Lead for Buyer
          </Button>
          <Button size="sm" variant="outline" onClick={onEditProfile}>
            Edit Profile
          </Button>
        </div>
      </div>
    </Drawer>
  )
}

function CustomerFormModal({
  open,
  customer,
  projects,
  salespersons,
  onClose,
  onSaved,
}: {
  open: boolean
  customer: CustomerItem | null
  projects: ProjectItem[]
  salespersons: EmployeeItem[]
  onClose: () => void
  onSaved: (customer: CustomerItem) => void
}) {
  const [fullName, setFullName] = useState(customer?.full_name || '')
  const [primaryPhone, setPrimaryPhone] = useState(customer?.primary_phone || '')
  const [alternatePhone, setAlternatePhone] = useState(customer?.alternate_phone || '')
  const [email, setEmail] = useState(customer?.email || '')
  const [budgetMin, setBudgetMin] = useState(
    customer?.budget_min ? String(customer.budget_min) : '',
  )
  const [budgetMax, setBudgetMax] = useState(
    customer?.budget_max ? String(customer.budget_max) : '',
  )
  const [preferredLocation, setPreferredLocation] = useState(
    customer?.preferred_location || '',
  )
  const [preferredType, setPreferredType] = useState(
    customer?.preferred_property_type || '2 BHK',
  )
  const [purchasePurpose, setPurchasePurpose] = useState<PurchasePurpose | ''>(
    customer?.purchase_purpose || '',
  )
  const [expectedTimeline, setExpectedTimeline] = useState(
    customer?.expected_purchase_timeline || '',
  )
  const [source, setSource] = useState(customer?.source || 'WALK_IN')
  const [preferredChannel, setPreferredChannel] = useState<PreferredChannel>(
    customer?.preferred_channel || 'PHONE',
  )
  const [requirements, setRequirements] = useState(customer?.requirements || '')
  const [notes, setNotes] = useState(customer?.notes || '')
  const [projectId, setProjectId] = useState('')
  const [assignedToUserId, setAssignedToUserId] = useState('')
  const [followUpAt, setFollowUpAt] = useState('')
  const [contactConsent, setContactConsent] = useState(
    customer?.contact_consent ?? true,
  )
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      const basePayload = {
        full_name: fullName.trim(),
        alternate_phone: alternatePhone.trim() || null,
        email: email.trim() || null,
        budget_min: budgetMin ? Number(budgetMin) : null,
        budget_max: budgetMax ? Number(budgetMax) : null,
        preferred_location: preferredLocation.trim() || null,
        preferred_property_type: preferredType || null,
        purchase_purpose: (purchasePurpose || null) as PurchasePurpose | null,
        expected_purchase_timeline: expectedTimeline.trim() || null,
        requirements: requirements.trim() || null,
        notes: notes.trim() || null,
        source,
        contact_consent: contactConsent,
        preferred_channel: preferredChannel,
      }
      const saved = customer
        ? await customersApi.update(customer.id, basePayload)
        : await customersApi.create({
            ...basePayload,
            primary_phone: primaryPhone.trim(),
            interested_project_id: projectId || null,
            assigned_to_user_id: assignedToUserId || null,
            next_follow_up_at: followUpAt
              ? new Date(followUpAt).toISOString()
              : null,
          })
      onSaved(saved)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to save customer.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={customer ? `Edit Buyer — ${customer.full_name}` : 'Register Customer'}
    >
      <form onSubmit={handleSubmit} className="space-y-4 max-h-[75vh] overflow-y-auto pr-1">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Input
            id="cust-name"
            label="Full Name"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="Priya Deshmukh"
          />
          <Input
            id="cust-phone"
            label="Primary Phone"
            required
            disabled={Boolean(customer)}
            value={primaryPhone}
            onChange={(e) => setPrimaryPhone(e.target.value)}
            placeholder="+919820011223"
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Input
            id="cust-alt-phone"
            label="Alternative Phone"
            value={alternatePhone}
            onChange={(e) => setAlternatePhone(e.target.value)}
            placeholder="+9198200..."
          />
          <Input
            id="cust-email"
            label="Email Address"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="buyer@example.com"
          />
          <Input
            id="cust-loc"
            label="Preferred Location"
            value={preferredLocation}
            onChange={(e) => setPreferredLocation(e.target.value)}
            placeholder="Baner / Wakad"
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <Input
            id="cust-bmin"
            label="Budget Min (₹)"
            type="number"
            min={0}
            value={budgetMin}
            onChange={(e) => setBudgetMin(e.target.value)}
            placeholder="4500000"
          />
          <Input
            id="cust-bmax"
            label="Budget Max (₹)"
            type="number"
            min={0}
            value={budgetMax}
            onChange={(e) => setBudgetMax(e.target.value)}
            placeholder="6000000"
          />
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Select
            id="cust-type"
            label="Requirement"
            value={preferredType}
            onChange={(e) => setPreferredType(e.target.value)}
          >
            <option value="">Unspecified</option>
            {PROPERTY_REQUIREMENT_OPTIONS.map((opt) => (
              <option key={opt} value={opt}>
                {opt === 'COMMERCIAL' ? 'Commercial' : opt === 'OTHER' ? 'Other' : opt}
              </option>
            ))}
          </Select>

          <Select
            id="cust-purpose"
            label="Purpose"
            value={purchasePurpose}
            onChange={(e) =>
              setPurchasePurpose(e.target.value as PurchasePurpose | '')
            }
          >
            <option value="">Select</option>
            <option value="SELF_USE">Self-Use</option>
            <option value="INVESTMENT">Investment</option>
          </Select>

          <Select
            id="cust-timeline"
            label="Timeline"
            value={expectedTimeline}
            onChange={(e) => setExpectedTimeline(e.target.value)}
          >
            <option value="">Flexible</option>
            {PURCHASE_TIMELINE_OPTIONS.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </Select>

          <Select
            id="cust-source"
            label="Source"
            value={source}
            onChange={(e) => setSource(e.target.value)}
          >
            {CUSTOMER_SOURCES.map((s) => (
              <option key={s} value={s}>
                {formatStatusLabel(s)}
              </option>
            ))}
          </Select>
        </div>

        {!customer && (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Select
              id="cust-project"
              label="Interested Project"
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
            >
              <option value="">General / Optional</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
            <Select
              id="cust-owner"
              label="Assign Salesperson"
              value={assignedToUserId}
              onChange={(e) => setAssignedToUserId(e.target.value)}
            >
              <option value="">Unassigned</option>
              {salespersons.map((sp) => (
                <option key={sp.id} value={sp.id}>
                  {sp.full_name}
                </option>
              ))}
            </Select>
            <Input
              id="cust-followup"
              label="Follow-up Date"
              type="datetime-local"
              value={followUpAt}
              onChange={(e) => setFollowUpAt(e.target.value)}
            />
          </div>
        )}

        <Select
          id="cust-channel"
          label="Preferred Channel"
          value={preferredChannel}
          onChange={(e) =>
            setPreferredChannel(e.target.value as PreferredChannel)
          }
        >
          <option value="PHONE">Phone</option>
          <option value="WHATSAPP">WhatsApp</option>
          <option value="EMAIL">Email</option>
          <option value="SMS">SMS</option>
        </Select>

        <Textarea
          id="cust-req"
          label="Additional Requirements"
          value={requirements}
          onChange={(e) => setRequirements(e.target.value)}
          placeholder="Looking for higher floor unit with covered parking..."
          rows={2}
        />

        <Textarea
          id="cust-notes"
          label="Initial Notes"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Conversation notes or referral context..."
          rows={2}
        />

        <label className="flex items-center gap-2 text-xs font-medium text-[#0F172A]">
          <input
            type="checkbox"
            checked={contactConsent}
            onChange={(e) => setContactConsent(e.target.checked)}
            className="h-4 w-4 rounded border-[#E2E8F0] text-[#2563EB]"
          />
          Customer consented to sales follow-ups
        </label>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saving}>
            Save Customer
          </Button>
        </div>
      </form>
    </Modal>
  )
}

function CreateLeadModal({
  open,
  customers,
  projects,
  salespersons,
  defaultCustomerId,
  onClose,
  onCreated,
}: {
  open: boolean
  customers: CustomerItem[]
  projects: ProjectItem[]
  salespersons: EmployeeItem[]
  defaultCustomerId: string
  onClose: () => void
  onCreated: () => void
}) {
  const [customerId, setCustomerId] = useState(
    defaultCustomerId || customers[0]?.id || '',
  )
  const [projectId, setProjectId] = useState('')
  const [assignedTo, setAssignedTo] = useState('')
  const [priority, setPriority] = useState<LeadPriority>('MEDIUM')
  const [followUpAt, setFollowUpAt] = useState('')
  const [notes, setNotes] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!customerId) {
      setError('Select or register a customer first.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      await leadsApi.create({
        customer_id: customerId,
        interested_project_id: projectId || null,
        assigned_to_user_id: assignedTo || null,
        priority,
        next_follow_up_at: followUpAt
          ? new Date(followUpAt).toISOString()
          : null,
        notes: notes.trim() || null,
      })
      setNotes('')
      onCreated()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to create lead.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Create Sales Lead">
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        <Select
          id="new-lead-customer"
          label="Customer"
          required
          value={customerId}
          onChange={(e) => setCustomerId(e.target.value)}
        >
          <option value="">Select Customer</option>
          {customers.map((c) => (
            <option key={c.id} value={c.id}>
              {c.full_name} ({c.primary_phone})
            </option>
          ))}
        </Select>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Select
            id="new-lead-project"
            label="Interested Project"
            value={projectId}
            onChange={(e) => setProjectId(e.target.value)}
          >
            <option value="">Undecided / Any Project</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>

          <Select
            id="new-lead-assignee"
            label="Assign Salesperson"
            value={assignedTo}
            onChange={(e) => setAssignedTo(e.target.value)}
          >
            <option value="">Leave Unassigned</option>
            {salespersons.map((sp) => (
              <option key={sp.id} value={sp.id}>
                {sp.full_name}
              </option>
            ))}
          </Select>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <Select
            id="new-lead-prio"
            label="Priority"
            value={priority}
            onChange={(e) => setPriority(e.target.value as LeadPriority)}
          >
            <option value="HIGH">High</option>
            <option value="MEDIUM">Medium</option>
            <option value="LOW">Low</option>
          </Select>
          <Input
            id="new-lead-followup"
            label="Next Follow-up"
            type="datetime-local"
            value={followUpAt}
            onChange={(e) => setFollowUpAt(e.target.value)}
          />
        </div>

        <Textarea
          id="new-lead-notes"
          label="Initial Context / Notes"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saving} disabled={!customerId}>
            Create Lead
          </Button>
        </div>
      </form>
    </Modal>
  )
}
