import { useCallback, useEffect, useState } from 'react'
import {
  AlertTriangle,
  Clock,
  PhoneCall,
  PhoneIncoming,
  PhoneOff,
  RefreshCw,
  Settings,
  Volume2,
} from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'

import { SecureAudioPlayer } from '../components/SecureAudioPlayer'
import { TranscriptionDetailModal } from '../components/TranscriptionDetailModal'
import { Button } from '../components/ui/Button'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import { Select } from '../components/ui/FormControls'
import { Input } from '../components/ui/Input'
import { Modal } from '../components/ui/Modal'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import { ApiError, callingApi, employeesApi } from '../lib/api'
import {
  BUSINESS_CONVERSATION_STATUS_META,
  CALL_STATUS_META,
  formatDateTime,
  formatDuration,
  RECORDING_STATUS_META,
} from '../lib/format'
import type {
  BusinessCallItem,
  CallingSummaryResponse,
  CallStatus,
  EmployeeItem,
  RecordingStatus,
  TelephonyConfigItem,
} from '../types/api'

const CALL_STATUS_OPTIONS: CallStatus[] = [
  'INITIATED',
  'QUEUED',
  'RINGING',
  'SALESPERSON_ANSWERED',
  'IN_PROGRESS',
  'COMPLETED',
  'BUSY',
  'NO_ANSWER',
  'FAILED',
  'CANCELED',
]

const RECORDING_STATUS_OPTIONS: RecordingStatus[] = [
  'STORED',
  'PENDING',
  'PROVIDER_READY',
  'DOWNLOADING',
  'FAILED_DOWNLOAD',
  'DELETED',
  'NONE',
]

export function CallsPage() {
  const [summary, setSummary] = useState<CallingSummaryResponse | null>(null)
  const [calls, setCalls] = useState<BusinessCallItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const pageSize = 15

  const [config, setConfig] = useState<TelephonyConfigItem | null>(null)
  const [employees, setEmployees] = useState<EmployeeItem[]>([])

  const [search, setSearch] = useState('')
  const [employeeFilter, setEmployeeFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState<CallStatus | ''>('')
  const [recordingFilter, setRecordingFilter] = useState<RecordingStatus | ''>('')
  const [typeFilter, setTypeFilter] = useState<'ALL' | 'REAL' | 'SIMULATED'>('ALL')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [searchParams, setSearchParams] = useSearchParams()
  const [selectedCallId, setSelectedCallId] = useState<string | null>(() =>
    searchParams.get('callId'),
  )
  const [selectedCall, setSelectedCall] = useState<BusinessCallItem | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [syncingCall, setSyncingCall] = useState(false)
  const [retryingRowId, setRetryingRowId] = useState<string | null>(null)
  const [conversationModalState, setConversationModalState] = useState<{
    recordingId: string
    initialTab?: 'speaker' | 'segments' | 'paragraph' | 'analysis' | 'price' | 'pipeline'
    initialSeekSeconds?: number | null
  } | null>(() => {
    const qpRecordingId = searchParams.get('recordingId')
    if (!qpRecordingId) return null
    const qpTime = searchParams.get('t')
    const parsedT = qpTime !== null ? Number(qpTime) : null
    const qpAiTab = searchParams.get('aiTab') as
      | 'speaker'
      | 'segments'
      | 'paragraph'
      | 'analysis'
      | 'price'
      | 'pipeline'
      | null
    return {
      recordingId: qpRecordingId,
      initialTab: qpAiTab || 'speaker',
      initialSeekSeconds:
        parsedT !== null && !Number.isNaN(parsedT) ? parsedT : null,
    }
  })

  const buildFilterParams = useCallback(() => {
    const isSimulated =
      typeFilter === 'SIMULATED'
        ? true
        : typeFilter === 'REAL'
          ? false
          : undefined
    return {
      employee_id: employeeFilter || undefined,
      status: statusFilter || undefined,
      recording_status: recordingFilter || undefined,
      is_simulated: isSimulated,
      search: search.trim() || undefined,
      date_from: dateFrom ? `${dateFrom}T00:00:00Z` : undefined,
      date_to: dateTo ? `${dateTo}T23:59:59Z` : undefined,
    }
  }, [
    dateFrom,
    dateTo,
    employeeFilter,
    recordingFilter,
    search,
    statusFilter,
    typeFilter,
  ])

  const fetchDashboardData = useCallback(async () => {
    const filters = buildFilterParams()
    const [summaryRes, listRes, cfgRes, empRes] = await Promise.all([
      callingApi.summary(filters),
      callingApi.listCalls({ ...filters, page, page_size: pageSize }),
      callingApi.getConfig(),
      employeesApi.list(),
    ])
    return { summaryRes, listRes, cfgRes, empRes }
  }, [buildFilterParams, page])

  const loadDashboard = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const { summaryRes, listRes, cfgRes, empRes } = await fetchDashboardData()
      setSummary(summaryRes)
      setCalls(listRes.items)
      setTotal(listRes.total)
      setConfig(cfgRes)
      setEmployees(empRes)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to load Calls & Recordings analytics.',
      )
    } finally {
      setLoading(false)
    }
  }, [fetchDashboardData])

  useEffect(() => {
    let active = true
    fetchDashboardData()
      .then(({ summaryRes, listRes, cfgRes, empRes }) => {
        if (!active) return
        setSummary(summaryRes)
        setCalls(listRes.items)
        setTotal(listRes.total)
        setConfig(cfgRes)
        setEmployees(empRes)
        setError(null)
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load Calls & Recordings analytics.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [fetchDashboardData])

  const loadCallDetail = useCallback(async (callId: string) => {
    setSelectedCallId(callId)
    setDetailLoading(true)
    setDetailError(null)
    try {
      const detail = await callingApi.getCall(callId)
      setSelectedCall(detail)
    } catch (err) {
      setDetailError(
        err instanceof ApiError ? err.message : 'Unable to load call details.',
      )
    } finally {
      setDetailLoading(false)
    }
  }, [])

  // Fetch deep-linked call details asynchronously cleanly without synchronous setState in effect
  useEffect(() => {
    const qpCallId = searchParams.get('callId')
    if (!qpCallId) return
    let active = true
    callingApi
      .getCall(qpCallId)
      .then((detail) => {
        if (!active) return
        setSelectedCall(detail)
        setDetailError(null)
      })
      .catch((err) => {
        if (!active) return
        setDetailError(
          err instanceof ApiError ? err.message : 'Unable to load call details.',
        )
      })
    return () => {
      active = false
    }
  }, [searchParams])

  async function handleSyncSelectedCall() {
    if (!selectedCallId) return
    setSyncingCall(true)
    setDetailError(null)
    try {
      const updated = await callingApi.syncCall(selectedCallId)
      setSelectedCall(updated)
      await loadDashboard()
    } catch (err) {
      setDetailError(
        err instanceof ApiError ? err.message : 'Failed to synchronize call status.',
      )
    } finally {
      setSyncingCall(false)
    }
  }

  async function handleQuickRetryDownload(callId: string) {
    setRetryingRowId(callId)
    setError(null)
    try {
      await callingApi.retryRecordingDownload(callId)
      await loadDashboard()
      if (selectedCallId === callId) {
        await loadCallDetail(callId)
      }
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Recording download retry failed.',
      )
    } finally {
      setRetryingRowId(null)
    }
  }

  function clearAllFilters() {
    setSearch('')
    setEmployeeFilter('')
    setStatusFilter('')
    setRecordingFilter('')
    setTypeFilter('ALL')
    setDateFrom('')
    setDateTo('')
    setPage(1)
  }

  const totalPages = Math.max(Math.ceil(total / pageSize), 1)

  return (
    <div className="space-y-6">
      {/* Header & Actions */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-[#0F172A]">
            Calls &amp; Recordings
          </h1>
          <p className="text-sm text-[#64748B]">
            Company-isolated Click-to-Call audit trail, consent records, and private audio playback.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {config && (
            <Badge tone={config.is_simulation_mode ? 'warning' : 'navy'}>
              {config.is_simulation_mode
                ? 'Test Simulation Mode'
                : config.provider_name === 'AUTHORIZED_DEVICE_SIM'
                  ? 'Business SIM Calling'
                  : 'Cloud Telephony'}
            </Badge>
          )}
          <Link to="/calling-settings">
            <Button variant="outline" leftIcon={<Settings className="h-4 w-4" />}>
              Calling Settings
            </Button>
          </Link>
          <Button
            variant="outline"
            onClick={loadDashboard}
            leftIcon={<RefreshCw className="h-4 w-4" />}
          >
            Refresh
          </Button>
        </div>
      </div>

      {/* Persistent Simulation or Readiness Banner */}
      {config?.is_simulation_mode && (
        <AlertBanner
          tone="warning"
          title="Test Simulation Mode Active"
          action={
            <Link to="/calling-settings">
              <Button size="sm" variant="outline">
                Calling Settings
              </Button>
            </Link>
          }
        >
          Calling currently runs in <strong>Test Simulation</strong> mode. Simulated calls and test sample recordings do not connect to customer phones and are separated from live business metrics.
        </AlertBanner>
      )}

      {config && config.provider_name === 'EXOTEL' && !config.exotel_ready_for_production && (
        <AlertBanner
          tone="error"
          title="Cloud Telephony Setup Incomplete"
          action={
            <Link to="/calling-settings">
              <Button size="sm" variant="outline">
                Review Settings
              </Button>
            </Link>
          }
        >
          {config.blocking_reasons[0] ||
            'Verify telephony credentials, business KYC, webhook security, and pre-call customer disclosure before live calls.'}
        </AlertBanner>
      )}

      {error && <AlertBanner tone="error">{error}</AlertBanner>}

      {/* Full Backend Aggregate KPI Row */}
      {loading && !summary ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-28 w-full" />
          ))}
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <Card className="p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-[#64748B]">Total Calls</span>
              <PhoneCall className="h-4 w-4 text-[#2563EB]" />
            </div>
            <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
              {summary?.total_calls ?? 0}
            </p>
            <p className="mt-1 text-xs text-[#64748B]">
              {summary?.real_calls ?? 0} live · {summary?.simulated_calls ?? 0} simulated
            </p>
          </Card>

          <Card className="p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-[#64748B]">Connected Calls</span>
              <PhoneIncoming className="h-4 w-4 text-[#10B981]" />
            </div>
            <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
              {summary?.connected_calls ?? 0}
            </p>
            <p className="mt-1 text-xs text-[#64748B]">
              Answered &amp; completed calls
            </p>
          </Card>

          <Card className="p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-[#64748B]">
                Failed &amp; Unanswered
              </span>
              <PhoneOff className="h-4 w-4 text-[#EF4444]" />
            </div>
            <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
              {summary?.failed_and_unanswered_calls ?? 0}
            </p>
            <p className="mt-1 text-xs text-[#64748B]">
              Busy, no-answer, canceled, failed
            </p>
          </Card>

          <Card className="p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-[#64748B]">
                Conversation Duration
              </span>
              <Clock className="h-4 w-4 text-[#2563EB]" />
            </div>
            <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
              {formatDuration(summary?.total_conversation_duration_seconds)}
            </p>
            <p className="mt-1 text-xs text-[#64748B]">
              Total ring+call: {formatDuration(summary?.total_duration_seconds)}
            </p>
          </Card>

          <Card className="p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-[#64748B]">
                Available Recordings
              </span>
              <Volume2 className="h-4 w-4 text-[#10B981]" />
            </div>
            <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
              {summary?.available_recordings ?? 0}
            </p>
            <p className="mt-1 text-xs text-[#64748B]">
              {(summary?.failed_recording_downloads ?? 0) > 0 ? (
                <span className="text-[#EF4444] font-medium">
                  {summary?.failed_recording_downloads} download failed
                </span>
              ) : (
                'Private encrypted storage'
              )}
            </p>
          </Card>
        </div>
      )}

      {/* Employee-wise Calling Activity Breakdown */}
      {summary && summary.employee_breakdown.length > 0 && (
        <Card className="p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#0F172A]">
                Employee Calling Activity
              </h2>
              <p className="text-xs text-[#64748B]">
                Full server-side totals matching current filter criteria.
              </p>
            </div>
            {employeeFilter && (
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  setEmployeeFilter('')
                  setPage(1)
                }}
              >
                Show All Employees
              </Button>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#E2E8F0] text-[#64748B]">
                  <th className="py-2 pr-4 font-semibold">Employee</th>
                  <th className="py-2 pr-4 font-semibold">Calls</th>
                  <th className="py-2 pr-4 font-semibold">Connected</th>
                  <th className="py-2 pr-4 font-semibold">Failed / Missed</th>
                  <th className="py-2 pr-4 font-semibold">Talk Duration</th>
                  <th className="py-2 pr-4 font-semibold">Recordings</th>
                  <th className="py-2 text-right font-semibold">Filter</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {summary.employee_breakdown.map((row) => (
                  <tr key={row.employee_id} className="hover:bg-[#F8FAFC]">
                    <td className="py-2.5 pr-4 font-medium text-[#0F172A]">
                      {row.employee_name}
                    </td>
                    <td className="py-2.5 pr-4 tabular-nums">{row.total_calls}</td>
                    <td className="py-2.5 pr-4 tabular-nums text-emerald-700">
                      {row.connected_calls}
                    </td>
                    <td className="py-2.5 pr-4 tabular-nums text-amber-700">
                      {row.failed_or_unanswered}
                    </td>
                    <td className="py-2.5 pr-4 tabular-nums">
                      {formatDuration(row.total_conversation_duration_seconds)}
                    </td>
                    <td className="py-2.5 pr-4 tabular-nums">
                      {row.available_recordings}
                    </td>
                    <td className="py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => {
                          setEmployeeFilter(row.employee_id)
                          setPage(1)
                        }}
                        className="text-xs font-medium text-[#2563EB] hover:underline"
                      >
                        Filter
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Search & Multi-Criteria Filters */}
      <Card className="p-4">
        <div className="grid gap-3 md:grid-cols-6">
          <div className="md:col-span-2">
            <Input
              id="calls-search"
              label="Search Customer or Call SID"
              placeholder="Search customer name, phone, or SID..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
            />
          </div>

          <Select
            id="filter-emp"
            label="Employee"
            value={employeeFilter}
            onChange={(e) => {
              setEmployeeFilter(e.target.value)
              setPage(1)
            }}
          >
            <option value="">All Employees</option>
            {employees.map((emp) => (
              <option key={emp.id} value={emp.id}>
                {emp.full_name}
              </option>
            ))}
          </Select>

          <Select
            id="filter-call-status"
            label="Call Status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as CallStatus | '')
              setPage(1)
            }}
          >
            <option value="">All Statuses</option>
            {CALL_STATUS_OPTIONS.map((st) => (
              <option key={st} value={st}>
                {CALL_STATUS_META[st].label}
              </option>
            ))}
          </Select>

          <Select
            id="filter-rec-status"
            label="Recording Status"
            value={recordingFilter}
            onChange={(e) => {
              setRecordingFilter(e.target.value as RecordingStatus | '')
              setPage(1)
            }}
          >
            <option value="">All Recordings</option>
            {RECORDING_STATUS_OPTIONS.map((st) => (
              <option key={st} value={st}>
                {RECORDING_STATUS_META[st].label}
              </option>
            ))}
          </Select>

          <Select
            id="filter-type"
            label="Mode"
            value={typeFilter}
            onChange={(e) => {
              setTypeFilter(e.target.value as 'ALL' | 'REAL' | 'SIMULATED')
              setPage(1)
            }}
          >
            <option value="ALL">All Calls</option>
            <option value="REAL">Real PSTN Only</option>
            <option value="SIMULATED">Simulated Only</option>
          </Select>
        </div>

        <div className="mt-3 flex flex-wrap items-end justify-between gap-3 border-t border-[#E2E8F0] pt-3">
          <div className="flex flex-wrap items-end gap-3">
            <Input
              id="filter-date-from"
              type="date"
              label="From Date"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value)
                setPage(1)
              }}
            />
            <Input
              id="filter-date-to"
              type="date"
              label="To Date"
              value={dateTo}
              onChange={(e) => {
                setDateTo(e.target.value)
                setPage(1)
              }}
            />
          </div>
          <Button size="sm" variant="ghost" onClick={clearAllFilters}>
            Reset Filters
          </Button>
        </div>
      </Card>

      {/* Calls Table */}
      <Card className="overflow-hidden">
        {loading ? (
          <div className="p-6 space-y-3">
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
          </div>
        ) : calls.length === 0 ? (
          <div className="p-8">
            <EmptyState
              icon={<PhoneCall className="h-5 w-5" />}
              title="No business conversations recorded yet"
              description="Your team's business conversations will appear here once calls are placed from authorized office networks."
            />
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                  <tr>
                    <th className="px-4 py-3">Customer</th>
                    <th className="px-4 py-3">Employee</th>
                    <th className="px-4 py-3">Call Status</th>
                    <th className="px-4 py-3">Notice &amp; Mode</th>
                    <th className="px-4 py-3">Duration</th>
                    <th className="px-4 py-3">Recording</th>
                    <th className="px-4 py-3">Initiated</th>
                    <th className="px-4 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {calls.map((call) => {
                    const callMeta = CALL_STATUS_META[call.status]
                    const recMeta = RECORDING_STATUS_META[call.recording_status]
                    return (
                      <tr key={call.id} className="hover:bg-[#F8FAFC]">
                        <td className="px-4 py-3">
                          <div className="font-medium text-[#0F172A]">
                            {call.customer_name || 'Customer'}
                          </div>
                          <div className="text-xs text-[#64748B] font-mono">
                            {call.to_number_masked}
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <div className="text-[#0F172A]">
                            {call.employee_name || 'Salesperson'}
                          </div>
                          <div className="text-xs text-[#64748B] font-mono">
                            {call.verified_client_ip || '—'}
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <Badge tone={callMeta.tone}>{callMeta.label}</Badge>
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex flex-wrap gap-1">
                            {call.is_simulated ? (
                              <Badge tone="warning">Simulated</Badge>
                            ) : (
                              <Badge tone="navy">{call.provider_name}</Badge>
                            )}
                            <Badge tone="neutral">
                              {call.consent_notice_status.replaceAll('_', ' ')}
                            </Badge>
                          </div>
                        </td>
                        <td className="px-4 py-3 tabular-nums text-xs text-[#0F172A]">
                          {formatDuration(
                            call.conversation_duration_seconds ?? call.duration_seconds,
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-1.5">
                            <Badge tone={recMeta.tone}>{recMeta.label}</Badge>
                            {call.recording_status === 'FAILED_DOWNLOAD' && (
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => handleQuickRetryDownload(call.id)}
                                isLoading={retryingRowId === call.id}
                              >
                                Retry
                              </Button>
                            )}
                          </div>
                        </td>
                        <td className="px-4 py-3 text-xs text-[#64748B]">
                          {formatDateTime(call.initiated_at)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => loadCallDetail(call.id)}
                          >
                            Inspect
                          </Button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#E2E8F0] px-4 py-3 text-xs text-[#64748B]">
              <span>
                Page {page} of {totalPages} · {total} call records
              </span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(p - 1, 1))}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(p + 1, totalPages))}
                >
                  Next
                </Button>
              </div>
            </div>
          </>
        )}
      </Card>

      {/* Detailed Call Timeline & Recording Playback Modal */}
      <Modal
        open={selectedCallId !== null}
        onClose={() => {
          setSelectedCallId(null)
          setSelectedCall(null)
          setDetailError(null)
          if (searchParams.has('callId')) {
            const next = new URLSearchParams(searchParams)
            next.delete('callId')
            setSearchParams(next, { replace: true })
          }
        }}
        title={
          selectedCall
            ? `Call Detail · ${selectedCall.customer_name || 'Customer'}`
            : 'Call Detail'
        }
        description={
          selectedCall?.provider_call_sid
            ? `Provider SID: ${selectedCall.provider_call_sid}`
            : undefined
        }
      >
        {detailLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-20 w-full" />
            <Skeleton className="h-32 w-full" />
          </div>
        ) : detailError ? (
          <AlertBanner tone="error">{detailError}</AlertBanner>
        ) : selectedCall ? (
          <div className="max-h-[75vh] space-y-4 overflow-y-auto pr-1">
            {selectedCall.is_simulated && (
              <AlertBanner tone="warning" title="Test Simulation Call">
                {selectedCall.simulation_disclaimer ||
                  'Simulated test call only — not placed over a cellular network and excluded from live metrics.'}
              </AlertBanner>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5">
                <Badge tone={CALL_STATUS_META[selectedCall.status].tone}>
                  {CALL_STATUS_META[selectedCall.status].label}
                </Badge>
                <Badge tone="neutral">
                  {selectedCall.network_verification_status} ({selectedCall.verified_client_ip || '—'})
                </Badge>
              </div>
              <Button
                size="sm"
                variant="outline"
                onClick={handleSyncSelectedCall}
                isLoading={syncingCall}
                leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
              >
                Sync Status
              </Button>
            </div>

            {selectedCall.failure_reason && (
              <AlertBanner tone="error" title="Call Failure">
                {selectedCall.failure_reason}
              </AlertBanner>
            )}

            <dl className="grid grid-cols-2 gap-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs">
              <div>
                <dt className="text-[#64748B]">Employee Leg</dt>
                <dd className="font-medium text-[#0F172A]">
                  {selectedCall.employee_name} ({selectedCall.from_number_masked})
                </dd>
              </div>
              <div>
                <dt className="text-[#64748B]">Customer Leg</dt>
                <dd className="font-medium text-[#0F172A]">
                  {selectedCall.customer_name} ({selectedCall.to_number_masked})
                </dd>
              </div>
              <div>
                <dt className="text-[#64748B]">ExoPhone Caller ID</dt>
                <dd className="font-mono text-[#0F172A]">
                  {selectedCall.caller_id_number || '—'}
                </dd>
              </div>
              <div>
                <dt className="text-[#64748B]">Conversation Duration</dt>
                <dd className="font-medium text-[#0F172A]">
                  {formatDuration(selectedCall.conversation_duration_seconds)} (Total:{' '}
                  {formatDuration(selectedCall.duration_seconds)})
                </dd>
              </div>
              <div className="col-span-2">
                <dt className="text-[#64748B]">Consent &amp; Recording Notice</dt>
                <dd className="text-[#0F172A]">
                  <strong>{selectedCall.consent_notice_status}</strong> · Acknowledged:{' '}
                  {formatDateTime(selectedCall.salesperson_notice_acknowledged_at)}
                  {selectedCall.consent_notice_text && (
                    <p className="mt-1 italic text-[#64748B]">
                      &ldquo;{selectedCall.consent_notice_text}&rdquo;
                    </p>
                  )}
                </dd>
              </div>
            </dl>

            {selectedCall.recording ? (
              <SecureAudioPlayer
                callId={selectedCall.id}
                recording={selectedCall.recording}
                isSimulated={selectedCall.is_simulated}
                onRecordingUpdated={async () => {
                  await loadCallDetail(selectedCall.id)
                  await loadDashboard()
                }}
              />
            ) : (
              <AlertBanner tone="info">
                No recording record created for this call ({selectedCall.recording_status}).
              </AlertBanner>
            )}

            <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-xs space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-[#0F172A]">
                  Conversation Transcript, Summary &amp; Risk Audit
                </span>
                {selectedCall.ai_business_status ? (
                  <Badge
                    tone={
                      BUSINESS_CONVERSATION_STATUS_META[selectedCall.ai_business_status]
                        ?.tone || 'neutral'
                    }
                  >
                    {BUSINESS_CONVERSATION_STATUS_META[selectedCall.ai_business_status]
                      ?.label || selectedCall.ai_business_status}
                  </Badge>
                ) : (
                  <Badge tone="neutral">
                    {selectedCall.recording?.status === 'AVAILABLE'
                      ? 'Awaiting Analysis'
                      : 'Recording Pending'}
                  </Badge>
                )}
              </div>
              {selectedCall.ai_recording_id ? (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-[#475569]">
                    Inspect the full multilingual speaker transcript, audio playback, policy concerns, and price verification report.
                  </p>
                  <Button
                    type="button"
                    size="sm"
                    variant="primary"
                    onClick={() =>
                      setConversationModalState({
                        recordingId: selectedCall.ai_recording_id!,
                        initialTab: 'speaker',
                      })
                    }
                  >
                    Open Conversation Intelligence
                  </Button>
                </div>
              ) : (
                <p className="text-[#64748B]">
                  {selectedCall.is_simulated
                    ? 'Simulated calls are not automatically analyzed as employee conversations.'
                    : 'Conversation summary and risk review appear here automatically once the authorized recording finishes analysis.'}
                </p>
              )}
            </div>

            <div>
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                Lifecycle &amp; Webhook Events ({selectedCall.events.length})
              </h4>
              {selectedCall.events.length === 0 ? (
                <p className="text-xs text-[#64748B]">No events recorded.</p>
              ) : (
                <ul className="space-y-2">
                  {selectedCall.events.map((ev) => (
                    <li
                      key={ev.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] px-3 py-2 text-xs"
                    >
                      <div className="flex items-center gap-2">
                        <Badge tone={CALL_STATUS_META[ev.normalized_status].tone}>
                          {ev.normalized_status}
                        </Badge>
                        <span className="font-medium text-[#0F172A]">
                          {ev.event_source}
                        </span>
                        {!ev.sequence_applied && (
                          <span className="inline-flex items-center gap-1 text-amber-700">
                            <AlertTriangle className="h-3 w-3" /> Stale/Ignored
                          </span>
                        )}
                      </div>
                      <span className="text-[#64748B]">
                        {formatDateTime(ev.event_timestamp || ev.created_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        ) : null}
      </Modal>

      <TranscriptionDetailModal
        recordingId={conversationModalState?.recordingId ?? null}
        initialTab={conversationModalState?.initialTab}
        initialSeekSeconds={conversationModalState?.initialSeekSeconds}
        onClose={() => {
          setConversationModalState(null)
          if (searchParams.has('recordingId') || searchParams.has('t') || searchParams.has('aiTab')) {
            const next = new URLSearchParams(searchParams)
            next.delete('recordingId')
            next.delete('t')
            next.delete('aiTab')
            setSearchParams(next, { replace: true })
          }
        }}
        onUpdated={() => {
          void loadDashboard()
          if (selectedCallId) void loadCallDetail(selectedCallId)
        }}
      />
    </div>
  )
}
