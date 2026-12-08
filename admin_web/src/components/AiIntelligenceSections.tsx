import { useState } from 'react'
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  ExternalLink,
  HardDrive,
  Play,
  RefreshCw,
  RotateCw,
  Scale,
  Server,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  XCircle,
} from 'lucide-react'

import { Button } from './ui/Button'
import { AlertBanner, EmptyState } from './ui/Feedback'
import { Badge, Card } from './ui/Primitives'
import { ApiError, transcriptionApi } from '../lib/api'
import {
  PIPELINE_STAGE_LABELS,
  PIPELINE_STATUS_META,
  formatDateTime,
  formatDuration,
  formatINR,
} from '../lib/format'
import type {
  AiPipelineRunItem,
  AiSystemStatusResponse,
  CompanyAiPreferencesItem,
  EmployeeItem,
  FindingReviewStatus,
  PriceFindingReviewStatus,
  ProcessingQueueResponse,
  UnifiedFindingItem,
} from '../types/api'

export function ProcessingQueueSection({
  queue,
  onOpenRecording,
  onReload,
}: {
  queue: ProcessingQueueResponse | null
  onOpenRecording: (recordingId: string, tab?: 'pipeline') => void
  onReload: () => void
}) {
  const [busyId, setBusyId] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  async function retryRun(run: AiPipelineRunItem) {
    setBusyId(run.id)
    setErr(null)
    try {
      await transcriptionApi.retryPipelineStage(run.id)
      onReload()
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Could not retry failed stage.')
    } finally {
      setBusyId(null)
    }
  }

  async function cancelRun(run: AiPipelineRunItem) {
    setBusyId(run.id)
    setErr(null)
    try {
      await transcriptionApi.cancelPipelineRun(run.id)
      onReload()
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Could not cancel pipeline run.')
    } finally {
      setBusyId(null)
    }
  }

  const allRuns = [...(queue?.active_runs ?? []), ...(queue?.recent_runs ?? [])]

  return (
    <div className="space-y-4">
      {err && <AlertBanner tone="error">{err}</AlertBanner>}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card className="p-4">
          <span className="text-xs font-semibold text-[#64748B]">Queued Stage Jobs</span>
          <p className="mt-1 text-2xl font-bold text-[#0F172A] tabular-nums">
            {queue?.queued_stage_jobs_count ?? 0}
          </p>
        </Card>
        <Card className="p-4">
          <span className="text-xs font-semibold text-[#64748B]">Active Processing Jobs</span>
          <p className="mt-1 text-2xl font-bold text-[#2563EB] tabular-nums">
            {queue?.processing_stage_jobs_count ?? 0}
          </p>
        </Card>
        <Card className="p-4">
          <span className="text-xs font-semibold text-[#64748B]">Failed Stage Jobs</span>
          <p className="mt-1 text-2xl font-bold text-[#EF4444] tabular-nums">
            {queue?.failed_stage_jobs_count ?? 0}
          </p>
        </Card>
      </div>

      {allRuns.length === 0 ? (
        <Card className="p-8">
          <EmptyState
            icon={<Activity className="h-6 w-6 text-[#64748B]" />}
            title="No AI Pipeline Runs Recorded Yet"
            description="Open a recording in the Recording Library or click Run Complete AI Analysis on any recording to start a tracked multi-stage pipeline."
          />
        </Card>
      ) : (
        <div className="space-y-3">
          {allRuns.map((run) => {
            const meta = PIPELINE_STATUS_META[run.overall_status]
            return (
              <Card key={run.id} className="p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-bold text-[#0F172A]">
                        {run.recording_title || `Recording ${run.audio_recording_id.slice(0, 8)}`}
                      </h3>
                      <Badge tone={meta.tone}>{meta.label}</Badge>
                      <Badge tone="neutral">
                        {run.completed_stages_count}/{run.total_stages_count} stages
                      </Badge>
                      {run.is_stale && <Badge tone="warning">Stale</Badge>}
                    </div>
                    <p className="mt-0.5 text-xs text-[#64748B]">
                      Current: {run.current_stage.replace(/_/g, ' ')} · Started {formatDateTime(run.started_at || run.created_at)}
                      {run.total_duration_seconds !== null ? ` · Total ${run.total_duration_seconds}s` : ''}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {run.overall_status === 'FAILED' && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        isLoading={busyId === run.id}
                        leftIcon={<RotateCw className="h-3.5 w-3.5" />}
                        onClick={() => void retryRun(run)}
                      >
                        Retry Failed Stage
                      </Button>
                    )}
                    {(run.overall_status === 'QUEUED' || run.overall_status === 'PROCESSING') && (
                      <Button
                        type="button"
                        size="sm"
                        variant="danger"
                        isLoading={busyId === run.id}
                        leftIcon={<XCircle className="h-3.5 w-3.5" />}
                        onClick={() => void cancelRun(run)}
                      >
                        Cancel
                      </Button>
                    )}
                    <Button
                      type="button"
                      size="sm"
                      variant="primary"
                      leftIcon={<ExternalLink className="h-3.5 w-3.5" />}
                      onClick={() => onOpenRecording(run.audio_recording_id, 'pipeline')}
                    >
                      Inspect Workspace
                    </Button>
                  </div>
                </div>

                {run.error_message && (
                  <AlertBanner tone="error">
                    Failed at {run.error_stage}: {run.error_message}
                  </AlertBanner>
                )}

                <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4 lg:grid-cols-8">
                  {run.stages.map((st) => {
                    const cls =
                      st.status === 'COMPLETED' || st.status === 'REUSED_CACHED'
                        ? 'border-emerald-200 bg-emerald-50/70 text-emerald-800'
                        : st.status === 'FAILED'
                          ? 'border-rose-200 bg-rose-50 text-rose-800'
                          : st.status === 'PROCESSING' || st.status === 'QUEUED'
                            ? 'border-blue-300 bg-blue-50 text-[#1D4ED8]'
                            : st.status === 'NEEDS_ADMIN_INPUT' || st.status === 'COMPLETED_WITH_WARNINGS'
                              ? 'border-amber-200 bg-amber-50 text-amber-800'
                              : 'border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]'
                    return (
                      <div key={st.id} className={`rounded-lg border px-2 py-1.5 text-[10px] ${cls}`}>
                        <p className="truncate font-bold">
                          {PIPELINE_STAGE_LABELS[st.stage_name]?.replace(/^\d+\.\s*/, '') || st.stage_name}
                        </p>
                        <p className="truncate mt-0.5 opacity-90">
                          {st.reused_from_cache ? 'Cached' : st.status.replace(/_/g, ' ')}
                        </p>
                      </div>
                    )
                  })}
                </div>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}

export function UnifiedReviewSection({
  mode,
  findings,
  total,
  page,
  employees,
  loading,
  filters,
  onFiltersChange,
  onPageChange,
  onOpenRecording,
  onReload,
}: {
  mode: 'risks' | 'pricing' | 'review'
  findings: UnifiedFindingItem[]
  total: number
  page: number
  employees: EmployeeItem[]
  loading: boolean
  filters: {
    source_kind: string
    priority: string
    review_status: string
    employee_id: string
    search: string
  }
  onFiltersChange: (next: typeof filters) => void
  onPageChange: (p: number) => void
  onOpenRecording: (
    recordingId: string,
    tab?: 'analysis' | 'price' | 'speaker' | 'pipeline',
    seekSec?: number | null,
  ) => void
  onReload: () => void
}) {
  const [reviewingItem, setReviewingItem] = useState<UnifiedFindingItem | null>(null)
  const [decisionStatus, setDecisionStatus] = useState('')
  const [decisionNotes, setDecisionNotes] = useState('')
  const [savingReview, setSavingReview] = useState(false)
  const [reviewErr, setReviewErr] = useState<string | null>(null)

  function startReview(item: UnifiedFindingItem) {
    setReviewingItem(item)
    setReviewErr(null)
    setDecisionNotes(item.admin_review_notes || '')
    setDecisionStatus(
      item.source_kind === 'PRICE_DISCREPANCY'
        ? item.review_status === 'PENDING_REVIEW'
          ? 'CONFIRMED_PRICE_DISCREPANCY'
          : item.review_status
        : item.review_status === 'PENDING_REVIEW'
          ? 'CONFIRMED_POLICY_CONCERN'
          : item.review_status,
    )
  }

  async function saveDecision(e: React.FormEvent) {
    e.preventDefault()
    if (!reviewingItem) return
    setSavingReview(true)
    setReviewErr(null)
    try {
      if (reviewingItem.source_kind === 'PRICE_DISCREPANCY') {
        await transcriptionApi.reviewPriceFinding(
          reviewingItem.recording_id,
          reviewingItem.entity_id,
          {
            review_status: decisionStatus as PriceFindingReviewStatus,
            admin_review_notes: decisionNotes.trim() || undefined,
          },
        )
      } else {
        await transcriptionApi.reviewAnalysisFinding(
          reviewingItem.recording_id,
          reviewingItem.entity_id,
          {
            review_status: decisionStatus as FindingReviewStatus,
            admin_review_notes: decisionNotes.trim() || undefined,
          },
        )
      }
      setReviewingItem(null)
      onReload()
    } catch (err) {
      setReviewErr(
        err instanceof ApiError ? err.message : 'Unable to save review decision.',
      )
    } finally {
      setSavingReview(false)
    }
  }

  const pageSize = 25
  const totalPages = Math.max(1, Math.ceil(total / pageSize))

  return (
    <div className="space-y-4">
      <Card className="p-4 space-y-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <input
            type="search"
            value={filters.search}
            onChange={(e) => onFiltersChange({ ...filters, search: e.target.value })}
            placeholder="Search quote, customer, recording..."
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#0F172A]"
          />
          {mode === 'review' && (
            <select
              value={filters.source_kind}
              onChange={(e) => onFiltersChange({ ...filters, source_kind: e.target.value })}
              className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#0F172A]"
            >
              <option value="">All Intelligence Sources</option>
              <option value="ANALYSIS_CONCERN">Contextual Policy Concerns</option>
              <option value="PRICE_DISCREPANCY">Price Verification Findings</option>
              <option value="TRANSCRIPT_QUALITY">Quality Warnings (Informational)</option>
              <option value="ADDITIONAL_PARTICIPANT">Additional Participants (Informational)</option>
            </select>
          )}
          <select
            value={filters.priority}
            onChange={(e) => onFiltersChange({ ...filters, priority: e.target.value })}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#0F172A]"
          >
            <option value="">All Priorities</option>
            <option value="HIGH">High Priority</option>
            <option value="MEDIUM">Medium Priority</option>
            <option value="LOW">Low Priority</option>
          </select>
          <select
            value={filters.review_status}
            onChange={(e) => onFiltersChange({ ...filters, review_status: e.target.value })}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#0F172A]"
          >
            <option value="">All Review States</option>
            <option value="PENDING_REVIEW">Pending Review</option>
            <option value="CONFIRMED_POLICY_CONCERN">Confirmed Policy Concern</option>
            <option value="CONFIRMED_PRICE_DISCREPANCY">Confirmed Price Discrepancy</option>
            <option value="AUTHORIZED_DIFFERENCE">Authorized Price Difference</option>
            <option value="FALSE_POSITIVE">False Positive</option>
            <option value="RESOLVED">Resolved</option>
            <option value="INFORMATIONAL">Informational Only</option>
          </select>
          <select
            value={filters.employee_id}
            onChange={(e) => onFiltersChange({ ...filters, employee_id: e.target.value })}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs text-[#0F172A]"
          >
            <option value="">All Employees</option>
            {employees.map((emp) => (
              <option key={emp.id} value={emp.id}>
                {emp.full_name}
              </option>
            ))}
          </select>
        </div>
      </Card>

      {reviewingItem && (
        <Card className="border-blue-300 bg-blue-50/40 p-4">
          <form onSubmit={(e) => void saveDecision(e)} className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-sm font-bold text-[#0F172A]">
                Audited Administrator Decision · {reviewingItem.recording_title}
              </h4>
              <button
                type="button"
                onClick={() => setReviewingItem(null)}
                className="text-xs font-semibold text-[#64748B] hover:text-[#0F172A]"
              >
                Close
              </button>
            </div>
            {reviewErr && <AlertBanner tone="error">{reviewErr}</AlertBanner>}
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-[#334155] mb-1">
                  Review Status
                </label>
                <select
                  value={decisionStatus}
                  onChange={(e) => setDecisionStatus(e.target.value)}
                  className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#0F172A]"
                >
                  {reviewingItem.source_kind === 'PRICE_DISCREPANCY' ? (
                    <>
                      <option value="CONFIRMED_PRICE_DISCREPANCY">Confirmed Price Discrepancy (Notes Required)</option>
                      <option value="AUTHORIZED_DIFFERENCE">Authorized Difference (Notes Required)</option>
                      <option value="FALSE_POSITIVE">False Positive</option>
                      <option value="INSUFFICIENT_EVIDENCE">Insufficient Evidence</option>
                      <option value="RESOLVED">Resolved</option>
                      <option value="PENDING_REVIEW">Pending Review</option>
                    </>
                  ) : (
                    <>
                      <option value="CONFIRMED_POLICY_CONCERN">Confirmed Policy Concern (Notes Required)</option>
                      <option value="FALSE_POSITIVE">False Positive</option>
                      <option value="INSUFFICIENT_EVIDENCE">Insufficient Evidence</option>
                      <option value="RESOLVED">Resolved</option>
                      <option value="PENDING_REVIEW">Pending Review</option>
                    </>
                  )}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#334155] mb-1">
                  Administrator Audit Notes
                </label>
                <input
                  type="text"
                  value={decisionNotes}
                  onChange={(e) => setDecisionNotes(e.target.value)}
                  placeholder="Document verified audio context and action..."
                  className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#0F172A]"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" size="sm" variant="ghost" onClick={() => setReviewingItem(null)}>
                Cancel
              </Button>
              <Button type="submit" size="sm" variant="primary" isLoading={savingReview}>
                Save Audited Review
              </Button>
            </div>
          </form>
        </Card>
      )}

      {loading ? (
        <Card className="p-6 text-center text-xs text-[#64748B]">
          Loading findings from PostgreSQL...
        </Card>
      ) : findings.length === 0 ? (
        <Card className="p-8">
          <EmptyState
            icon={<Scale className="h-6 w-6 text-[#64748B]" />}
            title="No Matching Items Found"
            description="No policy concerns, price discrepancies, or quality indicators match your active filters."
          />
        </Card>
      ) : (
        <div className="space-y-3">
          {findings.map((f) => {
            const isInfo = f.is_informational_indicator
            const targetTab =
              f.source_kind === 'PRICE_DISCREPANCY'
                ? 'price'
                : f.source_kind === 'ANALYSIS_CONCERN'
                  ? 'analysis'
                  : 'speaker'
            return (
              <Card key={f.finding_uid} className="p-4 space-y-2.5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={isInfo ? 'neutral' : f.review_priority === 'HIGH' ? 'error' : 'warning'}>
                      {isInfo ? 'Informational Indicator' : `${f.review_priority} Concern`}
                    </Badge>
                    <span className="text-sm font-bold text-[#0F172A]">
                      {f.category.replace(/_/g, ' ')}
                    </span>
                    <Badge tone={f.review_status === 'PENDING_REVIEW' ? 'warning' : 'primary'}>
                      {f.review_status.replace(/_/g, ' ')}
                    </Badge>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {f.start_seconds !== null && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        leftIcon={<Play className="h-3 w-3" />}
                        onClick={() => onOpenRecording(f.recording_id, targetTab, f.start_seconds)}
                      >
                        Play {formatDuration(f.start_seconds)}
                      </Button>
                    )}
                    {!isInfo && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => startReview(f)}
                      >
                        Review Decision
                      </Button>
                    )}
                    <Button
                      type="button"
                      size="sm"
                      variant="primary"
                      onClick={() => onOpenRecording(f.recording_id, targetTab)}
                    >
                      Open Recording
                    </Button>
                  </div>
                </div>

                {f.exact_quote && (
                  <blockquote className="rounded-lg border-l-4 border-[#2563EB] bg-[#F8FAFC] px-3 py-2 text-xs italic text-[#0F172A]">
                    &ldquo;{f.exact_quote}&rdquo;
                  </blockquote>
                )}

                <p className="text-xs text-[#334155]">{f.explanation}</p>

                {f.source_kind === 'PRICE_DISCREPANCY' && (f.quoted_amount_inr || f.expected_amount_inr) && (
                  <div className="flex flex-wrap gap-4 rounded-lg bg-slate-50 px-3 py-2 text-xs">
                    <span>
                      <strong>Quoted:</strong> {f.quoted_amount_inr ? formatINR(f.quoted_amount_inr) : '—'}
                    </span>
                    <span>
                      <strong>Expected:</strong> {f.expected_amount_inr ? formatINR(f.expected_amount_inr) : '—'}
                    </span>
                    {f.unexplained_difference_inr && (
                      <span className="font-bold text-rose-700">
                        Diff: {formatINR(f.unexplained_difference_inr)}
                      </span>
                    )}
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-3 text-[11px] text-[#64748B]">
                  <span>
                    <strong>Recording:</strong> {f.recording_title}
                  </span>
                  {f.customer_name && (
                    <span>
                      <strong>Customer:</strong> {f.customer_name}
                    </span>
                  )}
                  {f.employee_name && (
                    <span>
                      <strong>Employee:</strong> {f.employee_name}
                    </span>
                  )}
                  {f.property_unit_label && (
                    <span>
                      <strong>Property:</strong> {f.property_unit_label}
                    </span>
                  )}
                  {f.speaker_label && (
                    <span>
                      <strong>Speaker:</strong> {f.verified_speaker_role || f.speaker_label} (
                      {f.speaker_attribution_status || 'UNASSIGNED'})
                    </span>
                  )}
                </div>

                {f.admin_review_notes && (
                  <p className="text-[11px] text-[#475569] bg-emerald-50/50 rounded px-2.5 py-1.5 border border-emerald-200/70">
                    <strong>Audit Notes:</strong> {f.admin_review_notes}
                  </p>
                )}
              </Card>
            )
          })}

          {totalPages > 1 && (
            <div className="flex items-center justify-between text-xs text-[#64748B] pt-2">
              <span>
                Page {page} of {totalPages} ({total} total items)
              </span>
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => onPageChange(page - 1)}
                >
                  Previous
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={page >= totalPages}
                  onClick={() => onPageChange(page + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export function AiSystemStatusSection({
  statusData,
  onReload,
}: {
  statusData: AiSystemStatusResponse | null
  onReload: () => void
}) {
  const [savingPrefs, setSavingPrefs] = useState(false)
  const [prefMsg, setPrefMsg] = useState<string | null>(null)
  const prefs = statusData?.preferences ?? null

  async function togglePref(
    key: keyof Pick<
      CompanyAiPreferencesItem,
      | 'auto_run_pipeline_on_manual_upload'
      | 'auto_run_pipeline_on_authorized_ingestion'
      | 'auto_generate_unified_report'
      | 'auto_notify_on_completion'
      | 'notify_only_high_priority_findings'
    >,
    value: boolean,
  ) {
    setSavingPrefs(true)
    setPrefMsg(null)
    try {
      await transcriptionApi.updatePreferences({ [key]: value })
      setPrefMsg('Automation preferences saved.')
      onReload()
    } catch {
      setPrefMsg('Failed updating automation preferences.')
    } finally {
      setSavingPrefs(false)
    }
  }

  return (
    <div className="space-y-5">
      {statusData && (
        <AlertBanner
          tone={statusData.overall_health === 'HEALTHY' ? 'success' : 'warning'}
          title={`Local AI Subsystem Status: ${statusData.overall_health}`}
          action={
            <Button size="sm" variant="outline" onClick={onReload} leftIcon={<RefreshCw className="h-3.5 w-3.5" />}>
              Re-check Services
            </Button>
          }
        >
          {statusData.security_posture_note} Total Queue: {statusData.total_queue_length} · Failed Jobs:{' '}
          {statusData.failed_jobs_total}
          {statusData.last_successful_processing_at
            ? ` · Last Success: ${formatDateTime(statusData.last_successful_processing_at)}`
            : ''}
        </AlertBanner>
      )}

      {/* Engines */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {(statusData?.engines ?? []).map((eng) => (
          <Card key={eng.name} className="p-4 flex items-start justify-between gap-3">
            <div className="flex items-start gap-3">
              <div
                className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${
                  eng.available ? 'bg-emerald-50 text-[#10B981]' : 'bg-rose-50 text-[#EF4444]'
                }`}
              >
                <Cpu className="h-5 w-5" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h4 className="text-sm font-bold text-[#0F172A]">{eng.name}</h4>
                  <Badge tone={eng.available ? 'success' : 'error'}>
                    {eng.available ? 'Ready' : 'Unavailable'}
                  </Badge>
                </div>
                <p className="mt-0.5 text-xs font-medium text-[#475569]">{eng.model_or_version}</p>
                <p className="mt-1 text-[11px] text-[#64748B]">{eng.detail}</p>
              </div>
            </div>
            {eng.available ? (
              <CheckCircle2 className="h-4 w-4 text-[#10B981] shrink-0" />
            ) : (
              <AlertTriangle className="h-4 w-4 text-[#EF4444] shrink-0" />
            )}
          </Card>
        ))}
      </div>

      {/* Workers & Queues */}
      <Card className="p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Server className="h-4 w-4 text-[#2563EB]" />
          <h3 className="text-sm font-bold text-[#0F172A]">Background AI Workers &amp; Heartbeats</h3>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {(statusData?.workers ?? []).map((w) => (
            <div key={w.worker_kind} className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-[#0F172A]">{w.worker_kind}</span>
                <Badge
                  tone={
                    w.status === 'ACTIVE'
                      ? 'primary'
                      : w.status === 'RECENT'
                        ? 'success'
                        : w.status === 'STALE_OR_OFFLINE'
                          ? 'error'
                          : 'neutral'
                  }
                >
                  {w.status.replace(/_/g, ' ')}
                </Badge>
              </div>
              <p className="text-[#475569]">
                Queued: <strong>{w.queued_count}</strong> · Active: <strong>{w.processing_count}</strong> · Failed:{' '}
                <strong className="text-rose-700">{w.failed_count}</strong>
              </p>
              <p className="text-[11px] text-[#64748B]">
                Heartbeat: {w.last_heartbeat_at ? formatDateTime(w.last_heartbeat_at) : 'No heartbeat recorded'}
              </p>
            </div>
          ))}
        </div>
      </Card>

      {/* Company Automation Preferences & Future Recording Ingestion Architecture */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2">
            <Sliders className="h-4 w-4 text-[#2563EB]" />
            <h3 className="text-sm font-bold text-[#0F172A]">Configurable AI Automation Preferences</h3>
          </div>
          {prefMsg && <p className="text-xs font-semibold text-[#10B981]">{prefMsg}</p>}
          {prefs && (
            <div className="space-y-2.5 text-xs">
              {(
                [
                  [
                    'auto_run_pipeline_on_manual_upload',
                    'Auto-start complete 8-stage pipeline on Admin Web manual uploads',
                  ],
                  [
                    'auto_run_pipeline_on_authorized_ingestion',
                    'Auto-start complete pipeline on authorized ingestion uploads',
                  ],
                  [
                    'auto_generate_unified_report',
                    'Automatically assemble Unified AI Report when pipeline finishes',
                  ],
                  [
                    'auto_notify_on_completion',
                    'Create administrator in-app notifications upon completion',
                  ],
                  [
                    'notify_only_high_priority_findings',
                    'Limit policy alert notifications strictly to HIGH-priority concerns',
                  ],
                ] as const
              ).map(([field, label]) => (
                <label key={field} className="flex items-center justify-between gap-3 rounded-lg border border-[#E2E8F0] px-3 py-2 cursor-pointer">
                  <span className="text-[#0F172A]">{label}</span>
                  <input
                    type="checkbox"
                    disabled={savingPrefs}
                    checked={Boolean(prefs[field])}
                    onChange={(e) => void togglePref(field, e.target.checked)}
                    className="h-4 w-4 rounded border-[#CBD5E1] text-[#2563EB]"
                  />
                </label>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2">
            <HardDrive className="h-4 w-4 text-[#0B1F3A]" />
            <h3 className="text-sm font-bold text-[#0F172A]">
              Provider-Independent Recording Ingestion Contract
            </h3>
            <Badge tone="neutral">Exotel / Device Recorder Ready</Badge>
          </div>
          <p className="text-xs leading-relaxed text-[#475569]">
            Future authorized recording providers (e.g., approved Android business dialer or Exotel live webhook) ingest recordings cleanly through <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[11px]">POST /api/v1/ai/transcription/ingest</code> with consent verification, SHA-256 integrity checks, and duplicate prevention. Synthetic MOCK calls are blocked strictly from real AI processing.
          </p>
          <div className="flex flex-wrap gap-2 text-[11px] text-[#64748B]">
            <span className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-1">
              <ShieldCheck className="h-3.5 w-3.5 text-[#10B981]" /> Consent Mandatory
            </span>
            <span className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-1">
              <ShieldAlert className="h-3.5 w-3.5 text-[#2563EB]" /> Telemetry MOCK Guarded
            </span>
          </div>
        </Card>
      </div>
    </div>
  )
}
