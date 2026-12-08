import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle,
  Check,
  Clock,
  Copy,
  Download,
  FileAudio,
  FileText,
  Languages,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  RotateCw,
  Search,
  ShieldAlert,
  Sparkles,
  Users,
  Volume2,
  X,
} from 'lucide-react'

import { Button } from './ui/Button'
import { AlertBanner } from './ui/Feedback'
import { Badge, Skeleton } from './ui/Primitives'
import { ApiError, transcriptionApi } from '../lib/api'
import {
  TRANSCRIPTION_JOB_STATUS_META,
  formatBytes,
  formatDateTime,
  formatDuration,
  formatLanguageLabel,
} from '../lib/format'
import type {
  AudioRecordingDetailItem,
  TranscriptExportFormat,
} from '../types/api'

const PLAYBACK_RATES = [0.75, 1, 1.25, 1.5, 2]

export function TranscriptionDetailModal({
  recordingId,
  onClose,
  onUpdated,
}: {
  recordingId: string | null
  onClose: () => void
  onUpdated?: () => void
}) {
  if (!recordingId) return null
  return (
    <TranscriptionDetailWorkspace
      key={recordingId}
      recordingId={recordingId}
      onClose={onClose}
      onUpdated={onUpdated}
    />
  )
}

function TranscriptionDetailWorkspace({
  recordingId,
  onClose,
  onUpdated,
}: {
  recordingId: string
  onClose: () => void
  onUpdated?: () => void
}) {
  const [detail, setDetail] = useState<AudioRecordingDetailItem | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [audioUrl, setAudioUrl] = useState<string | null>(null)
  const [audioLoading, setAudioLoading] = useState(true)
  const [audioError, setAudioError] = useState<string | null>(null)

  const audioRef = useRef<HTMLAudioElement | null>(null)
  const [isPlaying, setIsPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [mediaDuration, setMediaDuration] = useState(0)
  const [playbackRate, setPlaybackRate] = useState(1)

  const [viewMode, setViewMode] = useState<'segments' | 'paragraph'>('segments')
  const [segmentQuery, setSegmentQuery] = useState('')
  const [copied, setCopied] = useState(false)
  const [actionLoading, setActionLoading] = useState(false)
  const [exportingFormat, setExportingFormat] = useState<TranscriptExportFormat | null>(null)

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
        err instanceof ApiError ? err.message : 'Unable to load recording workspace.',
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
        const rec = await transcriptionApi.getRecording(recordingId)
        if (cancelled) return
        setDetail(rec)
        setError(null)
        setLoading(false)

        if (rec.status === 'AVAILABLE') {
          try {
            const url = await transcriptionApi.fetchAudioStreamObjectUrl(recordingId)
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
            err instanceof ApiError ? err.message : 'Unable to load recording workspace.',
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
  }, [recordingId])

  // Escape-to-close listener
  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [onClose])

  const activeJobStatus = detail?.latest_job?.status

  // Live poll queued/processing transcription status every 2.5 seconds
  useEffect(() => {
    if (activeJobStatus !== 'QUEUED' && activeJobStatus !== 'PROCESSING') return

    const timer = window.setInterval(async () => {
      try {
        const refreshed = await transcriptionApi.getRecording(recordingId)
        setDetail(refreshed)
        const nextStatus = refreshed.latest_job?.status
        if (nextStatus === 'COMPLETED' || nextStatus === 'FAILED') {
          onUpdated?.()
        }
      } catch {
        // Keep silent during background polling
      }
    }, 2500)

    return () => window.clearInterval(timer)
  }, [recordingId, activeJobStatus, onUpdated])

  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.playbackRate = playbackRate
    }
  }, [playbackRate, audioUrl])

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
        // User gesture policy fallback
      })
    }
  }

  function skipBySeconds(delta: number) {
    seekToSeconds(currentTime + delta, false)
  }

  async function handleStartJob() {
    if (!detail) return
    setActionLoading(true)
    setError(null)
    try {
      await transcriptionApi.startTranscriptionJob(detail.id, 'auto')
      await loadDetail(detail.id, true)
      onUpdated?.()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not queue transcription job.')
    } finally {
      setActionLoading(false)
    }
  }

  async function handleRetryJob() {
    if (!detail?.latest_job) return
    setActionLoading(true)
    setError(null)
    try {
      await transcriptionApi.retryJob(detail.latest_job.id)
      await loadDetail(detail.id, true)
      onUpdated?.()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not retry transcription job.')
    } finally {
      setActionLoading(false)
    }
  }

  async function handleCopyTranscript() {
    const text = detail?.latest_result?.full_text
    if (!text) return
    try {
      await navigator.clipboard.writeText(text)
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
      await transcriptionApi.downloadExport(
        detail.id,
        format,
        `${detail.title.replace(/[^a-zA-Z0-9_-]+/g, '_')}.${format}`,
      )
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed exporting ${format.toUpperCase()}.`)
    } finally {
      setExportingFormat(null)
    }
  }

  const latestResult = detail?.latest_result ?? null
  const segments = useMemo(
    () => latestResult?.segments ?? [],
    [latestResult],
  )

  const filteredSegments = useMemo(() => {
    const q = segmentQuery.trim().toLowerCase()
    if (!q) return segments
    return segments.filter((s) => s.text.toLowerCase().includes(q))
  }, [segments, segmentQuery])

  const effectiveDuration =
    mediaDuration > 0 && Number.isFinite(mediaDuration)
      ? mediaDuration
      : detail?.duration_seconds ?? 0

  const jobMeta =
    TRANSCRIPTION_JOB_STATUS_META[detail?.latest_job?.status ?? 'UNPROCESSED']

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="studio-modal-title"
    >
      <div
        className="fixed inset-0 bg-[#0F172A]/60 backdrop-blur-[2px]"
        onClick={onClose}
      />

      <div className="relative z-10 flex max-h-[92vh] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-[#E2E8F0] bg-white shadow-2xl">
        {/* Top Modal Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] bg-[#F8FAFC] px-6 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 rounded-md bg-[#0F172A] px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-white">
                <Sparkles className="h-3 w-3 text-[#60A5FA]" />
                Transcription Studio
              </span>
              {detail && <Badge tone={jobMeta.tone}>{jobMeta.label}</Badge>}
              {detail && (
                <Badge tone="neutral">
                  {detail.source_type === 'MANUAL_UPLOAD'
                    ? 'Manual Upload'
                    : 'Exotel Call Recording'}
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

          <div className="flex items-center gap-2">
            {detail && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
                onClick={() => void loadDetail(detail.id)}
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
                <Skeleton className="h-40 w-full" />
              </div>
              <div className="space-y-4 lg:col-span-7">
                <Skeleton className="h-80 w-full" />
              </div>
            </div>
          ) : detail ? (
            <div className="grid gap-6 lg:grid-cols-12">
              {/* LEFT PANEL: Audio Player, Metadata & Worker State */}
              <div className="space-y-5 lg:col-span-5">
                {/* Secure Audio Player Card */}
                <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Volume2 className="h-4 w-4 text-[#2563EB]" />
                      <span className="text-xs font-semibold uppercase tracking-wide text-[#0F172A]">
                        Private Audio Playback
                      </span>
                    </div>
                    <span className="text-xs font-medium text-[#64748B] tabular-nums">
                      {formatDuration(currentTime)} / {formatDuration(effectiveDuration)}
                    </span>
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

                {/* Engine & Job Execution Card */}
                <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-[#0F172A]">
                      Transcription Job &amp; Engine
                    </h3>
                    <Badge tone={jobMeta.tone}>{jobMeta.label}</Badge>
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
                        <p className="text-[#64748B]">Attempts</p>
                        <p className="mt-0.5 font-semibold text-[#0F172A]">
                          {detail.latest_job.attempt_number} / {detail.latest_job.max_attempts}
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

                  {(activeJobStatus === 'QUEUED' || activeJobStatus === 'PROCESSING') && (
                    <div className="flex items-center gap-2 rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
                      <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-[#2563EB] border-t-transparent" />
                      <span>
                        {activeJobStatus === 'QUEUED'
                          ? 'Queued for the background Faster-Whisper worker. Checking status automatically...'
                          : 'Worker is currently processing audio locally on CPU. Checking for transcript...'}
                      </span>
                    </div>
                  )}

                  {activeJobStatus === 'FAILED' && (
                    <AlertBanner
                      tone="error"
                      title="Transcription Failed"
                      action={
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={handleRetryJob}
                          isLoading={actionLoading}
                        >
                          Retry Job
                        </Button>
                      }
                    >
                      {detail.latest_job?.error_message || 'Unexpected worker failure.'}
                    </AlertBanner>
                  )}

                  {!detail.latest_job && detail.status === 'AVAILABLE' && (
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      onClick={handleStartJob}
                      isLoading={actionLoading}
                      leftIcon={<Sparkles className="h-3.5 w-3.5" />}
                    >
                      Start Local Transcription
                    </Button>
                  )}
                </div>

                {/* Recording Metadata Card */}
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

                {/* Human Verification Notice + Phase 6.2/6.3 Future Milestones */}
                <AlertBanner tone="info" title="Human Verification Required">
                  Automated AI transcripts preserve spoken Hindi, Marathi, and English locally. Always confirm quoted numbers or commitments by replaying the recording.
                </AlertBanner>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="rounded-xl border border-dashed border-[#CBD5E1] bg-slate-50/70 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
                        <Users className="h-3.5 w-3.5 text-[#64748B]" />
                        Speaker Separation
                      </span>
                      <Badge tone="neutral">Phase 6.2</Badge>
                    </div>
                    <p className="mt-1 text-[11px] leading-relaxed text-[#64748B]">
                      Original multi-channel audio is preserved for future Salesperson vs Customer speaker attribution.
                    </p>
                  </div>
                  <div className="rounded-xl border border-dashed border-[#CBD5E1] bg-slate-50/70 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
                        <ShieldAlert className="h-3.5 w-3.5 text-[#64748B]" />
                        Price &amp; Fraud Audit
                      </span>
                      <Badge tone="neutral">Phase 6.3</Badge>
                    </div>
                    <p className="mt-1 text-[11px] leading-relaxed text-[#64748B]">
                      Automated suspicious statement &amp; official price comparison analysis coming in Phase 6.3+.
                    </p>
                  </div>
                </div>
              </div>

              {/* RIGHT PANEL: Multilingual Timestamped Transcript & Export */}
              <div className="flex flex-col rounded-xl border border-[#E2E8F0] bg-white lg:col-span-7">
                {/* Transcript Header & Export Toolbar */}
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <div className="flex items-center gap-1.5 text-sm font-bold text-[#0F172A]">
                      <FileText className="h-4 w-4 text-[#2563EB]" />
                      <span>Transcript</span>
                    </div>
                    {latestResult?.detected_language && (
                      <Badge tone="primary">
                        <Languages className="h-3 w-3" />
                        {formatLanguageLabel(latestResult.detected_language)}
                        {latestResult.language_probability !== null
                          ? ` (${Math.round(latestResult.language_probability * 100)}%)`
                          : ''}
                      </Badge>
                    )}
                    {latestResult && (
                      <span className="text-xs text-[#64748B]">
                        {latestResult.segment_count} segments
                      </span>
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
                        onClick={handleCopyTranscript}
                      >
                        {copied ? 'Copied' : 'Copy'}
                      </Button>
                      {(['txt', 'srt', 'vtt'] as TranscriptExportFormat[]).map((fmt) => (
                        <Button
                          key={fmt}
                          type="button"
                          size="sm"
                          variant="outline"
                          isLoading={exportingFormat === fmt}
                          leftIcon={<Download className="h-3.5 w-3.5" />}
                          onClick={() => void handleExport(fmt)}
                        >
                          {fmt.toUpperCase()}
                        </Button>
                      ))}
                    </div>
                  )}
                </div>

                {/* Filter & View Switcher */}
                {latestResult && (
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] bg-[#F8FAFC] px-4 py-2.5">
                    <div className="relative flex-1 min-w-[200px]">
                      <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]" />
                      <input
                        type="search"
                        value={segmentQuery}
                        onChange={(e) => setSegmentQuery(e.target.value)}
                        placeholder="Search within transcript segments..."
                        className="w-full rounded-lg border border-[#E2E8F0] bg-white py-1.5 pl-8 pr-3 text-xs text-[#0F172A] placeholder:text-slate-400 focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
                      />
                    </div>

                    <div className="inline-flex rounded-lg border border-[#E2E8F0] bg-white p-0.5 text-xs">
                      <button
                        type="button"
                        onClick={() => setViewMode('segments')}
                        className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                          viewMode === 'segments'
                            ? 'bg-[#0F172A] text-white'
                            : 'text-[#64748B] hover:text-[#0F172A]'
                        }`}
                      >
                        Timestamps ({segments.length})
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
                    </div>
                  </div>
                )}

                {/* Transcript Content Container */}
                <div className="flex-1 overflow-y-auto p-4 max-h-[540px]">
                  {!latestResult ? (
                    <div className="flex flex-col items-center justify-center py-14 text-center">
                      <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] text-[#64748B]">
                        {activeJobStatus === 'FAILED' ? (
                          <AlertTriangle className="h-5 w-5 text-[#EF4444]" />
                        ) : activeJobStatus === 'QUEUED' ||
                          activeJobStatus === 'PROCESSING' ? (
                          <Clock className="h-5 w-5 text-[#2563EB]" />
                        ) : (
                          <FileAudio className="h-5 w-5" />
                        )}
                      </div>
                      <h4 className="mt-3 text-sm font-semibold text-[#0F172A]">
                        {activeJobStatus === 'QUEUED'
                          ? 'Awaiting Background Worker'
                          : activeJobStatus === 'PROCESSING'
                            ? 'Transcribing Audio Locally...'
                            : activeJobStatus === 'FAILED'
                              ? 'No Transcript Available'
                              : 'Not Transcribed Yet'}
                      </h4>
                      <p className="mt-1 max-w-sm text-xs text-[#64748B]">
                        {activeJobStatus === 'QUEUED' || activeJobStatus === 'PROCESSING'
                          ? 'Ensure `python -m app.workers.transcription_worker` is running on the server. Timestamped segments will appear here automatically upon completion.'
                          : activeJobStatus === 'FAILED'
                            ? 'Use Retry Job on the left panel after inspecting the error reason.'
                            : 'Click Start Local Transcription on the left panel to process this recording.'}
                      </p>
                    </div>
                  ) : viewMode === 'paragraph' ? (
                    <div
                      dir="auto"
                      className="whitespace-pre-wrap rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-sm leading-7 text-[#0F172A]"
                    >
                      {latestResult.full_text || 'No audible speech detected in this recording.'}
                    </div>
                  ) : filteredSegments.length === 0 ? (
                    <p className="py-10 text-center text-xs text-[#64748B]">
                      {segments.length === 0
                        ? 'No speech segments detected by VAD filter in this recording.'
                        : `No transcript segments match "${segmentQuery}".`}
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {filteredSegments.map((seg) => {
                        const isActive =
                          currentTime >= seg.start_seconds &&
                          currentTime <= Math.max(seg.end_seconds, seg.start_seconds + 0.1)
                        return (
                          <button
                            key={seg.id}
                            type="button"
                            onClick={() => seekToSeconds(seg.start_seconds, true)}
                            className={`w-full rounded-xl border p-3 text-left transition-all ${
                              isActive
                                ? 'border-[#2563EB] bg-blue-50/70 shadow-2xs'
                                : 'border-[#E2E8F0] bg-white hover:border-slate-300 hover:bg-[#F8FAFC]'
                            }`}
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
                              <p
                                dir="auto"
                                className="flex-1 text-sm leading-relaxed text-[#0F172A]"
                              >
                                {seg.text}
                              </p>
                            </div>
                          </button>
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
