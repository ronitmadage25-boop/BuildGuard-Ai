import { useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  FileText,
  Play,
  RefreshCw,
  RotateCw,
  ShieldAlert,
  Sparkles,
  XCircle,
} from 'lucide-react'

import { Button } from './ui/Button'
import { AlertBanner } from './ui/Feedback'
import { Badge } from './ui/Primitives'
import { ApiError, transcriptionApi } from '../lib/api'
import {
  PIPELINE_STAGE_LABELS,
  PIPELINE_STATUS_META,
  formatDateTime,
} from '../lib/format'
import type {
  AiPipelineRunItem,
  AudioRecordingDetailItem,
  UnifiedAiReportItem,
  UnifiedReportExportFormat,
} from '../types/api'

export function PipelineReportPanel({
  detail,
  pipelineRun,
  report,
  onPipelineChanged,
}: {
  detail: AudioRecordingDetailItem
  pipelineRun: AiPipelineRunItem | null
  report: UnifiedAiReportItem | null
  onPipelineChanged: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [exportingFmt, setExportingFmt] =
    useState<UnifiedReportExportFormat | null>(null)
  const [localError, setLocalError] = useState<string | null>(null)

  const run = pipelineRun ?? detail.latest_pipeline_run ?? null
  const rep = report ?? detail.latest_report ?? null
  const statusMeta = run
    ? PIPELINE_STATUS_META[run.overall_status]
    : PIPELINE_STATUS_META.NOT_STARTED

  async function handleRunComplete(forceRecompute = false) {
    setBusy(true)
    setLocalError(null)
    try {
      await transcriptionApi.runCompletePipeline(detail.id, {
        requested_language: 'auto',
        force_recompute: forceRecompute,
      })
      onPipelineChanged()
    } catch (err) {
      setLocalError(
        err instanceof ApiError
          ? err.message
          : 'Could not start complete AI pipeline.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function handleRetryStage(stageName?: AiPipelineRunItem['stages'][number]['stage_name']) {
    if (!run) return
    setBusy(true)
    setLocalError(null)
    try {
      await transcriptionApi.retryPipelineStage(run.id, stageName)
      onPipelineChanged()
    } catch (err) {
      setLocalError(
        err instanceof ApiError ? err.message : 'Could not retry pipeline stage.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function handleCancel() {
    if (!run) return
    setBusy(true)
    setLocalError(null)
    try {
      await transcriptionApi.cancelPipelineRun(run.id)
      onPipelineChanged()
    } catch (err) {
      setLocalError(
        err instanceof ApiError ? err.message : 'Could not cancel pipeline run.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function handleGenerateReport() {
    setBusy(true)
    setLocalError(null)
    try {
      await transcriptionApi.regenerateUnifiedReport(detail.id)
      onPipelineChanged()
    } catch (err) {
      setLocalError(
        err instanceof ApiError ? err.message : 'Failed generating unified report.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function handleDownload(fmt: UnifiedReportExportFormat) {
    setExportingFmt(fmt)
    setLocalError(null)
    try {
      const slug = detail.title.replace(/[^a-zA-Z0-9_-]+/g, '_')
      await transcriptionApi.downloadUnifiedReport(
        detail.id,
        fmt,
        `${slug}_unified_report.${fmt}`,
      )
    } catch (err) {
      setLocalError(
        err instanceof ApiError ? err.message : `Export ${fmt.toUpperCase()} failed.`,
      )
    } finally {
      setExportingFmt(null)
    }
  }

  const decisions = Array.isArray(rep?.payload?.administrator_decisions)
    ? (rep?.payload?.administrator_decisions as Array<Record<string, unknown>>)
    : []

  return (
    <div className="space-y-5">
      {localError && <AlertBanner tone="error">{localError}</AlertBanner>}

      {/* Top Automation Control Card */}
      <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#2563EB]" />
              <h4 className="text-sm font-bold text-[#0F172A]">
                Automated End-to-End AI Pipeline
              </h4>
              <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
            </div>
            <p className="mt-0.5 text-xs text-[#64748B]">
              {run
                ? `Completed ${run.completed_stages_count} of ${run.total_stages_count} workflow stages (current: ${run.current_stage}). Cached valid stages are reused automatically.`
                : 'Runs audio validation, transcription, speaker separation, quality checks, conversation analysis, property matching, price verification, and report generation.'}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {detail.status === 'AVAILABLE' &&
              run?.overall_status !== 'QUEUED' &&
              run?.overall_status !== 'PROCESSING' && (
                <>
                  <Button
                    type="button"
                    size="sm"
                    variant="primary"
                    isLoading={busy}
                    leftIcon={<Play className="h-3.5 w-3.5" />}
                    onClick={() => void handleRunComplete(false)}
                  >
                    {run ? 'Run / Resume Complete AI' : 'Run Complete AI Analysis'}
                  </Button>
                  {run && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      isLoading={busy}
                      leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                      onClick={() => void handleRunComplete(true)}
                    >
                      Force Recompute All
                    </Button>
                  )}
                </>
              )}
            {run &&
              (run.overall_status === 'QUEUED' ||
                run.overall_status === 'PROCESSING') && (
                <Button
                  type="button"
                  size="sm"
                  variant="danger"
                  isLoading={busy}
                  leftIcon={<XCircle className="h-3.5 w-3.5" />}
                  onClick={() => void handleCancel()}
                >
                  Cancel Run
                </Button>
              )}
            {run?.overall_status === 'FAILED' && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                isLoading={busy}
                leftIcon={<RotateCw className="h-3.5 w-3.5" />}
                onClick={() => void handleRetryStage()}
              >
                Retry Failed Stage
              </Button>
            )}
          </div>
        </div>

        {run?.is_stale && (
          <AlertBanner tone="warning">
            {run.stale_reason ||
              'Transcript, property pricing, or speaker roles changed after this pipeline completed.'}
          </AlertBanner>
        )}
        {run?.overall_status === 'FAILED' && run.error_message && (
          <AlertBanner tone="error">
            Stage {run.error_stage}: {run.error_message}
          </AlertBanner>
        )}

        {/* 8-Stage Stepper */}
        {run && (
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {run.stages.map((st) => {
              const stTone =
                st.status === 'COMPLETED' || st.status === 'REUSED_CACHED'
                  ? 'success'
                  : st.status === 'FAILED'
                    ? 'error'
                    : st.status === 'PROCESSING' || st.status === 'QUEUED'
                      ? 'primary'
                      : st.status === 'COMPLETED_WITH_WARNINGS' ||
                          st.status === 'NEEDS_ADMIN_INPUT'
                        ? 'warning'
                        : 'neutral'
              return (
                <div
                  key={st.id}
                  className="flex flex-col justify-between rounded-lg border border-[#E2E8F0] bg-white p-2.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#0F172A]">
                      {PIPELINE_STAGE_LABELS[st.stage_name] || st.stage_name}
                    </span>
                    <Badge tone={stTone}>
                      {st.reused_from_cache ? 'Reused Cached' : st.status.replace(/_/g, ' ')}
                    </Badge>
                  </div>
                  <div className="mt-1 flex items-center justify-between text-[11px] text-[#64748B]">
                    <span>
                      {st.duration_seconds !== null ? `${st.duration_seconds}s` : '—'}
                      {st.retry_count > 0 ? ` · Retries: ${st.retry_count}` : ''}
                    </span>
                    {st.status === 'FAILED' && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleRetryStage(st.stage_name)}
                        className="font-semibold text-[#2563EB] hover:underline"
                      >
                        Retry Stage
                      </button>
                    )}
                  </div>
                  {(st.warning_message || st.error_message) && (
                    <p
                      className={`mt-1 text-[11px] ${
                        st.error_message ? 'text-rose-700' : 'text-amber-700'
                      }`}
                    >
                      {st.error_message || st.warning_message}
                    </p>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* Unified AI Report & Exports */}
      <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-[#0B1F3A]" />
            <h4 className="text-sm font-bold text-[#0F172A]">
              Unified Consolidated Intelligence Report
            </h4>
            {rep && (
              <Badge tone={rep.is_stale ? 'warning' : 'success'}>
                v{rep.report_version} {rep.is_stale ? '(Stale)' : ''}
              </Badge>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Button
              type="button"
              size="sm"
              variant="outline"
              isLoading={busy}
              onClick={() => void handleGenerateReport()}
            >
              {rep ? 'Regenerate Report' : 'Generate Report'}
            </Button>
            {(['txt', 'json', 'csv', 'html', 'pdf'] as UnifiedReportExportFormat[]).map(
              (fmt) => (
                <Button
                  key={fmt}
                  type="button"
                  size="sm"
                  variant="outline"
                  isLoading={exportingFmt === fmt}
                  leftIcon={<Download className="h-3 w-3" />}
                  onClick={() => void handleDownload(fmt)}
                >
                  {fmt.toUpperCase()}
                </Button>
              ),
            )}
          </div>
        </div>

        {rep ? (
          <div className="space-y-3 text-xs">
            <div className="rounded-lg bg-[#F8FAFC] p-3 text-[#334155]">
              <p className="font-semibold text-[#0F172A] mb-1">
                Executive Summary (Generated {formatDateTime(rep.generated_at)})
              </p>
              <p>
                {String(
                  rep.payload?.conversation_summary ||
                    'No automated conversation summary available yet.',
                )}
              </p>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <div className="rounded-lg border border-[#E2E8F0] p-2.5">
                <span className="text-[11px] text-[#64748B]">Policy Concerns</span>
                <p className="text-base font-bold text-[#0F172A]">
                  {Array.isArray(rep.payload?.potential_policy_concerns)
                    ? rep.payload.potential_policy_concerns.length
                    : 0}
                </p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] p-2.5">
                <span className="text-[11px] text-[#64748B]">Monetary Figures</span>
                <p className="text-base font-bold text-[#0F172A]">
                  {Array.isArray(rep.payload?.monetary_statements)
                    ? rep.payload.monetary_statements.length
                    : 0}
                </p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] p-2.5">
                <span className="text-[11px] text-[#64748B]">Price Checks</span>
                <p className="text-base font-bold text-[#0F172A]">
                  {Array.isArray(rep.payload?.price_comparisons)
                    ? rep.payload.price_comparisons.length
                    : 0}
                </p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] p-2.5">
                <span className="text-[11px] text-[#64748B]">Admin Reviews</span>
                <p className="text-base font-bold text-[#0F172A]">
                  {decisions.length}
                </p>
              </div>
            </div>
          </div>
        ) : (
          <p className="text-xs text-[#64748B]">
            Click &ldquo;Generate Report&rdquo; or run the complete pipeline to assemble an exportable 14-section report strictly grounded in stored records.
          </p>
        )}
      </div>

      {/* Administrator Decisions & Processing Job History */}
      <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
        <div className="flex items-center gap-2">
          <Clock className="h-4 w-4 text-[#64748B]" />
          <h4 className="text-sm font-bold text-[#0F172A]">
            Processing History &amp; Audited Decisions
          </h4>
        </div>
        {decisions.length > 0 && (
          <div className="space-y-1.5">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-[#475569]">
              Recorded Administrator Reviews
            </p>
            {decisions.map((d, idx) => (
              <div
                key={`${String(d.entity_id || idx)}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-xs"
              >
                <div>
                  <span className="font-semibold text-[#0F172A]">
                    {String(d.source_kind)} · {String(d.category_or_outcome)}
                  </span>
                  {Boolean(d.notes) && (
                    <p className="text-[11px] text-[#475569] mt-0.5">{String(d.notes)}</p>
                  )}
                </div>
                <div className="text-right">
                  <Badge tone="primary">{String(d.review_status)}</Badge>
                  {Boolean(d.reviewed_at) && (
                    <p className="text-[10px] text-[#64748B] mt-0.5">
                      {formatDateTime(String(d.reviewed_at))}
                    </p>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
        <div className="space-y-1.5 text-xs">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[#475569]">
            Individual Stage Job History
          </p>
          {[
            ...detail.jobs.map((j) => ({
              id: j.id,
              kind: 'Speech Transcription',
              status: j.status,
              dur: j.processing_duration_seconds,
              at: j.created_at,
              err: j.error_message,
            })),
            ...detail.diarization_jobs.map((j) => ({
              id: j.id,
              kind: 'Speaker Separation',
              status: j.status,
              dur: j.processing_duration_seconds,
              at: j.created_at,
              err: j.error_message,
            })),
            ...detail.analysis_jobs.map((j) => ({
              id: j.id,
              kind: 'Conversation Analysis',
              status: j.status,
              dur: j.processing_duration_seconds,
              at: j.created_at,
              err: j.error_message,
            })),
          ].map((row) => (
            <div
              key={row.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] px-3 py-1.5"
            >
              <div className="flex items-center gap-2">
                {row.status === 'COMPLETED' ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" />
                ) : row.status === 'FAILED' ? (
                  <AlertTriangle className="h-3.5 w-3.5 text-[#EF4444]" />
                ) : (
                  <ShieldAlert className="h-3.5 w-3.5 text-[#2563EB]" />
                )}
                <span className="font-medium text-[#0F172A]">{row.kind}</span>
              </div>
              <div className="flex items-center gap-3 text-[11px] text-[#64748B]">
                <span>{row.status}</span>
                {row.dur !== null && <span>{row.dur}s</span>}
                <span>{formatDateTime(row.at)}</span>
              </div>
              {row.err && (
                <p className="w-full text-[11px] text-rose-700 mt-0.5">{row.err}</p>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
