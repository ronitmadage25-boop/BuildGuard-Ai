import { useMemo, useState } from 'react'
import {
  AlertTriangle,
  Banknote,
  CheckCircle2,
  ClipboardList,
  Clock,
  FileWarning,
  Filter,
  History,
  MessageSquareQuote,
  Play,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'

import { Button } from './ui/Button'
import { AlertBanner } from './ui/Feedback'
import { Badge } from './ui/Primitives'
import { ApiError, transcriptionApi } from '../lib/api'
import {
  ANALYSIS_CATEGORY_META,
  ANALYSIS_PRIORITY_META,
  FINDING_REVIEW_STATUS_META,
  SPEAKER_ROLE_META,
  formatDateTime,
  formatDuration,
} from '../lib/format'
import type {
  AnalysisCategory,
  AnalysisFindingPriority,
  ConversationAnalysisFindingItem,
  DetectedSpeakerItem,
  FindingReviewStatus,
  RecordingAnalysisWorkspaceResponse,
} from '../types/api'

function renderHighlightedQuote(
  quote: string,
  highlightedPhrase: string | null | undefined,
  priority: AnalysisFindingPriority,
) {
  const cleanPhrase = highlightedPhrase?.trim()
  if (!cleanPhrase) return quote
  const lowerQuote = quote.toLowerCase()
  const lowerPhrase = cleanPhrase.toLowerCase()
  const idx = lowerQuote.indexOf(lowerPhrase)
  if (idx < 0) return quote
  const before = quote.slice(0, idx)
  const matched = quote.slice(idx, idx + cleanPhrase.length)
  const after = quote.slice(idx + cleanPhrase.length)
  const markClass =
    priority === 'HIGH'
      ? 'rounded bg-rose-200/80 px-1 py-0.5 font-semibold text-rose-950'
      : 'rounded bg-amber-200/80 px-1 py-0.5 font-semibold text-amber-950'
  return (
    <>
      {before}
      <mark className={markClass}>{matched}</mark>
      {after}
    </>
  )
}

export function ConversationAnalysisPanel({
  recordingId,
  workspace,
  speakers,
  onSeekAndPlay,
  onJumpToTranscriptSegment,
  onWorkspaceChanged,
}: {
  recordingId: string
  workspace: RecordingAnalysisWorkspaceResponse | null
  speakers: DetectedSpeakerItem[]
  onSeekAndPlay: (seconds: number) => void
  onJumpToTranscriptSegment: (segmentIndex: number, speakerLabel?: string) => void
  onWorkspaceChanged: () => void
}) {
  const [categoryFilter, setCategoryFilter] = useState<'ALL' | AnalysisCategory>('ALL')
  const [priorityFilter, setPriorityFilter] = useState<'ALL' | AnalysisFindingPriority>('ALL')
  const [speakerFilter, setSpeakerFilter] = useState<string>('ALL')
  const [reviewStatusFilter, setReviewStatusFilter] = useState<'ALL' | FindingReviewStatus>('ALL')

  const [reviewDrafts, setReviewDrafts] = useState<
    Record<string, { status: FindingReviewStatus; notes: string }>
  >({})
  const [savingFindingId, setSavingFindingId] = useState<string | null>(null)
  const [reviewError, setReviewError] = useState<string | null>(null)
  const [reviewSuccessId, setReviewSuccessId] = useState<string | null>(null)

  const result = workspace?.latest_result ?? null
  const job = workspace?.latest_job ?? null
  const corrections = workspace?.corrections ?? []

  const speakerDisplayMap = useMemo(() => {
    const map = new Map<string, string>()
    speakers.forEach((s, idx) => {
      const label = s.display_name || `Speaker ${idx + 1} (${s.speaker_label})`
      map.set(s.speaker_label, label)
    })
    return map
  }, [speakers])

  const findingSpeakerOptions = useMemo(() => {
    if (!result) return []
    return Array.from(new Set(result.findings.map((f) => f.speaker_label)))
  }, [result])

  const filteredFindings = useMemo(() => {
    if (!result) return []
    return result.findings.filter((f) => {
      if (categoryFilter !== 'ALL' && f.category !== categoryFilter) return false
      if (priorityFilter !== 'ALL' && f.review_priority !== priorityFilter) return false
      if (speakerFilter !== 'ALL' && f.speaker_label !== speakerFilter) return false
      if (reviewStatusFilter !== 'ALL' && f.review_status !== reviewStatusFilter) return false
      return true
    })
  }, [result, categoryFilter, priorityFilter, speakerFilter, reviewStatusFilter])

  function getDraftForFinding(f: ConversationAnalysisFindingItem) {
    return (
      reviewDrafts[f.id] ?? {
        status: f.review_status,
        notes: f.admin_review_notes ?? '',
      }
    )
  }

  async function handleSaveReview(f: ConversationAnalysisFindingItem) {
    const draft = getDraftForFinding(f)
    setSavingFindingId(f.id)
    setReviewError(null)
    setReviewSuccessId(null)
    try {
      await transcriptionApi.reviewAnalysisFinding(recordingId, f.id, {
        review_status: draft.status,
        admin_review_notes: draft.notes.trim() || null,
      })
      setReviewSuccessId(f.id)
      onWorkspaceChanged()
    } catch (err) {
      setReviewError(
        err instanceof ApiError ? err.message : 'Unable to update finding review decision.',
      )
    } finally {
      setSavingFindingId(null)
    }
  }

  const isRunning = workspace?.status === 'QUEUED' || workspace?.status === 'PROCESSING'

  if (!workspace) {
    return (
      <div className="py-12 text-center text-xs text-[#64748B]">
        Loading local conversation analysis workspace...
      </div>
    )
  }

  if (isRunning && !result) {
    return (
      <div className="flex flex-col items-center justify-center py-14 text-center">
        <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-[#2563EB]">
          <Clock className="h-5 w-5" />
        </div>
        <h4 className="mt-3 text-sm font-semibold text-[#0F172A]">
          {workspace.status === 'QUEUED'
            ? 'Queued for Local Qwen3 Analysis...'
            : `Analyzing Conversation with ${job?.model_name || 'Qwen3'}...`}
        </h4>
        <p className="mt-1 max-w-md text-xs text-[#64748B]">
          Evaluating Hindi, Marathi, Hinglish, and English context locally via Ollama (`127.0.0.1`). Ensure `python -m app.workers.analysis_worker` is running.
        </p>
      </div>
    )
  }

  if (!result) {
    return (
      <div className="space-y-4">
        <AlertBanner tone="info" title="Human Compliance Assistant — Phase 6.3">
          Contextual analysis scans completed transcripts with local `qwen3:4b` and multilingual rules to surface evidence-backed compliance questions. Verified DB price comparisons launch in Phase 6.4.
        </AlertBanner>
        {workspace.status === 'FAILED' && job?.error_message && (
          <AlertBanner tone="error" title="Previous Analysis Run Failed">
            {job.error_message}
          </AlertBanner>
        )}
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] px-6 py-12 text-center">
          <Sparkles className="h-7 w-7 text-[#2563EB]" />
          <h4 className="mt-3 text-sm font-bold text-[#0F172A]">
            No Contextual Analysis Run Yet
          </h4>
          <p className="mt-1 max-w-md text-xs text-[#64748B]">
            Complete local transcription (and optionally speaker diarization &amp; role verification) first, then click &quot;Analyze Conversation&quot; on the left control card.
          </p>
        </div>
      </div>
    )
  }

  const overallMeta = ANALYSIS_PRIORITY_META[result.overall_priority]

  return (
    <div className="space-y-5">
      {/* 1. Compliance & Stale Notices */}
      <AlertBanner tone="info" title="Administrator Verification Required">
        {result.human_verification_notice}
      </AlertBanner>

      {workspace.is_stale && (
        <AlertBanner tone="warning" title="Analysis May Be Outdated">
          {workspace.stale_reason ||
            'Transcript wording, speaker roles, or diarization changed after this analysis run. Re-analyze from the left panel to refresh evidence.'}
        </AlertBanner>
      )}

      {result.prompt_injection_detected && (
        <AlertBanner tone="warning" title="Untrusted Instruction-Like Dialogue Detected">
          Transcript text contained prompt-injection phrasing; it was isolated strictly as untrusted conversation dialogue during analysis.
        </AlertBanner>
      )}

      {/* 2. Conversation Summary & Limitations */}
      <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="text-xs font-bold uppercase tracking-wide text-[#0F172A]">
              Conversation Summary &amp; Coverage
            </h4>
            <Badge tone={overallMeta.tone}>{overallMeta.label}</Badge>
            <Badge
              tone={
                result.analysis_status === 'COMPLETED'
                  ? 'success'
                  : result.analysis_status === 'INSUFFICIENT_EVIDENCE'
                    ? 'error'
                    : 'warning'
              }
            >
              {result.analysis_status.replace(/_/g, ' ')}
            </Badge>
          </div>
          <span className="text-[11px] font-medium text-[#64748B] tabular-nums">
            {result.analyzed_segment_count}/{result.total_segment_count} segments (
            {Math.round(result.coverage_ratio * 100)}%) · {result.chunk_count} chunk
            {result.chunk_count === 1 ? '' : 's'} · {result.processing_duration_seconds.toFixed(1)}s
          </span>
        </div>

        <p dir="auto" className="text-sm leading-relaxed text-[#0F172A]">
          {result.conversation_overview}
        </p>

        {/* Requirements, Mentioned Monetary Amounts, Commitments */}
        <div className="grid gap-3 md:grid-cols-2">
          <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
            <p className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-[#475569]">
              <ClipboardList className="h-3.5 w-3.5 text-[#2563EB]" />
              Discussed Property Requirements
            </p>
            {result.discussed_requirements.length > 0 ? (
              <ul className="space-y-1 text-xs text-[#0F172A]">
                {result.discussed_requirements.map((item, idx) => (
                  <li key={idx} className="flex items-start gap-1.5">
                    <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[#2563EB]" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-[#94A3B8]">No specific unit requirements extracted.</p>
            )}
          </div>

          <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
            <p className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-[#475569]">
              <Banknote className="h-3.5 w-3.5 text-[#10B981]" />
              Mentioned Monetary Amounts (Verify via Audio)
            </p>
            {result.mentioned_amounts.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {result.mentioned_amounts.map((amt, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => onSeekAndPlay(amt.start_seconds)}
                    title={amt.context}
                    className="inline-flex items-center gap-1 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2 py-1 text-left text-[11px] hover:border-[#2563EB] hover:bg-blue-50"
                  >
                    <Play className="h-2.5 w-2.5 text-[#2563EB]" />
                    <span className="font-semibold text-[#0F172A]">{amt.raw_text}</span>
                    <span className="text-[#64748B] tabular-nums">
                      @ {formatDuration(amt.start_seconds)}
                    </span>
                  </button>
                ))}
              </div>
            ) : (
              <p className="text-xs text-[#94A3B8]">No specific monetary amounts cited.</p>
            )}
          </div>
        </div>

        {result.commitments.length > 0 && (
          <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
            <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-[#475569]">
              Important Statements &amp; Commitments
            </p>
            <ul className="space-y-1 text-xs text-[#0F172A]">
              {result.commitments.map((c, i) => (
                <li key={i} className="flex items-start gap-1.5">
                  <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-500" />
                  <span>{c}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Transcript Quality Warnings + Limitations */}
        {(result.quality_warnings.length > 0 || result.limitations.length > 0) && (
          <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-3 space-y-1.5 text-xs text-amber-950">
            <p className="flex items-center gap-1.5 font-semibold text-amber-900">
              <FileWarning className="h-3.5 w-3.5 text-amber-700" />
              Transcript Quality &amp; Scope Limitations
            </p>
            {result.quality_warnings.map((qw, idx) => (
              <p key={idx} className="text-[11px]">
                • <strong>[{qw.severity}]</strong>{' '}
                {qw.segment_index !== null ? `Seg #${qw.segment_index}: ` : ''}
                {qw.message}
              </p>
            ))}
            {result.limitations.map((lim, idx) => (
              <p key={`lim-${idx}`} className="text-[11px] text-amber-900/90">
                • {lim}
              </p>
            ))}
          </div>
        )}
      </div>

      {/* 3. Evidence Findings + Filters */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-[#0F172A]" />
            <h4 className="text-sm font-bold text-[#0F172A]">
              Evidence-Grounded Findings ({filteredFindings.length}
              {filteredFindings.length !== result.findings.length
                ? ` of ${result.findings.length}`
                : ''}
              )
            </h4>
          </div>
          <span className="text-[11px] text-[#64748B]">
            Model: {result.model_name}
            {result.model_version ? ` (${result.model_version})` : ''} · {result.rule_version} /{' '}
            {result.prompt_version}
          </span>
        </div>

        {/* Multi-dimensional Filters */}
        {result.findings.length > 0 && (
          <div className="grid gap-2 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 sm:grid-cols-4">
            <select
              aria-label="Filter findings by category"
              value={categoryFilter}
              onChange={(e) =>
                setCategoryFilter(e.target.value as 'ALL' | AnalysisCategory)
              }
              className="h-9 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs font-medium text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
            >
              <option value="ALL">All Categories</option>
              {(Object.keys(ANALYSIS_CATEGORY_META) as AnalysisCategory[]).map((cat) => (
                <option key={cat} value={cat}>
                  {ANALYSIS_CATEGORY_META[cat].shortLabel}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter findings by priority"
              value={priorityFilter}
              onChange={(e) =>
                setPriorityFilter(e.target.value as 'ALL' | AnalysisFindingPriority)
              }
              className="h-9 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs font-medium text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
            >
              <option value="ALL">All Priorities</option>
              <option value="HIGH">High Priority</option>
              <option value="MEDIUM">Medium Priority</option>
              <option value="LOW">Low Priority</option>
            </select>

            <select
              aria-label="Filter findings by speaker"
              value={speakerFilter}
              onChange={(e) => setSpeakerFilter(e.target.value)}
              className="h-9 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs font-medium text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
            >
              <option value="ALL">All Speakers</option>
              {findingSpeakerOptions.map((spk) => (
                <option key={spk} value={spk}>
                  {speakerDisplayMap.get(spk) || spk}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter findings by review status"
              value={reviewStatusFilter}
              onChange={(e) =>
                setReviewStatusFilter(e.target.value as 'ALL' | FindingReviewStatus)
              }
              className="h-9 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs font-medium text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
            >
              <option value="ALL">All Review States</option>
              {(Object.keys(FINDING_REVIEW_STATUS_META) as FindingReviewStatus[]).map(
                (st) => (
                  <option key={st} value={st}>
                    {FINDING_REVIEW_STATUS_META[st].label}
                  </option>
                ),
              )}
            </select>
          </div>
        )}

        {reviewError && <AlertBanner tone="error">{reviewError}</AlertBanner>}

        {result.findings.length === 0 ? (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-5 text-center">
            <ShieldCheck className="mx-auto h-6 w-6 text-[#10B981]" />
            <p className="mt-2 text-sm font-semibold text-[#0F172A]">
              No Policy-Violation Evidence Flagged
            </p>
            <p className="mt-1 text-xs text-[#475569]">
              Neither hybrid rules nor local Qwen3 detected evidence of unauthorized personal payments, concealment, off-book deals, or unapproved pricing in the intelligible transcript.
            </p>
          </div>
        ) : filteredFindings.length === 0 ? (
          <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-6 text-center text-xs text-[#64748B]">
            <Filter className="mx-auto mb-1.5 h-4 w-4 text-[#94A3B8]" />
            No findings match your active category, priority, speaker, or review filters.
          </div>
        ) : (
          <div className="space-y-4">
            {filteredFindings.map((f) => {
              const catMeta = ANALYSIS_CATEGORY_META[f.category]
              const prioMeta = ANALYSIS_PRIORITY_META[f.review_priority]
              const revMeta = FINDING_REVIEW_STATUS_META[f.review_status]
              const roleMeta =
                f.verified_speaker_role &&
                f.verified_speaker_role in SPEAKER_ROLE_META
                  ? SPEAKER_ROLE_META[
                      f.verified_speaker_role as keyof typeof SPEAKER_ROLE_META
                    ]
                  : null
              const draft = getDraftForFinding(f)
              const borderClass =
                f.review_status === 'FALSE_POSITIVE' ||
                f.review_status === 'RESOLVED'
                  ? 'border-[#E2E8F0] bg-slate-50/70'
                  : f.review_priority === 'HIGH'
                    ? 'border-rose-200 bg-rose-50/35'
                    : 'border-amber-200 bg-amber-50/35'

              return (
                <div
                  key={f.id}
                  className={`rounded-xl border p-4 space-y-3 ${borderClass}`}
                >
                  {/* Top Row: Category + Priority + Timestamp + Play Evidence */}
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge tone={prioMeta.tone}>{prioMeta.label}</Badge>
                      <Badge tone="navy">{catMeta.label}</Badge>
                      <Badge tone={revMeta.tone}>{revMeta.label}</Badge>
                      <Badge tone="neutral">
                        {f.detection_source === 'HYBRID'
                          ? 'Rule + Qwen3'
                          : f.detection_source === 'RULE_VERIFIED'
                            ? 'Rule Match'
                            : 'Qwen3 Context'}
                      </Badge>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="rounded-md bg-white px-2 py-1 text-[11px] font-semibold text-[#0F172A] border border-[#E2E8F0] tabular-nums">
                        {formatDuration(f.start_seconds)} –{' '}
                        {formatDuration(f.end_seconds)}
                      </span>
                      <Button
                        type="button"
                        size="sm"
                        variant="primary"
                        leftIcon={<Play className="h-3.5 w-3.5" />}
                        onClick={() => onSeekAndPlay(f.start_seconds)}
                      >
                        Play Evidence
                      </Button>
                      {f.evidence_segment_indices.length > 0 && (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            onJumpToTranscriptSegment(
                              f.evidence_segment_indices[0],
                              f.speaker_label,
                            )
                          }
                        >
                          Locate
                        </Button>
                      )}
                    </div>
                  </div>

                  {/* Speaker Attribution Line */}
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span className="font-semibold text-[#475569]">Speaker:</span>
                    <span className="font-bold text-[#0F172A]">
                      {speakerDisplayMap.get(f.speaker_label) || f.speaker_label}
                    </span>
                    {roleMeta ? (
                      <Badge tone={roleMeta.tone}>{roleMeta.label}</Badge>
                    ) : (
                      <Badge tone="neutral">Role Unconfirmed</Badge>
                    )}
                    {f.evidence_segment_indices.length > 0 && (
                      <span className="text-[11px] text-[#64748B]">
                        Segments:{' '}
                        {f.evidence_segment_indices.map((idx) => `#${idx}`).join(', ')}
                      </span>
                    )}
                  </div>

                  {/* Quoted Verbatim Evidence */}
                  <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
                    <p className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-[#64748B]">
                      <MessageSquareQuote className="h-3.5 w-3.5 text-[#2563EB]" />
                      Quoted Transcript Wording
                    </p>
                    <blockquote dir="auto" className="text-sm leading-relaxed text-[#0F172A]">
                      &ldquo;
                      {renderHighlightedQuote(
                        f.exact_quote,
                        f.highlighted_phrase,
                        f.review_priority,
                      )}
                      &rdquo;
                    </blockquote>
                  </div>

                  {/* Reasoning, Context & Alternative Interpretation */}
                  <div className="grid gap-2.5 sm:grid-cols-2 text-xs">
                    <div className="rounded-lg bg-white/80 p-2.5 border border-[#E2E8F0]">
                      <p className="font-semibold text-[#0F172A]">Why Flagged</p>
                      <p className="mt-1 text-[#334155] leading-relaxed">{f.reason}</p>
                    </div>
                    <div className="rounded-lg bg-white/80 p-2.5 border border-[#E2E8F0]">
                      <p className="font-semibold text-[#0F172A]">
                        Possible Legitimate Explanation
                      </p>
                      <p className="mt-1 text-[#334155] leading-relaxed">
                        {f.alternative_interpretation}
                      </p>
                    </div>
                    <div className="rounded-lg bg-white/80 p-2.5 border border-[#E2E8F0]">
                      <p className="font-semibold text-[#0F172A]">Surrounding Context</p>
                      <p dir="auto" className="mt-1 text-[#334155] leading-relaxed">
                        {f.surrounding_context}
                      </p>
                    </div>
                    <div className="rounded-lg bg-white/80 p-2.5 border border-[#E2E8F0]">
                      <p className="font-semibold text-[#0F172A]">
                        Recommended Admin Action
                      </p>
                      <p className="mt-1 text-[#334155] leading-relaxed">
                        {f.recommended_action}
                      </p>
                    </div>
                  </div>

                  {/* Administrator Review Action Workflow */}
                  <div className="rounded-lg border border-[#E2E8F0] bg-white p-3 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-[#0F172A]">
                        Administrator Review Decision
                      </span>
                      {f.reviewed_at && (
                        <span className="inline-flex items-center gap-1 text-[11px] text-[#64748B]">
                          <CheckCircle2 className="h-3 w-3 text-[#10B981]" />
                          Updated {formatDateTime(f.reviewed_at)}
                        </span>
                      )}
                    </div>
                    <div className="grid gap-2 sm:grid-cols-12">
                      <div className="sm:col-span-4">
                        <select
                          aria-label="Review decision status"
                          value={draft.status}
                          onChange={(e) =>
                            setReviewDrafts((prev) => ({
                              ...prev,
                              [f.id]: {
                                status: e.target.value as FindingReviewStatus,
                                notes: draft.notes,
                              },
                            }))
                          }
                          className="h-9 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs font-medium text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
                        >
                          <option value="PENDING_REVIEW">Pending Review</option>
                          <option value="CONFIRMED_POLICY_CONCERN">
                            Confirm Policy Concern
                          </option>
                          <option value="FALSE_POSITIVE">Mark False Positive</option>
                          <option value="INSUFFICIENT_EVIDENCE">
                            Insufficient Evidence
                          </option>
                          <option value="RESOLVED">Mark Resolved</option>
                        </select>
                      </div>
                      <div className="sm:col-span-5">
                        <input
                          type="text"
                          value={draft.notes}
                          onChange={(e) =>
                            setReviewDrafts((prev) => ({
                              ...prev,
                              [f.id]: {
                                status: draft.status,
                                notes: e.target.value,
                              },
                            }))
                          }
                          placeholder="Audit review notes (e.g., confirmed customer quote on audio)..."
                          className="h-9 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs text-[#0F172A] placeholder:text-slate-400 focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
                        />
                      </div>
                      <div className="sm:col-span-3 flex items-center justify-end gap-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          isLoading={savingFindingId === f.id}
                          onClick={() => void handleSaveReview(f)}
                        >
                          {reviewSuccessId === f.id ? 'Saved' : 'Save Decision'}
                        </Button>
                      </div>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* 4. Transcript Correction History Audit Trail */}
      {corrections.length > 0 && (
        <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-[#0F172A]">
              <History className="h-3.5 w-3.5 text-[#2563EB]" />
              Verified Transcript Correction History ({corrections.length})
            </span>
            <span className="text-[11px] text-[#64748B]">
              Original AI transcript snapshots remain preserved
            </span>
          </div>
          <div className="space-y-2">
            {corrections.slice(0, 6).map((c) => (
              <div
                key={c.id}
                className="rounded-lg border border-[#E2E8F0] bg-white p-2.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <Badge tone={c.is_active ? 'primary' : 'neutral'}>
                      Seg #{c.segment_index} · {c.is_active ? 'Active Correction' : 'Superseded'}
                    </Badge>
                    {c.correction_reason && (
                      <span className="text-[11px] text-[#64748B]">
                        Reason: {c.correction_reason}
                      </span>
                    )}
                  </div>
                  <span className="text-[11px] text-[#64748B]">
                    {formatDateTime(c.created_at)}
                  </span>
                </div>
                <p dir="auto" className="mt-1.5 text-[#0F172A] font-medium">
                  Verified: &ldquo;{c.corrected_text}&rdquo;
                </p>
                <p dir="auto" className="mt-0.5 text-[11px] text-[#64748B] line-through">
                  Original ASR: &ldquo;{c.original_text_snapshot}&rdquo;
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {result.rejected_ungrounded_count > 0 && (
        <div className="flex items-center gap-1.5 text-[11px] text-[#64748B]">
          <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
          <span>
            Evidence validator automatically filtered {result.rejected_ungrounded_count} ungrounded AI candidate(s) that could not be verified verbatim against stored transcript segments.
          </span>
        </div>
      )}
    </div>
  )
}
