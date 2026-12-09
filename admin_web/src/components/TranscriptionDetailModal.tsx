import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertTriangle,
  Check,
  Clock,
  Copy,
  Download,
  Edit3,
  FileAudio,
  FileText,
  Languages,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  RotateCw,
  Scale,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Users,
  Volume2,
  X,
} from 'lucide-react'

import { ConversationAnalysisPanel } from './ConversationAnalysisPanel'
import { PipelineReportPanel } from './PipelineReportPanel'
import { PriceVerificationPanel } from './PriceVerificationPanel'
import { SpeakerTimelinePanel } from './SpeakerTimelinePanel'
import { Button } from './ui/Button'
import { AlertBanner } from './ui/Feedback'
import { Badge, Skeleton } from './ui/Primitives'
import { ApiError, transcriptionApi } from '../lib/api'
import {
  ANALYSIS_CATEGORY_META,
  ANALYSIS_PRIORITY_META,
  PRICE_OUTCOME_META,
  SPEAKER_ROLE_META,
  TRANSCRIPTION_JOB_STATUS_META,
  formatBytes,
  formatDateTime,
  formatDuration,
  formatLanguageLabel,
  getSpeakerColorStyle,
} from '../lib/format'
import type {
  AiPipelineRunItem,
  AnalysisQualityWarning,
  AudioRecordingDetailItem,
  ConversationAnalysisFindingItem,
  RecordingAnalysisWorkspaceResponse,
  RecordingPriceVerificationWorkspaceResponse,
  TranscriptCorrectionItem,
  TranscriptExportFormat,
  UnifiedAiReportItem,
} from '../types/api'

type WorkspaceViewMode =
  | 'speaker'
  | 'segments'
  | 'paragraph'
  | 'analysis'
  | 'price'
  | 'pipeline'

const PLAYBACK_RATES = [0.75, 1, 1.25, 1.5, 2]

export function TranscriptionDetailModal({
  recordingId,
  initialTab,
  initialSeekSeconds,
  onClose,
  onUpdated,
}: {
  recordingId: string | null
  initialTab?: WorkspaceViewMode
  initialSeekSeconds?: number | null
  onClose: () => void
  onUpdated?: () => void
}) {
  if (!recordingId) return null
  return (
    <TranscriptionDetailWorkspace
      key={recordingId}
      recordingId={recordingId}
      initialTab={initialTab}
      initialSeekSeconds={initialSeekSeconds}
      onClose={onClose}
      onUpdated={onUpdated}
    />
  )
}

function TranscriptionDetailWorkspace({
  recordingId,
  initialTab,
  initialSeekSeconds,
  onClose,
  onUpdated,
}: {
  recordingId: string
  initialTab?: WorkspaceViewMode
  initialSeekSeconds?: number | null
  onClose: () => void
  onUpdated?: () => void
}) {
  const [detail, setDetail] = useState<AudioRecordingDetailItem | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [normalizedStream, setNormalizedStream] = useState(false)
  const [audioUrl, setAudioUrl] = useState<string | null>(null)
  const [audioLoading, setAudioLoading] = useState(true)
  const [audioError, setAudioError] = useState<string | null>(null)

  const audioRef = useRef<HTMLAudioElement | null>(null)
  const [isPlaying, setIsPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [mediaDuration, setMediaDuration] = useState(0)
  const [playbackRate, setPlaybackRate] = useState(1)

  const navigate = useNavigate()
  const [viewMode, setViewMode] = useState<WorkspaceViewMode>(initialTab ?? 'speaker')
  const [pipelineRun, setPipelineRun] = useState<AiPipelineRunItem | null>(null)
  const [unifiedReport, setUnifiedReport] = useState<UnifiedAiReportItem | null>(null)
  const [pipelineRunningAction, setPipelineRunningAction] = useState(false)
  const [speakerFilter, setSpeakerFilter] = useState<string>('ALL')
  const [segmentQuery, setSegmentQuery] = useState('')
  const [copied, setCopied] = useState(false)

  // Phase 6.1, 6.2 & 6.3 actions
  const [actionLoading, setActionLoading] = useState(false)
  const [diarizationActionLoading, setDiarizationActionLoading] = useState(false)
  const [autoSpeakerCount, setAutoSpeakerCount] = useState(true)
  const [expectedSpeakersInput, setExpectedSpeakersInput] = useState('')
  const [exportingFormat, setExportingFormat] =
    useState<TranscriptExportFormat | null>(null)

  // Phase 6.3 contextual analysis & inline admin transcript corrections
  const [analysisWorkspace, setAnalysisWorkspace] =
    useState<RecordingAnalysisWorkspaceResponse | null>(null)
  const [priceWorkspace, setPriceWorkspace] =
    useState<RecordingPriceVerificationWorkspaceResponse | null>(null)
  const [analysisActionLoading, setAnalysisActionLoading] = useState(false)
  const [editingCorrectionIdx, setEditingCorrectionIdx] = useState<number | null>(
    null,
  )
  const [correctionSourceSegId, setCorrectionSourceSegId] = useState<
    string | null
  >(null)
  const [correctionDraftText, setCorrectionDraftText] = useState('')
  const [correctionDraftReason, setCorrectionDraftReason] = useState('')
  const [correctionSaving, setCorrectionSaving] = useState(false)

  const loadAnalysisWorkspace = useCallback(async (id: string) => {
    try {
      const ws = await transcriptionApi.getAnalysisWorkspace(id)
      setAnalysisWorkspace(ws)
    } catch {
      // Non-blocking background refresh
    }
  }, [])

  const loadPriceWorkspace = useCallback(async (id: string) => {
    try {
      const pw = await transcriptionApi.getPriceVerificationWorkspace(id)
      setPriceWorkspace(pw)
    } catch {
      // Non-blocking background refresh
    }
  }, [])

  const loadDetail = useCallback(async (id: string, silent = false) => {
    if (!silent) {
      setLoading(true)
    }
    try {
      const res = await transcriptionApi.getRecording(id)
      setDetail(res)
      setError(null)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to load recording workspace.',
      )
    } finally {
      if (!silent) {
        setLoading(false)
      }
    }
  }, [])

  // Bootstrap recording detail + authorized private Blob audio stream
  useEffect(() => {
    let cancelled = false
    let activeBlobUrl: string | null = null

    async function bootstrap() {
      try {
        const [rec, ws, pw] = await Promise.all([
          transcriptionApi.getRecording(recordingId),
          transcriptionApi.getAnalysisWorkspace(recordingId).catch(() => null),
          transcriptionApi
            .getPriceVerificationWorkspace(recordingId)
            .catch(() => null),
        ])
        if (cancelled) return
        setDetail(rec)
        setPipelineRun(rec.latest_pipeline_run ?? null)
        setUnifiedReport(rec.latest_report ?? null)
        if (ws) setAnalysisWorkspace(ws)
        if (pw) setPriceWorkspace(pw)
        setError(null)
        setLoading(false)
        if (initialTab) {
          setViewMode(initialTab)
        } else if (!rec.latest_diarization_result) {
          setViewMode('segments')
        } else {
          setViewMode('speaker')
        }

        if (rec.status === 'AVAILABLE') {
          try {
            const url = await transcriptionApi.fetchAudioStreamObjectUrl(
              recordingId,
              normalizedStream,
            )
            if (cancelled) {
              URL.revokeObjectURL(url)
              return
            }
            activeBlobUrl = url
            setAudioUrl(url)
          } catch (audioErr) {
            if (!cancelled) {
              setAudioError(
                audioErr instanceof ApiError
                  ? audioErr.message
                  : 'Unable to load secure audio stream.',
              )
            }
          }
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof ApiError
              ? err.message
              : 'Unable to load recording workspace.',
          )
          setLoading(false)
        }
      } finally {
        if (!cancelled) {
          setAudioLoading(false)
        }
      }
    }

    void bootstrap()

    return () => {
      cancelled = true
      if (activeBlobUrl) {
        URL.revokeObjectURL(activeBlobUrl)
      }
    }
  }, [recordingId, normalizedStream, initialTab])

  // Escape-to-close listener
  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [onClose])

  const activeTxStatus = detail?.latest_job?.status
  const activeDiarStatus = detail?.latest_diarization_job?.status
  const activeAnalysisStatus =
    analysisWorkspace?.status ?? detail?.latest_analysis_job?.status
  const activePriceStatus =
    priceWorkspace?.status ?? detail?.price_verification_status
  const activePipelineStatus =
    pipelineRun?.overall_status ?? detail?.latest_pipeline_run?.overall_status

  // Live poll active transcription, diarization, analysis, price verification, OR unified pipeline every 2.5 seconds
  useEffect(() => {
    const txActive =
      activeTxStatus === 'QUEUED' || activeTxStatus === 'PROCESSING'
    const diarActive =
      activeDiarStatus === 'QUEUED' || activeDiarStatus === 'PROCESSING'
    const analysisActive =
      activeAnalysisStatus === 'QUEUED' || activeAnalysisStatus === 'PROCESSING'
    const priceActive =
      activePriceStatus === 'QUEUED' || activePriceStatus === 'PROCESSING'
    const pipeActive =
      activePipelineStatus === 'QUEUED' || activePipelineStatus === 'PROCESSING'
    if (!txActive && !diarActive && !analysisActive && !priceActive && !pipeActive) return

    const timer = window.setInterval(async () => {
      try {
        const [refreshed, ws, pw, pRun] = await Promise.all([
          transcriptionApi.getRecording(recordingId),
          transcriptionApi.getAnalysisWorkspace(recordingId).catch(() => null),
          transcriptionApi
            .getPriceVerificationWorkspace(recordingId)
            .catch(() => null),
          transcriptionApi.getPipelineStatus(recordingId).catch(() => null),
        ])
        setDetail(refreshed)
        setPipelineRun(pRun ?? refreshed.latest_pipeline_run ?? null)
        if (refreshed.latest_report) setUnifiedReport(refreshed.latest_report)
        if (ws) setAnalysisWorkspace(ws)
        if (pw) setPriceWorkspace(pw)
        const nextTx = refreshed.latest_job?.status
        const nextDiar = refreshed.latest_diarization_job?.status
        const nextAnalysis = ws?.status ?? refreshed.latest_analysis_job?.status
        const nextPrice = pw?.status ?? refreshed.price_verification_status
        const nextPipe = pRun?.overall_status ?? refreshed.latest_pipeline_run?.overall_status
        if (
          (txActive && (nextTx === 'COMPLETED' || nextTx === 'FAILED')) ||
          (diarActive && (nextDiar === 'COMPLETED' || nextDiar === 'FAILED')) ||
          (analysisActive &&
            (nextAnalysis === 'COMPLETED' || nextAnalysis === 'FAILED')) ||
          (priceActive &&
            (nextPrice === 'COMPLETED' || nextPrice === 'FAILED')) ||
          (pipeActive &&
            nextPipe !== 'QUEUED' &&
            nextPipe !== 'PROCESSING')
        ) {
          if (refreshed.latest_diarization_result && diarActive && !pipeActive) {
            setViewMode('speaker')
          } else if (analysisActive && nextAnalysis === 'COMPLETED' && !pipeActive) {
            setViewMode('analysis')
          } else if (priceActive && nextPrice === 'COMPLETED' && !pipeActive) {
            setViewMode('price')
          }
          onUpdated?.()
        }
      } catch {
        // Keep silent during background polling
      }
    }, 2500)

    return () => window.clearInterval(timer)
  }, [
    recordingId,
    activeTxStatus,
    activeDiarStatus,
    activeAnalysisStatus,
    activePriceStatus,
    activePipelineStatus,
    onUpdated,
  ])

  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.playbackRate = playbackRate
    }
  }, [playbackRate, audioUrl])

  async function handleRunCompletePipelineHeader() {
    if (!detail) return
    setPipelineRunningAction(true)
    setError(null)
    try {
      const run = await transcriptionApi.runCompletePipeline(detail.id, {
        requested_language: 'auto',
        force_recompute: false,
      })
      setPipelineRun(run)
      await loadDetail(detail.id, true)
      await Promise.all([loadAnalysisWorkspace(detail.id), loadPriceWorkspace(detail.id)])
      onUpdated?.()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Could not run complete AI analysis.',
      )
    } finally {
      setPipelineRunningAction(false)
    }
  }

  function togglePlayPause() {
    const el = audioRef.current
    if (!el || !audioUrl) return
    if (el.paused) {
      void el.play().catch(() => setAudioError('Browser could not start playback.'))
    } else {
      el.pause()
    }
  }

  function seekToSeconds(seconds: number, autoPlay = false) {
    const el = audioRef.current
    if (!el || !audioUrl) return
    const maxDur = el.duration || detail?.duration_seconds || 0
    const bounded = Math.max(0, Math.min(seconds, maxDur || seconds))
    el.currentTime = bounded
    setCurrentTime(bounded)
    if (autoPlay && el.paused) {
      void el.play().catch(() => {
        // Browser autoplay policy fallback
      })
    }
  }

  function skipBySeconds(delta: number) {
    seekToSeconds(currentTime + delta, false)
  }

  async function handleStartOrRetranscribe() {
    if (!detail) return
    setActionLoading(true)
    setError(null)
    try {
      await transcriptionApi.startTranscriptionJob(detail.id, 'auto')
      await loadDetail(detail.id, true)
      onUpdated?.()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Could not queue transcription job.',
      )
    } finally {
      setActionLoading(false)
    }
  }

  async function handleRetryTxJob() {
    if (!detail?.latest_job) return
    setActionLoading(true)
    setError(null)
    try {
      await transcriptionApi.retryJob(detail.latest_job.id)
      await loadDetail(detail.id, true)
      onUpdated?.()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Could not retry transcription job.',
      )
    } finally {
      setActionLoading(false)
    }
  }

  async function handleAnalyzeSpeakers() {
    if (!detail) return
    setDiarizationActionLoading(true)
    setError(null)
    const parsedExpected = expectedSpeakersInput.trim()
      ? Number.parseInt(expectedSpeakersInput.trim(), 10)
      : null
    if (!autoSpeakerCount && (!parsedExpected || parsedExpected < 1)) {
      setError('Enter Expected Speakers (1–20) when Auto-Detect Speaker Count is unchecked.')
      setDiarizationActionLoading(false)
      return
    }
    try {
      await transcriptionApi.startDiarization(detail.id, {
        auto_speaker_count: autoSpeakerCount,
        expected_speakers:
          parsedExpected && Number.isFinite(parsedExpected) ? parsedExpected : null,
      })
      await loadDetail(detail.id, true)
      onUpdated?.()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Could not queue speaker diarization job.',
      )
    } finally {
      setDiarizationActionLoading(false)
    }
  }

  async function handleRetryDiarizationJob() {
    if (!detail?.latest_diarization_job) return
    setDiarizationActionLoading(true)
    setError(null)
    try {
      await transcriptionApi.retryDiarizationJob(detail.latest_diarization_job.id)
      await loadDetail(detail.id, true)
      onUpdated?.()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Could not retry speaker diarization.',
      )
    } finally {
      setDiarizationActionLoading(false)
    }
  }

  async function handleRealignSpeakers() {
    if (!detail) return
    setDiarizationActionLoading(true)
    setError(null)
    try {
      await transcriptionApi.realignSpeakers(detail.id)
      await loadDetail(detail.id, true)
      onUpdated?.()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Could not realign speakers against transcript.',
      )
    } finally {
      setDiarizationActionLoading(false)
    }
  }

  async function handleStartConversationAnalysis() {
    if (!detail) return
    setAnalysisActionLoading(true)
    setError(null)
    try {
      await transcriptionApi.startAnalysisJob(detail.id)
      await Promise.all([
        loadDetail(detail.id, true),
        loadAnalysisWorkspace(detail.id),
      ])
      onUpdated?.()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Could not queue conversation analysis.',
      )
    } finally {
      setAnalysisActionLoading(false)
    }
  }

  async function handleRetryAnalysisJob() {
    const jobId =
      analysisWorkspace?.latest_job?.id ?? detail?.latest_analysis_job?.id
    if (!detail || !jobId) return
    setAnalysisActionLoading(true)
    setError(null)
    try {
      await transcriptionApi.retryAnalysisJob(jobId)
      await Promise.all([
        loadDetail(detail.id, true),
        loadAnalysisWorkspace(detail.id),
      ])
      onUpdated?.()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Could not retry conversation analysis job.',
      )
    } finally {
      setAnalysisActionLoading(false)
    }
  }

  function openCorrectionEditor(
    segmentIndex: number,
    currentText: string,
    sourceSegmentId: string | null,
  ) {
    setEditingCorrectionIdx(segmentIndex)
    setCorrectionSourceSegId(sourceSegmentId)
    setCorrectionDraftText(currentText)
    setCorrectionDraftReason('')
  }

  async function handleSaveCorrection(e: React.FormEvent) {
    e.preventDefault()
    if (!detail || editingCorrectionIdx === null || !correctionDraftText.trim()) {
      return
    }
    setCorrectionSaving(true)
    setError(null)
    try {
      await transcriptionApi.createTranscriptCorrection(detail.id, {
        segment_index: editingCorrectionIdx,
        source_transcription_segment_id: correctionSourceSegId,
        corrected_text: correctionDraftText.trim(),
        correction_reason: correctionDraftReason.trim() || undefined,
      })
      setEditingCorrectionIdx(null)
      await Promise.all([
        loadDetail(detail.id, true),
        loadAnalysisWorkspace(detail.id),
      ])
      onUpdated?.()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Failed saving verified transcript correction.',
      )
    } finally {
      setCorrectionSaving(false)
    }
  }

  async function handleCopyTranscript() {
    const latestDiar = detail?.latest_diarization_result
    let textToCopy = detail?.latest_result?.full_text || ''
    if (viewMode === 'speaker' && latestDiar?.attributed_segments.length) {
      textToCopy = latestDiar.attributed_segments
        .map((s) => {
          const spkName =
            s.attribution_status === 'UNCERTAIN'
              ? 'Uncertain Speaker'
              : s.display_name || s.speaker_label
          return `[${formatDuration(s.start_seconds)} -> ${formatDuration(s.end_seconds)}] ${spkName}: ${s.text}`
        })
        .join('\n')
    }
    if (!textToCopy) return
    try {
      await navigator.clipboard.writeText(textToCopy)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 2000)
    } catch {
      setError('Clipboard copy failed in this browser session.')
    }
  }

  async function handleExport(format: TranscriptExportFormat) {
    if (!detail) return
    setExportingFormat(format)
    try {
      const slug = detail.title.replace(/[^a-zA-Z0-9_-]+/g, '_')
      if (viewMode === 'speaker' && detail.latest_diarization_result) {
        await transcriptionApi.downloadSpeakerExport(
          detail.id,
          format,
          `${slug}_speakers.${format}`,
        )
      } else {
        await transcriptionApi.downloadExport(
          detail.id,
          format,
          `${slug}.${format}`,
        )
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : `Failed exporting ${format.toUpperCase()}.`,
      )
    } finally {
      setExportingFormat(null)
    }
  }

  const latestResult = detail?.latest_result ?? null
  const latestDiarization = detail?.latest_diarization_result ?? null
  const latestAnalysis =
    analysisWorkspace?.latest_result ?? detail?.latest_analysis_result ?? null

  const rawSegments = useMemo(() => latestResult?.segments ?? [], [latestResult])
  const attributedSegments = useMemo(
    () => latestDiarization?.attributed_segments ?? [],
    [latestDiarization],
  )
  const orderedSpeakerLabels = useMemo(
    () => (latestDiarization?.speakers ?? []).map((s) => s.speaker_label),
    [latestDiarization],
  )

  const findingsBySegmentIndex = useMemo(() => {
    const map = new Map<number, ConversationAnalysisFindingItem[]>()
    if (!latestAnalysis) return map
    for (const f of latestAnalysis.findings) {
      for (const segIdx of f.evidence_segment_indices) {
        const list = map.get(segIdx) ?? []
        list.push(f)
        map.set(segIdx, list)
      }
    }
    return map
  }, [latestAnalysis])

  const qualityWarningsBySegmentIndex = useMemo(() => {
    const map = new Map<number, AnalysisQualityWarning[]>()
    if (!latestAnalysis) return map
    for (const w of latestAnalysis.quality_warnings) {
      if (w.segment_index !== null) {
        const list = map.get(w.segment_index) ?? []
        list.push(w)
        map.set(w.segment_index, list)
      }
    }
    return map
  }, [latestAnalysis])

  const activeCorrectionsBySegIndex = useMemo(() => {
    const map = new Map<number, TranscriptCorrectionItem>()
    for (const c of analysisWorkspace?.corrections ?? []) {
      if (c.is_active && !map.has(c.segment_index)) {
        map.set(c.segment_index, c)
      }
    }
    return map
  }, [analysisWorkspace])

  const filteredRawSegments = useMemo(() => {
    const q = segmentQuery.trim().toLowerCase()
    if (!q) return rawSegments
    return rawSegments.filter((s) => s.text.toLowerCase().includes(q))
  }, [rawSegments, segmentQuery])

  const filteredAttributedSegments = useMemo(() => {
    const q = segmentQuery.trim().toLowerCase()
    return attributedSegments.filter((s) => {
      if (speakerFilter !== 'ALL' && s.speaker_label !== speakerFilter) {
        return false
      }
      if (q && !s.text.toLowerCase().includes(q)) {
        return false
      }
      return true
    })
  }, [attributedSegments, speakerFilter, segmentQuery])

  const effectiveDuration =
    mediaDuration > 0 && Number.isFinite(mediaDuration)
      ? mediaDuration
      : detail?.duration_seconds ?? 0

  const txJobMeta =
    TRANSCRIPTION_JOB_STATUS_META[detail?.latest_job?.status ?? 'UNPROCESSED']
  const diarStatus = detail?.diarization_status ?? 'NOT_STARTED'
  const diarMeta =
    diarStatus === 'NOT_STARTED'
      ? { label: 'Speakers Not Analyzed', tone: 'neutral' as const }
      : TRANSCRIPTION_JOB_STATUS_META[diarStatus]

  const isTxRunning =
    activeTxStatus === 'QUEUED' || activeTxStatus === 'PROCESSING'
  const isDiarRunning =
    activeDiarStatus === 'QUEUED' || activeDiarStatus === 'PROCESSING'
  const isAnalysisRunning =
    activeAnalysisStatus === 'QUEUED' || activeAnalysisStatus === 'PROCESSING'

  const analysisPriorityMeta = latestAnalysis
    ? ANALYSIS_PRIORITY_META[latestAnalysis.overall_priority]
    : null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5"
      role="dialog"
      aria-modal="true"
      aria-labelledby="studio-modal-title"
    >
      <div
        className="fixed inset-0 bg-[#0F172A]/60 backdrop-blur-[2px]"
        onClick={onClose}
      />

      <div className="relative z-10 flex max-h-[94vh] w-full max-w-7xl flex-col overflow-hidden rounded-2xl border border-[#E2E8F0] bg-white shadow-2xl">
        {/* Top Modal Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] bg-[#F8FAFC] px-6 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 rounded-md bg-[#0F172A] px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-white">
                <Sparkles className="h-3 w-3 text-[#60A5FA]" />
                AI Transcription &amp; Speaker Studio
              </span>
              {detail && <Badge tone={txJobMeta.tone}>{txJobMeta.label}</Badge>}
              {detail && <Badge tone={diarMeta.tone}>{diarMeta.label}</Badge>}
              {analysisPriorityMeta && (
                <Badge tone={analysisPriorityMeta.tone}>
                  Risk: {analysisPriorityMeta.label}
                </Badge>
              )}
              {detail && (
                <Badge tone="neutral">
                  {detail.source_type === 'MANUAL_UPLOAD'
                    ? 'Historical Upload'
                    : 'Business Call Recording'}
                </Badge>
              )}
            </div>
            <h2
              id="studio-modal-title"
              className="mt-1.5 truncate text-lg font-bold text-[#0F172A]"
            >
              {detail?.title || 'Loading recording workspace...'}
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {detail && detail.status === 'AVAILABLE' && (
              <Button
                type="button"
                variant="primary"
                size="sm"
                isLoading={pipelineRunningAction}
                leftIcon={<Sparkles className="h-3.5 w-3.5" />}
                onClick={() => void handleRunCompletePipelineHeader()}
              >
                {activePipelineStatus === 'QUEUED' || activePipelineStatus === 'PROCESSING'
                  ? `Pipeline Running (${pipelineRun?.completed_stages_count ?? detail.pipeline_completed_stages ?? 0}/8)`
                  : 'Run Complete AI Analysis'}
              </Button>
            )}
            {detail && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                onClick={() => {
                  void loadDetail(detail.id)
                  void loadAnalysisWorkspace(detail.id)
                  void loadPriceWorkspace(detail.id)
                }}
                disabled={loading}
              >
                Refresh
              </Button>
            )}
            <button
              type="button"
              onClick={onClose}
              aria-label="Close transcription workspace"
              className="rounded-lg p-2 text-[#64748B] hover:bg-slate-200/70 hover:text-[#0F172A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB]"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {/* Body Content */}
        <div className="flex-1 overflow-y-auto p-6">
          {error && (
            <div className="mb-4">
              <AlertBanner tone="error">{error}</AlertBanner>
            </div>
          )}

          {loading && !detail ? (
            <div className="grid gap-6 lg:grid-cols-12">
              <div className="space-y-4 lg:col-span-5">
                <Skeleton className="h-44 w-full" />
                <Skeleton className="h-48 w-full" />
              </div>
              <div className="space-y-4 lg:col-span-7">
                <Skeleton className="h-96 w-full" />
              </div>
            </div>
          ) : detail ? (
            <div className="grid gap-6 lg:grid-cols-12">
              {/* LEFT PANEL: Audio Playback, Diarization Timeline, Job Controls & Metadata */}
              <div className="space-y-5 lg:col-span-5">
                {/* Secure Audio Player Card */}
                <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Volume2 className="h-4 w-4 text-[#2563EB]" />
                      <span className="text-xs font-semibold uppercase tracking-wide text-[#0F172A]">
                        Private Audio Playback
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setIsPlaying(false)
                          setAudioLoading(true)
                          setNormalizedStream((v) => !v)
                        }}
                        title="Toggle seek-normalized 16kHz PCM WAV stream for frame-exact timeline alignment"
                        className={`rounded-md border px-2 py-0.5 text-[10px] font-semibold transition-colors ${
                          normalizedStream
                            ? 'border-[#2563EB] bg-blue-50 text-[#2563EB]'
                            : 'border-[#E2E8F0] bg-white text-[#64748B] hover:text-[#0F172A]'
                        }`}
                      >
                        {normalizedStream ? 'Normalized 16kHz' : 'Original Audio'}
                      </button>
                      <span className="text-xs font-medium text-[#64748B] tabular-nums">
                        {formatDuration(currentTime)} / {formatDuration(effectiveDuration)}
                      </span>
                    </div>
                  </div>

                  {detail.status !== 'AVAILABLE' ? (
                    <AlertBanner tone="warning">
                      Original audio file has been deleted or purged (
                      {detail.deletion_reason || 'Retention policy'}).
                    </AlertBanner>
                  ) : audioLoading ? (
                    <Skeleton className="h-16 w-full" />
                  ) : audioError ? (
                    <AlertBanner tone="error">{audioError}</AlertBanner>
                  ) : (
                    <>
                      <audio
                        ref={audioRef}
                        src={audioUrl ?? undefined}
                        preload="metadata"
                        onPlay={() => setIsPlaying(true)}
                        onPause={() => setIsPlaying(false)}
                        onEnded={() => setIsPlaying(false)}
                        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
                        onLoadedMetadata={(e) => {
                          const d = e.currentTarget.duration
                          if (Number.isFinite(d) && d > 0) setMediaDuration(d)
                          if (initialSeekSeconds && initialSeekSeconds > 0) {
                            e.currentTarget.currentTime = initialSeekSeconds
                            setCurrentTime(initialSeekSeconds)
                          }
                        }}
                        className="hidden"
                      />

                      <input
                        type="range"
                        aria-label="Audio seek timeline"
                        min={0}
                        max={effectiveDuration > 0 ? effectiveDuration : 1}
                        step={0.1}
                        value={Math.min(currentTime, effectiveDuration || 1)}
                        onChange={(e) => seekToSeconds(Number(e.target.value), false)}
                        disabled={!audioUrl}
                        className="h-2 w-full cursor-pointer accent-[#2563EB]"
                      />

                      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                        <div className="flex items-center gap-1.5">
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => skipBySeconds(-10)}
                            disabled={!audioUrl}
                            aria-label="Skip back 10 seconds"
                          >
                            <RotateCcw className="h-3.5 w-3.5" />
                            <span>10s</span>
                          </Button>
                          <Button
                            type="button"
                            variant="primary"
                            size="sm"
                            onClick={togglePlayPause}
                            disabled={!audioUrl}
                            leftIcon={
                              isPlaying ? (
                                <Pause className="h-3.5 w-3.5" />
                              ) : (
                                <Play className="h-3.5 w-3.5" />
                              )
                            }
                          >
                            {isPlaying ? 'Pause' : 'Play'}
                          </Button>
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => skipBySeconds(10)}
                            disabled={!audioUrl}
                            aria-label="Skip forward 10 seconds"
                          >
                            <span>10s</span>
                            <RotateCw className="h-3.5 w-3.5" />
                          </Button>
                        </div>

                        <div className="flex items-center gap-1">
                          {PLAYBACK_RATES.map((rate) => (
                            <button
                              key={rate}
                              type="button"
                              onClick={() => setPlaybackRate(rate)}
                              className={`rounded-md px-2 py-1 text-[11px] font-semibold transition-colors ${
                                playbackRate === rate
                                  ? 'bg-[#0F172A] text-white'
                                  : 'bg-white text-[#64748B] border border-[#E2E8F0] hover:text-[#0F172A]'
                              }`}
                            >
                              {rate}x
                            </button>
                          ))}
                        </div>
                      </div>
                    </>
                  )}
                </div>

                {/* Phase 6.2 Speaker Analysis Controls */}
                <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <Users className="h-4 w-4 text-[#2563EB]" />
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-[#0F172A]">
                        Speaker Separation &amp; Roles
                      </h3>
                    </div>
                    <Badge tone={diarMeta.tone}>{diarMeta.label}</Badge>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2">
                    <label className="flex items-center gap-2 text-xs text-[#0F172A] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={autoSpeakerCount}
                        onChange={(e) => setAutoSpeakerCount(e.target.checked)}
                        className="h-4 w-4 rounded border-[#CBD5E1] text-[#2563EB] focus:ring-[#2563EB]"
                      />
                      <span>Auto-detect speaker count</span>
                    </label>

                    <div>
                      <label
                        htmlFor="expected-speakers-input"
                        className="block text-[11px] font-medium text-[#64748B]"
                      >
                        {autoSpeakerCount
                          ? 'Expected Speakers (Extra-Voice Alert)'
                          : 'Exact Speaker Count *'}
                      </label>
                      <input
                        id="expected-speakers-input"
                        type="number"
                        min={1}
                        max={20}
                        placeholder={autoSpeakerCount ? 'Optional (e.g. 2)' : 'Required (e.g. 2)'}
                        value={expectedSpeakersInput}
                        onChange={(e) => setExpectedSpeakersInput(e.target.value)}
                        className="mt-1 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="primary"
                      disabled={detail.status !== 'AVAILABLE' || isDiarRunning}
                      isLoading={diarizationActionLoading}
                      leftIcon={<Users className="h-3.5 w-3.5" />}
                      onClick={() => void handleAnalyzeSpeakers()}
                    >
                      {latestDiarization ? 'Re-run Speaker Analysis' : 'Analyze Speakers'}
                    </Button>

                    {latestDiarization?.is_stale_against_transcript && latestResult && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        isLoading={diarizationActionLoading}
                        onClick={() => void handleRealignSpeakers()}
                      >
                        Re-align to New Transcript
                      </Button>
                    )}

                    {diarStatus === 'FAILED' && detail.latest_diarization_job && (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        isLoading={diarizationActionLoading}
                        onClick={() => void handleRetryDiarizationJob()}
                      >
                        Retry Analysis
                      </Button>
                    )}
                  </div>

                  {isDiarRunning && (
                    <div className="flex items-center gap-2 rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
                      <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-[#2563EB] border-t-transparent" />
                      <span>
                        {activeDiarStatus === 'QUEUED'
                          ? 'Queued for speaker separation analysis. Checking automatically...'
                          : 'Detecting speaker turns...'}
                      </span>
                    </div>
                  )}

                  {diarStatus === 'FAILED' && detail.latest_diarization_job?.error_message && (
                    <AlertBanner tone="error" title="Speaker Diarization Failed">
                      {detail.latest_diarization_job.error_message}
                    </AlertBanner>
                  )}

                  <p className="text-[11px] text-[#64748B]">
                    Assign verified speaker roles (Salesperson vs Customer) cleanly for conversation attribution.
                  </p>
                </div>

                {/* Real Multi-Track Speaker Timeline + Roles + Statistics */}
                {latestDiarization && (
                  <SpeakerTimelinePanel
                    recordingId={detail.id}
                    result={latestDiarization}
                    audioDurationSeconds={effectiveDuration}
                    currentTime={currentTime}
                    onSeek={seekToSeconds}
                    onSpeakerUpdated={() => loadDetail(detail.id, true)}
                  />
                )}

                {/* Transcription Job & Engine Status */}
                <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-[#0F172A]">
                      Transcription Job &amp; Engine
                    </h3>
                    <Badge tone={txJobMeta.tone}>{txJobMeta.label}</Badge>
                  </div>

                  {detail.latest_job ? (
                    <div className="grid grid-cols-2 gap-3 text-xs">
                      <div>
                        <p className="text-[#64748B]">Model &amp; Runtime</p>
                        <p className="mt-0.5 font-semibold text-[#0F172A]">
                          {detail.latest_job.model_name} · {detail.latest_job.device} ·{' '}
                          {detail.latest_job.compute_type}
                        </p>
                      </div>
                      <div>
                        <p className="text-[#64748B]">Decoded Duration</p>
                        <p className="mt-0.5 font-semibold text-[#0F172A] tabular-nums">
                          {formatDuration(detail.duration_seconds)} ({detail.duration_seconds.toFixed(2)}s)
                        </p>
                      </div>
                      <div>
                        <p className="text-[#64748B]">Requested Language</p>
                        <p className="mt-0.5 font-semibold text-[#0F172A]">
                          {formatLanguageLabel(detail.latest_job.requested_language)}
                        </p>
                      </div>
                      <div>
                        <p className="text-[#64748B]">Inference Time</p>
                        <p className="mt-0.5 font-semibold text-[#0F172A] tabular-nums">
                          {detail.latest_job.processing_duration_seconds !== null
                            ? `${detail.latest_job.processing_duration_seconds.toFixed(2)}s`
                            : 'Waiting in queue'}
                        </p>
                      </div>
                    </div>
                  ) : (
                    <p className="text-xs text-[#64748B]">
                      Audio stored securely without a transcription job yet.
                    </p>
                  )}

                  {isTxRunning && (
                    <div className="flex items-center gap-2 rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
                      <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-[#2563EB] border-t-transparent" />
                      <span>
                        {activeTxStatus === 'QUEUED'
                          ? 'Queued for conversation transcription...'
                          : 'Transcribing spoken audio...'}
                      </span>
                    </div>
                  )}

                  {activeTxStatus === 'FAILED' && (
                    <AlertBanner
                      tone="error"
                      title="Transcription Failed"
                      action={
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => void handleRetryTxJob()}
                          isLoading={actionLoading}
                        >
                          Retry Job
                        </Button>
                      }
                    >
                      {detail.latest_job?.error_message || 'Unexpected worker failure.'}
                    </AlertBanner>
                  )}

                  {!isTxRunning && detail.status === 'AVAILABLE' && (
                    <Button
                      type="button"
                      variant={detail.latest_job ? 'outline' : 'primary'}
                      size="sm"
                      onClick={() => void handleStartOrRetranscribe()}
                      isLoading={actionLoading}
                      leftIcon={<Sparkles className="h-3.5 w-3.5" />}
                    >
                      {detail.latest_job
                        ? 'Re-transcribe (New Revision)'
                        : 'Start Local Transcription'}
                    </Button>
                  )}
                </div>

                {/* Recording Metadata */}
                <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[#0F172A]">
                    Recording Attribution &amp; Audit Metadata
                  </h3>
                  <dl className="grid grid-cols-2 gap-3 text-xs">
                    <div>
                      <dt className="text-[#64748B]">Original File</dt>
                      <dd
                        className="mt-0.5 truncate font-medium text-[#0F172A]"
                        title={detail.original_filename}
                      >
                        {detail.original_filename}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[#64748B]">Format &amp; Channels</dt>
                      <dd className="mt-0.5 font-medium text-[#0F172A]">
                        {detail.mime_type} · {formatBytes(detail.size_bytes)} ·{' '}
                        {detail.channels ? `${detail.channels}ch` : 'Mono'}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[#64748B]">Linked Customer</dt>
                      <dd className="mt-0.5 font-medium text-[#0F172A]">
                        {detail.customer_name || 'Unlinked'}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[#64748B]">Salesperson</dt>
                      <dd className="mt-0.5 font-medium text-[#0F172A]">
                        {detail.employee_name || 'Unassigned'}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[#64748B]">Uploaded By</dt>
                      <dd className="mt-0.5 font-medium text-[#0F172A]">
                        {detail.uploaded_by_name || 'Admin'}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-[#64748B]">Recorded / Uploaded</dt>
                      <dd className="mt-0.5 font-medium text-[#0F172A]">
                        {formatDateTime(detail.recorded_at || detail.created_at)}
                      </dd>
                    </div>
                  </dl>
                  {detail.notes && (
                    <div className="rounded-lg bg-[#F8FAFC] px-3 py-2 text-xs text-[#334155]">
                      <span className="font-semibold text-[#0F172A]">Notes: </span>
                      {detail.notes}
                    </div>
                  )}
                </div>

                {/* Human Verification Notice + Phase 6.3 Contextual Analysis Controls */}
                <AlertBanner tone="info" title="Human Verification Required">
                  Language certainty measures automatic language classification probability — not transcription word accuracy or voice identity. Always verify spoken figures and participant roles against audio playback.
                </AlertBanner>

                <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <ShieldAlert className="h-4 w-4 text-[#2563EB]" />
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-[#0F172A]">
                        Conversation Risk Analysis
                      </h3>
                    </div>
                    {analysisPriorityMeta ? (
                      <Badge tone={analysisPriorityMeta.tone}>
                        {analysisPriorityMeta.label}
                      </Badge>
                    ) : (
                      <Badge
                        tone={
                          activeAnalysisStatus === 'FAILED'
                            ? 'error'
                            : isAnalysisRunning
                              ? 'warning'
                              : 'neutral'
                        }
                      >
                        {activeAnalysisStatus || 'Not Run'}
                      </Badge>
                    )}
                  </div>

                  {/* Analysis Service Health Indicator */}
                  {analysisWorkspace && (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-2 text-[11px]">
                      <span className="font-medium text-[#475569]">
                        Conversation Analysis Service
                      </span>
                      {analysisWorkspace.ollama_status.reachable &&
                      analysisWorkspace.ollama_status.model_available ? (
                        <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                          <ShieldCheck className="h-3.5 w-3.5" />
                          Analysis Service Ready
                        </span>
                      ) : (
                        <span
                          className="font-semibold text-amber-700"
                          title={analysisWorkspace.ollama_status.error || 'Unavailable'}
                        >
                          Analysis temporarily unavailable
                        </span>
                      )}
                    </div>
                  )}

                  {analysisWorkspace?.is_stale && (
                    <AlertBanner tone="warning">
                      {analysisWorkspace.stale_reason ||
                        'Transcript or speaker updates occurred after last analysis.'}
                    </AlertBanner>
                  )}

                  {activeAnalysisStatus === 'FAILED' && (
                    <AlertBanner
                      tone="error"
                      action={
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          isLoading={analysisActionLoading}
                          onClick={() => void handleRetryAnalysisJob()}
                        >
                          Retry Analysis
                        </Button>
                      }
                    >
                      {analysisWorkspace?.latest_job?.error_message ||
                        'Analysis worker encountered an error.'}
                    </AlertBanner>
                  )}

                  <div className="flex flex-wrap items-center gap-2">
                    {!isAnalysisRunning &&
                      detail.status === 'AVAILABLE' &&
                      latestResult && (
                        <Button
                          type="button"
                          size="sm"
                          variant={latestAnalysis && !analysisWorkspace?.is_stale ? 'outline' : 'primary'}
                          isLoading={analysisActionLoading}
                          leftIcon={<Sparkles className="h-3.5 w-3.5" />}
                          onClick={() => void handleStartConversationAnalysis()}
                        >
                          {latestAnalysis
                            ? 'Re-analyze Conversation'
                            : 'Analyze Conversation'}
                        </Button>
                      )}

                    {latestAnalysis && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => setViewMode('analysis')}
                      >
                        View Risk Findings ({latestAnalysis.findings.length})
                      </Button>
                    )}
                  </div>

                  {!latestResult && detail.status === 'AVAILABLE' && (
                    <p className="text-[11px] text-[#64748B]">
                      Audio transcription completes automatically before conversation risk analysis runs.
                    </p>
                  )}
                </div>

                {/* Phase 6.4 Property Price Verification Shortcut Card */}
                <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <Scale className="h-4 w-4 text-[#2563EB]" />
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-[#0F172A]">
                        Approved Property Price Comparison
                      </h3>
                    </div>
                    {priceWorkspace?.latest_result ? (
                      <Badge
                        tone={
                          PRICE_OUTCOME_META[
                            priceWorkspace.latest_result.overall_outcome
                          ].tone
                        }
                      >
                        {
                          PRICE_OUTCOME_META[
                            priceWorkspace.latest_result.overall_outcome
                          ].label
                        }
                      </Badge>
                    ) : (
                      <Badge tone="neutral">
                        {priceWorkspace?.status === 'NOT_STARTED' || !priceWorkspace?.status
                          ? 'Awaiting Verification'
                          : priceWorkspace.status.replace(/_/g, ' ')}
                      </Badge>
                    )}
                  </div>
                  <p className="text-[11px] text-[#64748B]">
                    Compares discussed property figures against company-approved pricing ledger records ({priceWorkspace?.inventory_unit_count ?? 0} units).
                  </p>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    leftIcon={<Scale className="h-3.5 w-3.5" />}
                    onClick={() => setViewMode('price')}
                  >
                    Open Price Verification Studio
                  </Button>
                </div>
              </div>

              {/* RIGHT PANEL: Speaker-Attributed & Original Timestamped Transcript */}
              <div className="flex flex-col rounded-xl border border-[#E2E8F0] bg-white lg:col-span-7">
                {/* Transcript Header & Export Toolbar */}
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] p-4">
                  <div className="flex flex-wrap items-center gap-2">
                      <div className="flex items-center gap-1.5 text-sm font-bold text-[#0F172A]">
                      <FileText className="h-4 w-4 text-[#2563EB]" />
                      <span>
                        {viewMode === 'pipeline'
                          ? 'Automated Pipeline, Unified Report & Audit History'
                          : viewMode === 'price'
                            ? 'Database-Grounded Price Verification'
                            : viewMode === 'analysis'
                              ? 'Contextual Risk & Evidence Studio'
                              : viewMode === 'speaker' && latestDiarization
                                ? 'Speaker-Wise Transcript'
                                : 'Transcript'}
                      </span>
                    </div>
                    {latestResult?.detected_language && (
                      <Badge
                        tone="primary"
                        className="cursor-help"
                      >
                        <Languages className="h-3 w-3" />
                        <span title="Detected Language Probability — indicates automatic language identification certainty, not ASR word accuracy">
                          Lang ID: {formatLanguageLabel(latestResult.detected_language)}
                          {latestResult.language_probability !== null
                            ? ` · ${Math.round(latestResult.language_probability * 100)}% detection prob.`
                            : ''}
                        </span>
                      </Badge>
                    )}
                  </div>

                  {latestResult && (
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        leftIcon={
                          copied ? (
                            <Check className="h-3.5 w-3.5 text-[#10B981]" />
                          ) : (
                            <Copy className="h-3.5 w-3.5" />
                          )
                        }
                        onClick={() => void handleCopyTranscript()}
                      >
                        {copied ? 'Copied' : 'Copy'}
                      </Button>
                      {(['txt', 'srt', 'vtt'] as TranscriptExportFormat[]).map(
                        (fmt) => (
                          <Button
                            key={fmt}
                            type="button"
                            size="sm"
                            variant="outline"
                            isLoading={exportingFormat === fmt}
                            leftIcon={<Download className="h-3.5 w-3.5" />}
                            onClick={() => void handleExport(fmt)}
                          >
                            {viewMode === 'speaker' && latestDiarization
                              ? `Speaker ${fmt.toUpperCase()}`
                              : fmt.toUpperCase()}
                          </Button>
                        ),
                      )}
                    </div>
                  )}
                </div>

                {/* Filter, Speaker Chips & View Switcher */}
                {(latestResult || latestDiarization) && (
                  <div className="space-y-2.5 border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="relative flex-1 min-w-[200px]">
                        <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]" />
                        <input
                          type="search"
                          value={segmentQuery}
                          onChange={(e) => setSegmentQuery(e.target.value)}
                          placeholder="Search transcript sentences..."
                          className="w-full rounded-lg border border-[#E2E8F0] bg-white py-1.5 pl-8 pr-3 text-xs text-[#0F172A] placeholder:text-slate-400 focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
                        />
                      </div>

                      <div className="inline-flex rounded-lg border border-[#E2E8F0] bg-white p-0.5 text-xs">
                        <button
                          type="button"
                          onClick={() => setViewMode('speaker')}
                          className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                            viewMode === 'speaker'
                              ? 'bg-[#0F172A] text-white'
                              : 'text-[#64748B] hover:text-[#0F172A]'
                          }`}
                        >
                          Speaker-Wise ({attributedSegments.length})
                        </button>
                        <button
                          type="button"
                          onClick={() => setViewMode('segments')}
                          className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                            viewMode === 'segments'
                              ? 'bg-[#0F172A] text-white'
                              : 'text-[#64748B] hover:text-[#0F172A]'
                          }`}
                        >
                          Original ({rawSegments.length})
                        </button>
                        <button
                          type="button"
                          onClick={() => setViewMode('paragraph')}
                          className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                            viewMode === 'paragraph'
                              ? 'bg-[#0F172A] text-white'
                              : 'text-[#64748B] hover:text-[#0F172A]'
                          }`}
                        >
                          Full Text
                        </button>
                        <button
                          type="button"
                          onClick={() => setViewMode('analysis')}
                          className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                            viewMode === 'analysis'
                              ? 'bg-[#0F172A] text-white'
                              : latestAnalysis &&
                                  latestAnalysis.overall_priority === 'HIGH'
                                ? 'text-rose-700 hover:bg-rose-50'
                                : 'text-[#64748B] hover:text-[#0F172A]'
                          }`}
                        >
                          Risk Analysis ({latestAnalysis?.findings.length ?? 0})
                        </button>
                        <button
                          type="button"
                          onClick={() => setViewMode('price')}
                          className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                            viewMode === 'price'
                              ? 'bg-[#2563EB] text-white'
                              : 'text-[#64748B] hover:text-[#0F172A]'
                          }`}
                        >
                          Price Verification
                        </button>
                        <button
                          type="button"
                          onClick={() => setViewMode('pipeline')}
                          className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                            viewMode === 'pipeline'
                              ? 'bg-[#0B1F3A] text-white'
                              : 'text-[#64748B] hover:text-[#0F172A]'
                          }`}
                        >
                          Pipeline &amp; Report
                        </button>
                      </div>
                    </div>

                    {viewMode === 'speaker' && latestDiarization && (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => setSpeakerFilter('ALL')}
                          className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition-colors ${
                            speakerFilter === 'ALL'
                              ? 'bg-[#0F172A] text-white'
                              : 'border border-[#E2E8F0] bg-white text-[#64748B] hover:text-[#0F172A]'
                          }`}
                        >
                          All Speakers
                        </button>
                        {latestDiarization.speakers.map((spk, idx) => {
                          const style = getSpeakerColorStyle(
                            spk.speaker_label,
                            orderedSpeakerLabels,
                          )
                          const active = speakerFilter === spk.speaker_label
                          return (
                            <button
                              key={spk.id}
                              type="button"
                              onClick={() => setSpeakerFilter(spk.speaker_label)}
                              className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-colors ${
                                active
                                  ? `${style.bar} border-transparent text-white`
                                  : `${style.bg} ${style.text} ${style.border}`
                              }`}
                            >
                              {spk.display_name || `Speaker ${idx + 1}`}
                            </button>
                          )
                        })}
                        {attributedSegments.some(
                          (s) => s.attribution_status === 'UNCERTAIN',
                        ) && (
                          <button
                            type="button"
                            onClick={() => setSpeakerFilter('UNCERTAIN')}
                            className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-colors ${
                              speakerFilter === 'UNCERTAIN'
                                ? 'bg-slate-700 border-transparent text-white'
                                : 'bg-slate-100 text-[#475569] border-slate-300'
                            }`}
                          >
                            Uncertain
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                )}

                {/* Transcript, Analysis & Price Verification Content Container */}
                <div className="flex-1 overflow-y-auto p-4 max-h-[760px]">
                  {viewMode === 'pipeline' ? (
                    <PipelineReportPanel
                      detail={detail}
                      pipelineRun={pipelineRun}
                      report={unifiedReport}
                      onPipelineChanged={() => {
                        void loadDetail(detail.id, true)
                        void loadAnalysisWorkspace(detail.id)
                        void loadPriceWorkspace(detail.id)
                        void transcriptionApi
                          .getPipelineStatus(detail.id)
                          .then((r) => setPipelineRun(r))
                          .catch(() => null)
                        void transcriptionApi
                          .getUnifiedReport(detail.id)
                          .then((rp) => setUnifiedReport(rp))
                          .catch(() => null)
                        onUpdated?.()
                      }}
                    />
                  ) : viewMode === 'price' ? (
                    <PriceVerificationPanel
                      recordingId={detail.id}
                      workspace={priceWorkspace}
                      onSeekAndPlay={(sec) => seekToSeconds(sec, true)}
                      onOpenInventory={() => {
                        onClose()
                        navigate('/inventory')
                      }}
                      onWorkspaceChanged={() => {
                        void loadPriceWorkspace(detail.id)
                        void loadAnalysisWorkspace(detail.id)
                        void loadDetail(detail.id, true)
                        onUpdated?.()
                      }}
                    />
                  ) : viewMode === 'analysis' ? (
                    <ConversationAnalysisPanel
                      recordingId={detail.id}
                      workspace={analysisWorkspace}
                      speakers={latestDiarization?.speakers ?? []}
                      onSeekAndPlay={(sec) => seekToSeconds(sec, true)}
                      onJumpToTranscriptSegment={(segIdx, spkLabel) => {
                        if (latestDiarization) {
                          setViewMode('speaker')
                          if (spkLabel) setSpeakerFilter('ALL')
                        } else {
                          setViewMode('segments')
                        }
                        const matched =
                          attributedSegments.find((s) => s.sequence_index === segIdx) ??
                          rawSegments.find((s) => s.sequence_index === segIdx)
                        if (matched) {
                          seekToSeconds(matched.start_seconds, false)
                        }
                      }}
                      onWorkspaceChanged={() => {
                        void loadAnalysisWorkspace(detail.id)
                        void loadDetail(detail.id, true)
                        onUpdated?.()
                      }}
                    />
                  ) : viewMode === 'speaker' ? (
                    !latestDiarization ? (
                      <div className="flex flex-col items-center justify-center py-14 text-center">
                        <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] text-[#2563EB]">
                          <Users className="h-5 w-5" />
                        </div>
                        <h4 className="mt-3 text-sm font-semibold text-[#0F172A]">
                          {isDiarRunning
                            ? 'Analyzing Speakers Locally...'
                            : 'Speaker Diarization Not Run Yet'}
                        </h4>
                        <p className="mt-1 max-w-sm text-xs text-[#64748B]">
                          {isDiarRunning
                            ? 'Ensure `python -m app.workers.diarization_worker` is running on the server. Speaker-attributed sentences and interactive intervals will appear automatically.'
                            : 'Click "Analyze Speakers" on the left panel to detect distinct voices, overlaps, and align transcript blocks without modifying the original transcript.'}
                        </p>
                      </div>
                    ) : !latestResult ? (
                      <p className="py-10 text-center text-xs text-[#64748B]">
                        Speakers detected cleanly ({latestDiarization.detected_speaker_count}); run Local Transcription to populate speaker-attributed sentences.
                      </p>
                    ) : filteredAttributedSegments.length === 0 ? (
                      <p className="py-10 text-center text-xs text-[#64748B]">
                        No attributed speaker segments match your current filter.
                      </p>
                    ) : (
                      <div className="space-y-2.5">
                        {filteredAttributedSegments.map((seg) => {
                          const isActive =
                            currentTime >= seg.start_seconds &&
                            currentTime <=
                              Math.max(seg.end_seconds, seg.start_seconds + 0.1)
                          const spkColor = getSpeakerColorStyle(
                            seg.speaker_label,
                            orderedSpeakerLabels,
                          )
                          const spkIdx = orderedSpeakerLabels.indexOf(
                            seg.speaker_label,
                          )
                          const roleMeta = seg.assigned_role
                            ? SPEAKER_ROLE_META[seg.assigned_role]
                            : null
                          const headerLabel =
                            seg.attribution_status === 'UNCERTAIN'
                              ? 'Uncertain Speaker'
                              : seg.display_name ||
                                (spkIdx >= 0
                                  ? `Speaker ${spkIdx + 1} (${seg.speaker_label})`
                                  : seg.speaker_label)

                          const segFindings =
                            findingsBySegmentIndex.get(seg.sequence_index) ?? []
                          const segWarnings =
                            qualityWarningsBySegmentIndex.get(seg.sequence_index) ??
                            []
                          const activeCorrection =
                            activeCorrectionsBySegIndex.get(seg.sequence_index)
                          const hasHighFinding = segFindings.some(
                            (f) => f.review_priority === 'HIGH',
                          )
                          const hasAnyFinding = segFindings.length > 0
                          const isUncertainQuality =
                            seg.attribution_status === 'UNCERTAIN' ||
                            segWarnings.length > 0
                          const containerTone = isActive
                            ? 'border-[#2563EB] bg-blue-50/75 shadow-2xs'
                            : hasHighFinding
                              ? 'border-rose-300 bg-rose-50/70 hover:border-rose-400'
                              : hasAnyFinding
                                ? 'border-amber-300 bg-amber-50/70 hover:border-amber-400'
                                : isUncertainQuality
                                  ? 'border-slate-300 bg-slate-100/70 hover:border-slate-400'
                                  : 'border-[#E2E8F0] bg-white hover:border-slate-300 hover:bg-[#F8FAFC]'
                          const displayedText = activeCorrection
                            ? activeCorrection.corrected_text
                            : seg.text

                          return (
                            <div
                              key={seg.id}
                              role="button"
                              tabIndex={0}
                              onClick={() => seekToSeconds(seg.start_seconds, true)}
                              onKeyDown={(e) => {
                                if (e.key === 'Enter' || e.key === ' ') {
                                  e.preventDefault()
                                  seekToSeconds(seg.start_seconds, true)
                                }
                              }}
                              className={`w-full cursor-pointer rounded-xl border p-3.5 text-left transition-all ${containerTone}`}
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span
                                    className={`inline-flex h-5 w-5 items-center justify-center rounded-md border text-[10px] font-bold ${spkColor.bg} ${spkColor.text} ${spkColor.border}`}
                                  >
                                    {seg.attribution_status === 'UNCERTAIN'
                                      ? '?'
                                      : spkIdx >= 0
                                        ? `S${spkIdx + 1}`
                                        : 'S'}
                                  </span>
                                  <span className="text-xs font-bold text-[#0F172A]">
                                    {headerLabel}
                                  </span>
                                  {roleMeta &&
                                    seg.assigned_role !== 'UNKNOWN' && (
                                      <Badge tone={roleMeta.tone}>
                                        {roleMeta.label}
                                      </Badge>
                                    )}
                                  {seg.overlap_detected && (
                                    <Badge tone="warning">Overlap</Badge>
                                  )}
                                  {segFindings.map((f) => (
                                    <Badge
                                      key={f.id}
                                      tone={
                                        f.review_priority === 'HIGH'
                                          ? 'error'
                                          : 'warning'
                                      }
                                    >
                                      {ANALYSIS_CATEGORY_META[f.category].shortLabel}
                                    </Badge>
                                  ))}
                                  {segWarnings.length > 0 && (
                                    <Badge tone="neutral">Quality Check</Badge>
                                  )}
                                  {activeCorrection && (
                                    <Badge tone="primary">Admin Verified</Badge>
                                  )}
                                </div>

                                <div className="flex items-center gap-1.5">
                                  {latestResult && (
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation()
                                        openCorrectionEditor(
                                          seg.sequence_index,
                                          displayedText,
                                          seg.source_transcription_segment_id,
                                        )
                                      }}
                                      title="Add non-destructive admin transcript correction"
                                      className="inline-flex items-center gap-1 rounded-md border border-[#E2E8F0] bg-white px-1.5 py-0.5 text-[10px] font-medium text-[#475569] hover:border-[#2563EB] hover:text-[#2563EB]"
                                    >
                                      <Edit3 className="h-2.5 w-2.5" />
                                      Correct
                                    </button>
                                  )}
                                  <span
                                    className={`rounded-md px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
                                      isActive
                                        ? 'bg-[#2563EB] text-white'
                                        : 'bg-slate-100 text-[#475569]'
                                    }`}
                                  >
                                    {formatDuration(seg.start_seconds)} –{' '}
                                    {formatDuration(seg.end_seconds)}
                                  </span>
                                </div>
                              </div>

                              <p
                                dir="auto"
                                className="text-sm leading-relaxed text-[#0F172A]"
                              >
                                {displayedText}
                              </p>
                              {activeCorrection && (
                                <p
                                  dir="auto"
                                  className="mt-1 text-[11px] text-[#64748B]"
                                >
                                  Original ASR preserved: &ldquo;{seg.text}&rdquo;
                                </p>
                              )}

                              {editingCorrectionIdx === seg.sequence_index && (
                                <form
                                  onClick={(e) => e.stopPropagation()}
                                  onSubmit={(e) => void handleSaveCorrection(e)}
                                  className="mt-2.5 space-y-2 rounded-lg border border-blue-200 bg-white p-2.5"
                                >
                                  <textarea
                                    rows={2}
                                    value={correctionDraftText}
                                    onChange={(e) =>
                                      setCorrectionDraftText(e.target.value)
                                    }
                                    className="w-full rounded border border-[#CBD5E1] p-2 text-xs text-[#0F172A]"
                                    placeholder="Verified wording for future re-analysis..."
                                    required
                                  />
                                  <div className="flex flex-wrap items-center gap-2">
                                    <input
                                      type="text"
                                      value={correctionDraftReason}
                                      onChange={(e) =>
                                        setCorrectionDraftReason(e.target.value)
                                      }
                                      placeholder="Optional reason (e.g., ASR unit misheard)"
                                      className="flex-1 rounded border border-[#CBD5E1] px-2 py-1 text-xs"
                                    />
                                    <Button
                                      type="submit"
                                      size="sm"
                                      variant="primary"
                                      isLoading={correctionSaving}
                                    >
                                      Save Correction
                                    </Button>
                                    <Button
                                      type="button"
                                      size="sm"
                                      variant="ghost"
                                      onClick={() => setEditingCorrectionIdx(null)}
                                    >
                                      Cancel
                                    </Button>
                                  </div>
                                </form>
                              )}
                            </div>
                          )
                        })}
                      </div>
                    )
                  ) : !latestResult ? (
                    <div className="flex flex-col items-center justify-center py-14 text-center">
                      <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]">
                        {activeTxStatus === 'FAILED' ? (
                          <AlertTriangle className="h-5 w-5 text-[#EF4444]" />
                        ) : isTxRunning ? (
                          <Clock className="h-5 w-5 text-[#2563EB]" />
                        ) : (
                          <FileAudio className="h-5 w-5" />
                        )}
                      </div>
                      <h4 className="mt-3 text-sm font-semibold text-[#0F172A]">
                        {activeTxStatus === 'QUEUED'
                          ? 'Awaiting Background Worker'
                          : activeTxStatus === 'PROCESSING'
                            ? 'Transcribing Audio Locally...'
                            : activeTxStatus === 'FAILED'
                              ? 'No Transcript Available'
                              : 'Not Transcribed Yet'}
                      </h4>
                      <p className="mt-1 max-w-sm text-xs text-[#64748B]">
                        {isTxRunning
                          ? 'Ensure `python -m app.workers.transcription_worker` is running. Timestamped segments will appear automatically upon completion.'
                          : activeTxStatus === 'FAILED'
                            ? 'Use Retry Job on the left panel after inspecting the error reason.'
                            : 'Click Start Local Transcription on the left panel to process this recording.'}
                      </p>
                    </div>
                  ) : viewMode === 'paragraph' ? (
                    <div
                      dir="auto"
                      className="whitespace-pre-wrap rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-sm leading-7 text-[#0F172A]"
                    >
                      {latestResult.full_text ||
                        'No audible speech detected in this recording.'}
                    </div>
                  ) : filteredRawSegments.length === 0 ? (
                    <p className="py-10 text-center text-xs text-[#64748B]">
                      {rawSegments.length === 0
                        ? 'No speech segments detected by VAD filter in this recording.'
                        : `No transcript segments match "${segmentQuery}".`}
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {filteredRawSegments.map((seg) => {
                        const isActive =
                          currentTime >= seg.start_seconds &&
                          currentTime <=
                            Math.max(seg.end_seconds, seg.start_seconds + 0.1)
                        const segFindings =
                          findingsBySegmentIndex.get(seg.sequence_index) ?? []
                        const segWarnings =
                          qualityWarningsBySegmentIndex.get(seg.sequence_index) ??
                          []
                        const activeCorrection =
                          activeCorrectionsBySegIndex.get(seg.sequence_index)
                        const hasHighFinding = segFindings.some(
                          (f) => f.review_priority === 'HIGH',
                        )
                        const hasAnyFinding = segFindings.length > 0
                        const containerTone = isActive
                          ? 'border-[#2563EB] bg-blue-50/70 shadow-2xs'
                          : hasHighFinding
                            ? 'border-rose-300 bg-rose-50/70 hover:border-rose-400'
                            : hasAnyFinding
                              ? 'border-amber-300 bg-amber-50/70 hover:border-amber-400'
                              : segWarnings.length > 0
                                ? 'border-slate-300 bg-slate-100/70'
                                : 'border-[#E2E8F0] bg-white hover:border-slate-300 hover:bg-[#F8FAFC]'
                        const displayedText = activeCorrection
                          ? activeCorrection.corrected_text
                          : seg.text

                        return (
                          <div
                            key={seg.id}
                            role="button"
                            tabIndex={0}
                            onClick={() => seekToSeconds(seg.start_seconds, true)}
                            onKeyDown={(e) => {
                              if (e.key === 'Enter' || e.key === ' ') {
                                e.preventDefault()
                                seekToSeconds(seg.start_seconds, true)
                              }
                            }}
                            className={`w-full cursor-pointer rounded-xl border p-3 text-left transition-all ${containerTone}`}
                          >
                            <div className="flex items-start gap-3">
                              <span
                                className={`mt-0.5 shrink-0 rounded-md px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
                                  isActive
                                    ? 'bg-[#2563EB] text-white'
                                    : 'bg-slate-100 text-[#475569]'
                                }`}
                              >
                                {formatDuration(seg.start_seconds)} –{' '}
                                {formatDuration(seg.end_seconds)}
                              </span>
                              <div className="flex-1 space-y-1">
                                {(segFindings.length > 0 ||
                                  segWarnings.length > 0 ||
                                  activeCorrection) && (
                                  <div className="flex flex-wrap items-center gap-1">
                                    {segFindings.map((f) => (
                                      <Badge
                                        key={f.id}
                                        tone={
                                          f.review_priority === 'HIGH'
                                            ? 'error'
                                            : 'warning'
                                        }
                                      >
                                        {
                                          ANALYSIS_CATEGORY_META[f.category]
                                            .shortLabel
                                        }
                                      </Badge>
                                    ))}
                                    {segWarnings.length > 0 && (
                                      <Badge tone="neutral">Quality Check</Badge>
                                    )}
                                    {activeCorrection && (
                                      <Badge tone="primary">
                                        Admin Verified
                                      </Badge>
                                    )}
                                  </div>
                                )}
                                <p
                                  dir="auto"
                                  className="text-sm leading-relaxed text-[#0F172A]"
                                >
                                  {displayedText}
                                </p>
                                {activeCorrection && (
                                  <p
                                    dir="auto"
                                    className="text-[11px] text-[#64748B]"
                                  >
                                    Original ASR preserved: &ldquo;{seg.text}
                                    &rdquo;
                                  </p>
                                )}
                              </div>
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation()
                                  openCorrectionEditor(
                                    seg.sequence_index,
                                    displayedText,
                                    seg.id,
                                  )
                                }}
                                title="Add non-destructive admin transcript correction"
                                className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[#E2E8F0] bg-white px-1.5 py-0.5 text-[10px] font-medium text-[#475569] hover:border-[#2563EB] hover:text-[#2563EB]"
                              >
                                <Edit3 className="h-2.5 w-2.5" />
                                Correct
                              </button>
                            </div>

                            {editingCorrectionIdx === seg.sequence_index && (
                              <form
                                onClick={(e) => e.stopPropagation()}
                                onSubmit={(e) => void handleSaveCorrection(e)}
                                className="mt-2.5 space-y-2 rounded-lg border border-blue-200 bg-white p-2.5"
                              >
                                <textarea
                                  rows={2}
                                  value={correctionDraftText}
                                  onChange={(e) =>
                                    setCorrectionDraftText(e.target.value)
                                  }
                                  className="w-full rounded border border-[#CBD5E1] p-2 text-xs text-[#0F172A]"
                                  placeholder="Verified wording for future re-analysis..."
                                  required
                                />
                                <div className="flex flex-wrap items-center gap-2">
                                  <input
                                    type="text"
                                    value={correctionDraftReason}
                                    onChange={(e) =>
                                      setCorrectionDraftReason(e.target.value)
                                    }
                                    placeholder="Optional reason (e.g., ASR unit misheard)"
                                    className="flex-1 rounded border border-[#CBD5E1] px-2 py-1 text-xs"
                                  />
                                  <Button
                                    type="submit"
                                    size="sm"
                                    variant="primary"
                                    isLoading={correctionSaving}
                                  >
                                    Save Correction
                                  </Button>
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="ghost"
                                    onClick={() =>
                                      setEditingCorrectionIdx(null)
                                    }
                                  >
                                    Cancel
                                  </Button>
                                </div>
                              </form>
                            )}
                          </div>
                        )
                      })}
                    </div>
                  )}
                </div>
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  )
}
