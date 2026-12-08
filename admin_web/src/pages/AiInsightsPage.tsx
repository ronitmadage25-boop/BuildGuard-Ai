import { useCallback, useEffect, useState, type DragEvent } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Cpu,
  ExternalLink,
  FileAudio,
  RefreshCw,
  RotateCw,
  Search,
  ShieldAlert,
  Sparkles,
  Trash2,
  UploadCloud,
  Users,
} from 'lucide-react'

import { TranscriptionDetailModal } from '../components/TranscriptionDetailModal'
import { Button } from '../components/ui/Button'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import { Select, Textarea } from '../components/ui/FormControls'
import { Input } from '../components/ui/Input'
import { StaggerCard, StaggerSection } from '../components/ui/MotionPrimitives'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import {
  ApiError,
  customersApi,
  employeesApi,
  transcriptionApi,
} from '../lib/api'
import {
  ANALYSIS_PRIORITY_META,
  PRICE_OUTCOME_META,
  TRANSCRIPTION_JOB_STATUS_META,
  formatBytes,
  formatDateTime,
  formatDuration,
  formatLanguageLabel,
} from '../lib/format'
import type {
  AudioRecordingItem,
  AudioRecordingSourceType,
  CustomerItem,
  EmployeeItem,
  TranscriptionOverviewResponse,
} from '../types/api'

const ACCEPTED_AUDIO_EXTENSIONS =
  '.mp3,.wav,.m4a,.aac,.ogg,.oga,.opus,.flac,.webm,audio/*'

export function AiInsightsPage() {
  const [overview, setOverview] = useState<TranscriptionOverviewResponse | null>(null)
  const [recordings, setRecordings] = useState<AudioRecordingItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const pageSize = 15

  const [customers, setCustomers] = useState<CustomerItem[]>([])
  const [employees, setEmployees] = useState<EmployeeItem[]>([])

  // Library filters
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [jobStatusFilter, setJobStatusFilter] = useState('')
  const [languageFilter, setLanguageFilter] = useState('')
  const [sourceFilter, setSourceFilter] = useState<AudioRecordingSourceType | ''>('')

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Upload form state
  const [dragActive, setDragActive] = useState(false)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [customerId, setCustomerId] = useState('')
  const [employeeId, setEmployeeId] = useState('')
  const [recordedAt, setRecordedAt] = useState('')
  const [notes, setNotes] = useState('')
  const [requestedLanguage, setRequestedLanguage] = useState('auto')
  const [startTranscription, setStartTranscription] = useState(true)
  const [consentConfirmed, setConsentConfirmed] = useState(false)

  const [uploading, setUploading] = useState(false)
  const [uploadPercent, setUploadPercent] = useState(0)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null)

  // Workspace modal & row actions
  const [activeRecordingId, setActiveRecordingId] = useState<string | null>(null)
  const [retryingJobId, setRetryingJobId] = useState<string | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<AudioRecordingItem | null>(null)
  const [deleteReason, setDeleteReason] = useState('Administrator manual deletion')
  const [deleting, setDeleting] = useState(false)

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(search.trim())
      setPage(1)
    }, 300)
    return () => window.clearTimeout(timer)
  }, [search])

  // Load customer & salesperson attribution pickers once
  useEffect(() => {
    let active = true
    Promise.all([
      customersApi.list({ page: 1, page_size: 100 }),
      employeesApi.list(),
    ])
      .then(([custRes, empRes]) => {
        if (!active) return
        setCustomers(custRes.items)
        setEmployees(empRes)
      })
      .catch(() => {
        // Optional pickers degrade gracefully without blocking page
      })
    return () => {
      active = false
    }
  }, [])

  const fetchStudioData = useCallback(async () => {
    const [ovRes, listRes] = await Promise.all([
      transcriptionApi.getOverview(),
      transcriptionApi.listRecordings({
        search: debouncedSearch || undefined,
        job_status: jobStatusFilter || undefined,
        language: languageFilter || undefined,
        source_type: sourceFilter || undefined,
        page,
        page_size: pageSize,
      }),
    ])
    return { ovRes, listRes }
  }, [debouncedSearch, jobStatusFilter, languageFilter, sourceFilter, page])

  const reloadStudio = useCallback(async () => {
    setLoading(true)
    try {
      const { ovRes, listRes } = await fetchStudioData()
      setOverview(ovRes)
      setRecordings(listRes.items)
      setTotal(listRes.total)
      setError(null)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to load AI Transcription Studio data.',
      )
    } finally {
      setLoading(false)
    }
  }, [fetchStudioData])

  useEffect(() => {
    let active = true
    fetchStudioData()
      .then(({ ovRes, listRes }) => {
        if (!active) return
        setOverview(ovRes)
        setRecordings(listRes.items)
        setTotal(listRes.total)
        setError(null)
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load AI Transcription Studio data.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [fetchStudioData])

  const hasActiveQueueItems =
    (overview?.queued_jobs ?? 0) > 0 ||
    (overview?.processing_jobs ?? 0) > 0 ||
    (overview?.diarization_active_jobs ?? 0) > 0 ||
    (overview?.analysis_active_jobs ?? 0) > 0 ||
    recordings.some(
      (r) =>
        r.latest_job?.status === 'QUEUED' ||
        r.latest_job?.status === 'PROCESSING' ||
        r.diarization_status === 'QUEUED' ||
        r.diarization_status === 'PROCESSING' ||
        r.analysis_status === 'QUEUED' ||
        r.analysis_status === 'PROCESSING',
    )

  // Refresh studio automatically while background worker processes active jobs
  useEffect(() => {
    if (!hasActiveQueueItems) return
    const timer = window.setInterval(async () => {
      try {
        const { ovRes, listRes } = await fetchStudioData()
        setOverview(ovRes)
        setRecordings(listRes.items)
        setTotal(listRes.total)
      } catch {
        // Keep polling silent
      }
    }, 3000)
    return () => window.clearInterval(timer)
  }, [hasActiveQueueItems, fetchStudioData])

  function handleSelectFile(file: File | null) {
    setUploadError(null)
    setUploadSuccess(null)
    setSelectedFile(file)
    if (file && !title.trim()) {
      const stripped = file.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim()
      if (stripped.length >= 2) {
        setTitle(stripped)
      }
    }
  }

  function handleDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault()
    setDragActive(false)
    const dropped = e.dataTransfer.files?.[0]
    if (dropped) {
      handleSelectFile(dropped)
    }
  }

  async function handleUploadSubmit(e: React.FormEvent) {
    e.preventDefault()
    setUploadError(null)
    setUploadSuccess(null)

    if (!selectedFile) {
      setUploadError('Select an audio file (MP3, WAV, M4A, AAC, OGG, FLAC, or WebM) first.')
      return
    }
    if (title.trim().length < 2) {
      setUploadError('Enter a descriptive recording title (at least 2 characters).')
      return
    }
    if (!consentConfirmed) {
      setUploadError(
        'Participant consent & recording notice confirmation is required before uploading.',
      )
      return
    }

    setUploading(true)
    setUploadPercent(0)
    try {
      const isoRecorded = recordedAt ? new Date(recordedAt).toISOString() : undefined
      const created = await transcriptionApi.uploadRecording(
        {
          file: selectedFile,
          title: title.trim(),
          consentConfirmed,
          customerId: customerId || undefined,
          employeeId: employeeId || undefined,
          recordedAt: isoRecorded,
          notes: notes.trim() || undefined,
          startTranscription,
          requestedLanguage,
        },
        (pct) => setUploadPercent(pct),
      )

      setSelectedFile(null)
      setTitle('')
      setCustomerId('')
      setEmployeeId('')
      setRecordedAt('')
      setNotes('')
      setConsentConfirmed(false)
      setUploadPercent(0)
      setUploadSuccess(
        startTranscription
          ? `"${created.title}" uploaded cleanly and queued for local Faster-Whisper transcription.`
          : `"${created.title}" stored securely in private company storage.`,
      )

      await reloadStudio()
      setActiveRecordingId(created.id)
    } catch (err) {
      setUploadError(
        err instanceof ApiError ? err.message : 'Failed uploading recording audio.',
      )
    } finally {
      setUploading(false)
    }
  }

  async function handleRetryRow(jobId: string) {
    setRetryingJobId(jobId)
    setError(null)
    try {
      await transcriptionApi.retryJob(jobId)
      await reloadStudio()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed queuing job retry.')
    } finally {
      setRetryingJobId(null)
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return
    setDeleting(true)
    setError(null)
    try {
      await transcriptionApi.deleteRecording(deleteTarget.id, deleteReason)
      if (activeRecordingId === deleteTarget.id) {
        setActiveRecordingId(null)
      }
      setDeleteTarget(null)
      setDeleteReason('Administrator manual deletion')
      await reloadStudio()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to delete recording.')
    } finally {
      setDeleting(false)
    }
  }

  function clearFilters() {
    setSearch('')
    setDebouncedSearch('')
    setJobStatusFilter('')
    setLanguageFilter('')
    setSourceFilter('')
    setPage(1)
  }

  const totalPages = Math.max(Math.ceil(total / pageSize), 1)
  const languageChoices = Array.from(
    new Set([...(overview?.languages_detected || []), 'en', 'hi', 'mr']),
  ).sort()

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold text-[#0F172A]">
              AI Insights — Conversation Intelligence &amp; Price Verification
            </h1>
            <Badge tone="primary">Phase 6.4 · Whisper + Pyannote + Qwen3 + Ledger</Badge>
          </div>
          <p className="mt-1 text-sm text-[#64748B]">
            Private local speech-to-text, speaker diarization, contextual compliance review, and PostgreSQL property price verification.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {overview && (
            <>
              <Badge tone={overview.ai_transcription_enabled ? 'navy' : 'error'}>
                <Cpu className="h-3 w-3" />
                {overview.whisper_model} · {overview.whisper_device}
              </Badge>
              <Badge tone={overview.ai_analysis_enabled ? 'primary' : 'neutral'}>
                <ShieldAlert className="h-3 w-3" />
                {overview.analysis_model} (Ollama)
              </Badge>
            </>
          )}
          <Button
            type="button"
            variant="outline"
            size="sm"
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            onClick={() => void reloadStudio()}
            disabled={loading}
          >
            Refresh
          </Button>
        </div>
      </div>

      {overview && !overview.ai_transcription_enabled && (
        <AlertBanner tone="warning" title="AI Transcription Disabled">
          `AI_TRANSCRIPTION_ENABLED` is currently false on the backend server. Audio uploads remain stored, but transcription queueing is disabled.
        </AlertBanner>
      )}

      {error && <AlertBanner tone="error">{error}</AlertBanner>}

      {/* Section A: Real DB-Backed Overview Metrics */}
      {loading && !overview ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-7">
          {Array.from({ length: 7 }).map((_, idx) => (
            <Skeleton key={idx} className="h-24 w-full" />
          ))}
        </div>
      ) : (
        <StaggerSection className="grid gap-4 sm:grid-cols-2 lg:grid-cols-7">
          <StaggerCard>
            <Card className="p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#64748B]">Total Recordings</span>
                <FileAudio className="h-4 w-4 text-[#2563EB]" />
              </div>
              <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
                {overview?.available_recordings ?? 0}
              </p>
              <p className="mt-1 text-[11px] text-[#64748B]">Active company files</p>
            </Card>
          </StaggerCard>

          <StaggerCard>
            <Card className="p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#64748B]">Queued</span>
                <Clock className="h-4 w-4 text-[#2563EB]" />
              </div>
              <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
                {overview?.queued_jobs ?? 0}
              </p>
              <p className="mt-1 text-[11px] text-[#64748B]">Waiting for worker</p>
            </Card>
          </StaggerCard>

          <StaggerCard>
            <Card className="p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#64748B]">Processing</span>
                <Sparkles className="h-4 w-4 text-[#F59E0B]" />
              </div>
              <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
                {overview?.processing_jobs ?? 0}
              </p>
              <p className="mt-1 text-[11px] text-[#64748B]">Running locally on CPU</p>
            </Card>
          </StaggerCard>

          <StaggerCard>
            <Card className="p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#64748B]">Completed</span>
                <CheckCircle2 className="h-4 w-4 text-[#10B981]" />
              </div>
              <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
                {overview?.completed_transcriptions ?? 0}
              </p>
              <p className="mt-1 text-[11px] text-[#64748B]">Transcripts ready</p>
            </Card>
          </StaggerCard>

          <StaggerCard>
            <Card className="p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#64748B]">Failed</span>
                <AlertCircle className="h-4 w-4 text-[#EF4444]" />
              </div>
              <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
                {overview?.failed_jobs ?? 0}
              </p>
              <p className="mt-1 text-[11px] text-[#64748B]">Retryable errors</p>
            </Card>
          </StaggerCard>

          <StaggerCard>
            <Card className="p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#64748B]">Speakers Analyzed</span>
                <Users className="h-4 w-4 text-[#2563EB]" />
              </div>
              <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
                {overview?.diarization_completed_count ?? 0}
              </p>
              <p className="mt-1 truncate text-[11px] text-[#64748B]">
                {(overview?.diarization_active_jobs ?? 0) > 0
                  ? `${overview?.diarization_active_jobs} active · ${formatDuration(overview?.total_processed_audio_seconds ?? 0)} transcribed`
                  : `${formatDuration(overview?.total_processed_audio_seconds ?? 0)} audio · ${(overview?.languages_detected.length ? overview.languages_detected.map((l) => l.toUpperCase()).join(', ') : 'Auto')}`}
              </p>
            </Card>
          </StaggerCard>

          <StaggerCard>
            <Card className="p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#64748B]">AI Risk Review</span>
                <ShieldAlert className="h-4 w-4 text-[#EF4444]" />
              </div>
              <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
                {overview?.analysis_completed_count ?? 0}
              </p>
              <p className="mt-1 truncate text-[11px] text-[#64748B]">
                {(overview?.analysis_active_jobs ?? 0) > 0
                  ? `${overview?.analysis_active_jobs} queued/active`
                  : `${overview?.analysis_high_priority_count ?? 0} high · ${overview?.price_discrepancy_high_count ?? 0} price flags`}
              </p>
            </Card>
          </StaggerCard>
        </StaggerSection>
      )}

      {/* Section B: Upload & Queue Local Transcription */}
      <Card className="p-6">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-4">
          <div>
            <h2 className="text-base font-bold text-[#0F172A]">
              Upload Audio Recording for Local Transcription
            </h2>
            <p className="text-xs text-[#64748B]">
              Supports MP3, WAV, M4A, AAC, OGG, FLAC, and WebM up to 100 MB / 60 minutes. Original multi-channel files remain untouched on server.
            </p>
          </div>
          <Badge tone="neutral">Private Company Storage</Badge>
        </div>

        <form onSubmit={handleUploadSubmit} className="mt-5 grid gap-6 lg:grid-cols-12">
          {/* Drag-and-drop Zone */}
          <div className="space-y-4 lg:col-span-5">
            <div
              onDragOver={(e) => {
                e.preventDefault()
                setDragActive(true)
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
              className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition-colors ${
                dragActive
                  ? 'border-[#2563EB] bg-blue-50/70'
                  : selectedFile
                    ? 'border-emerald-300 bg-emerald-50/40'
                    : 'border-[#CBD5E1] bg-[#F8FAFC] hover:border-[#94A3B8]'
              }`}
            >
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-white border border-[#E2E8F0] text-[#2563EB] shadow-2xs">
                <UploadCloud className="h-6 w-6" />
              </div>
              {selectedFile ? (
                <>
                  <p className="mt-3 text-sm font-semibold text-[#0F172A] break-all">
                    {selectedFile.name}
                  </p>
                  <p className="mt-1 text-xs text-[#64748B]">
                    {formatBytes(selectedFile.size)} · Ready for secure upload
                  </p>
                </>
              ) : (
                <>
                  <p className="mt-3 text-sm font-semibold text-[#0F172A]">
                    Drag and drop an audio recording here
                  </p>
                  <p className="mt-1 text-xs text-[#64748B]">
                    MP3, WAV, M4A, AAC, OGG, FLAC, or WebM
                  </p>
                </>
              )}

              <label className="mt-4 inline-flex cursor-pointer items-center gap-2 rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-2 text-xs font-semibold text-[#0F172A] shadow-2xs hover:bg-slate-50">
                <span>{selectedFile ? 'Choose Different File' : 'Browse Audio File'}</span>
                <input
                  type="file"
                  accept={ACCEPTED_AUDIO_EXTENSIONS}
                  className="sr-only"
                  onChange={(e) => handleSelectFile(e.target.files?.[0] ?? null)}
                />
              </label>
            </div>

            {uploading && (
              <div className="space-y-1.5 rounded-xl border border-blue-200 bg-blue-50 px-4 py-3">
                <div className="flex items-center justify-between text-xs font-semibold text-blue-900">
                  <span>Uploading encrypted multipart audio...</span>
                  <span className="tabular-nums">{uploadPercent}%</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-blue-200">
                  <div
                    className="h-full bg-[#2563EB] transition-all duration-150"
                    style={{ width: `${uploadPercent}%` }}
                  />
                </div>
              </div>
            )}

            {uploadError && <AlertBanner tone="error">{uploadError}</AlertBanner>}
            {uploadSuccess && <AlertBanner tone="success">{uploadSuccess}</AlertBanner>}
          </div>

          {/* Form Fields */}
          <div className="space-y-4 lg:col-span-7">
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                id="recording-title"
                label="Recording Title *"
                placeholder="e.g., Site Visit Follow-up — Rohan Kulkarni"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />

              <Select
                id="recording-language"
                label="Language Recognition Mode"
                value={requestedLanguage}
                onChange={(e) => setRequestedLanguage(e.target.value)}
              >
                <option value="auto">Auto-Detect (Hindi / Marathi / English)</option>
                <option value="en">English (en)</option>
                <option value="hi">Hindi (hi)</option>
                <option value="mr">Marathi (mr)</option>
              </Select>
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <Select
                id="recording-customer"
                label="Linked Customer (Optional)"
                value={customerId}
                onChange={(e) => setCustomerId(e.target.value)}
              >
                <option value="">None / Unlinked</option>
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.full_name} ({c.primary_phone})
                  </option>
                ))}
              </Select>

              <Select
                id="recording-employee"
                label="Salesperson (Optional)"
                value={employeeId}
                onChange={(e) => setEmployeeId(e.target.value)}
              >
                <option value="">None / Unassigned</option>
                {employees.map((emp) => (
                  <option key={emp.id} value={emp.id}>
                    {emp.full_name} ({emp.role})
                  </option>
                ))}
              </Select>

              <Input
                id="recording-date"
                label="Recorded At (Optional)"
                type="datetime-local"
                value={recordedAt}
                onChange={(e) => setRecordedAt(e.target.value)}
              />
            </div>

            <Textarea
              id="recording-notes"
              label="Compliance / Context Notes (Optional)"
              rows={2}
              placeholder="Optional context (e.g., project discussion, customer site visit debrief)"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />

            <div className="space-y-2.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
              <label className="flex items-start gap-2.5 text-xs text-[#0F172A] cursor-pointer">
                <input
                  type="checkbox"
                  checked={consentConfirmed}
                  onChange={(e) => setConsentConfirmed(e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded border-[#CBD5E1] text-[#2563EB] focus:ring-[#2563EB]"
                />
                <span>
                  <strong>Mandatory Consent Confirmation:</strong> I confirm this authorized recording includes participant awareness/consent of business recording &amp; AI transcription processing.
                </span>
              </label>

              <label className="flex items-center gap-2.5 text-xs text-[#475569] cursor-pointer">
                <input
                  type="checkbox"
                  checked={startTranscription}
                  onChange={(e) => setStartTranscription(e.target.checked)}
                  className="h-4 w-4 rounded border-[#CBD5E1] text-[#2563EB] focus:ring-[#2563EB]"
                />
                <span>
                  Automatically queue local Faster-Whisper transcription right after upload
                </span>
              </label>
            </div>

            <div className="flex justify-end">
              <Button
                type="submit"
                variant="primary"
                isLoading={uploading}
                leftIcon={<Sparkles className="h-4 w-4" />}
              >
                {startTranscription
                  ? 'Upload & Start Transcription'
                  : 'Upload Audio Only'}
              </Button>
            </div>
          </div>
        </form>
      </Card>

      {/* Section C: Recording Library */}
      <Card className="overflow-hidden">
        <div className="border-b border-[#E2E8F0] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-[#0F172A]">Recording Library</h2>
              <p className="text-xs text-[#64748B]">
                Click any recording to open synchronized audio playback, clickable timestamp segments, search, and TXT/SRT/VTT exports.
              </p>
            </div>
            {(search || jobStatusFilter || languageFilter || sourceFilter) && (
              <Button type="button" variant="ghost" size="sm" onClick={clearFilters}>
                Clear Filters
              </Button>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]" />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search title, filename, or notes..."
                className="w-full rounded-lg border border-[#E2E8F0] bg-white py-2 pl-9 pr-3 text-sm text-[#0F172A] placeholder:text-slate-400 focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
              />
            </div>

            <select
              aria-label="Filter by transcription status"
              value={jobStatusFilter}
              onChange={(e) => {
                setJobStatusFilter(e.target.value)
                setPage(1)
              }}
              className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
            >
              <option value="">All Job Statuses</option>
              <option value="QUEUED">Queued</option>
              <option value="PROCESSING">Processing</option>
              <option value="COMPLETED">Completed</option>
              <option value="FAILED">Failed</option>
              <option value="UNPROCESSED">Unprocessed</option>
            </select>

            <select
              aria-label="Filter by detected language"
              value={languageFilter}
              onChange={(e) => {
                setLanguageFilter(e.target.value)
                setPage(1)
              }}
              className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
            >
              <option value="">All Detected Languages</option>
              {languageChoices.map((lang) => (
                <option key={lang} value={lang}>
                  {formatLanguageLabel(lang)}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by source type"
              value={sourceFilter}
              onChange={(e) => {
                setSourceFilter(e.target.value as AudioRecordingSourceType | '')
                setPage(1)
              }}
              className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
            >
              <option value="">All Sources</option>
              <option value="MANUAL_UPLOAD">Manual Upload</option>
              <option value="EXOTEL_RECORDING">Exotel Recording</option>
            </select>
          </div>
        </div>

        {loading && recordings.length === 0 ? (
          <div className="p-6 space-y-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-14 w-full" />
            ))}
          </div>
        ) : recordings.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={<FileAudio className="h-6 w-6" />}
              title="No AI audio recordings found"
              description={
                debouncedSearch || jobStatusFilter || languageFilter || sourceFilter
                  ? 'Try clearing filters or uploading a new recording above.'
                  : 'Upload a Hindi, Marathi, or English audio recording above to run private local transcription.'
              }
            />
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-[#E2E8F0] bg-[#F8FAFC] text-xs font-semibold uppercase tracking-wide text-[#64748B]">
                  <tr>
                    <th className="px-5 py-3">Recording</th>
                    <th className="px-4 py-3">Attribution</th>
                    <th className="px-4 py-3">Audio</th>
                    <th className="px-4 py-3">Language &amp; Segments</th>
                    <th className="px-4 py-3">Speakers</th>
                    <th className="px-4 py-3">AI Risk</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Uploaded</th>
                    <th className="px-5 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2E8F0]">
                  {recordings.map((rec) => {
                    const jobState = rec.latest_job?.status ?? 'UNPROCESSED'
                    const badge = TRANSCRIPTION_JOB_STATUS_META[jobState]
                    return (
                      <tr
                        key={rec.id}
                        className="hover:bg-[#F8FAFC]/80 transition-colors"
                      >
                        <td className="px-5 py-3.5 max-w-[260px]">
                          <button
                            type="button"
                            onClick={() => setActiveRecordingId(rec.id)}
                            className="text-left group"
                          >
                            <p className="font-semibold text-[#0F172A] group-hover:text-[#2563EB] transition-colors truncate">
                              {rec.title}
                            </p>
                            <p className="text-xs text-[#64748B] truncate">
                              {rec.original_filename}
                            </p>
                          </button>
                        </td>

                        <td className="px-4 py-3.5 text-xs">
                          <p className="font-medium text-[#0F172A]">
                            {rec.customer_name || 'Unlinked Customer'}
                          </p>
                          <p className="text-[#64748B]">
                            {rec.employee_name || 'No salesperson assigned'}
                          </p>
                        </td>

                        <td className="px-4 py-3.5 text-xs tabular-nums">
                          <p className="font-semibold text-[#0F172A]">
                            {formatDuration(rec.duration_seconds)}
                          </p>
                          <p className="text-[#64748B]">
                            {formatBytes(rec.size_bytes)}
                          </p>
                        </td>

                        <td className="px-4 py-3.5 text-xs">
                          {rec.detected_language ? (
                            <div>
                              <Badge tone="primary">
                                {rec.detected_language.toUpperCase()}
                              </Badge>
                              <p className="mt-1 text-[#64748B]">
                                {rec.segment_count ?? 0} segments
                                {rec.processing_duration_seconds !== null
                                  ? ` · ${rec.processing_duration_seconds.toFixed(1)}s`
                                  : ''}
                              </p>
                            </div>
                          ) : (
                            <span className="text-[#94A3B8]">Pending result</span>
                          )}
                        </td>

                        <td className="px-4 py-3.5 text-xs">
                          {rec.diarization_status === 'COMPLETED' ? (
                            <div className="space-y-1">
                              <Badge tone={rec.possible_additional_speaker ? 'warning' : 'success'}>
                                {rec.detected_speaker_count ?? 0}{' '}
                                {(rec.detected_speaker_count ?? 0) === 1 ? 'Speaker' : 'Speakers'}
                              </Badge>
                              {rec.possible_additional_speaker && (
                                <p className="text-[11px] font-medium text-amber-700">
                                  Possible extra speaker
                                </p>
                              )}
                            </div>
                          ) : rec.diarization_status === 'QUEUED' ||
                            rec.diarization_status === 'PROCESSING' ? (
                            <Badge tone="primary">
                              {rec.diarization_status === 'QUEUED'
                                ? 'Speakers Queued'
                                : 'Analyzing Speakers'}
                            </Badge>
                          ) : rec.diarization_status === 'FAILED' ? (
                            <Badge tone="error">Diarization Failed</Badge>
                          ) : (
                            <span className="text-[#94A3B8]">Not analyzed</span>
                          )}
                        </td>

                        <td className="px-4 py-3.5 text-xs">
                          {rec.analysis_status === 'COMPLETED' && rec.analysis_priority ? (
                            <div className="space-y-1">
                              <Badge
                                tone={ANALYSIS_PRIORITY_META[rec.analysis_priority].tone}
                              >
                                {ANALYSIS_PRIORITY_META[rec.analysis_priority].label}
                              </Badge>
                              <p className="text-[11px] text-[#64748B]">
                                {rec.analysis_findings_count ?? 0} finding
                                {(rec.analysis_findings_count ?? 0) === 1 ? '' : 's'}
                                {rec.analysis_is_stale ? ' · Stale' : ''}
                              </p>
                              {rec.price_verification_outcome && (
                                <Badge
                                  tone={
                                    PRICE_OUTCOME_META[
                                      rec.price_verification_outcome
                                    ].tone
                                  }
                                >
                                  {
                                    PRICE_OUTCOME_META[
                                      rec.price_verification_outcome
                                    ].label
                                  }
                                </Badge>
                              )}
                            </div>
                          ) : rec.analysis_status === 'QUEUED' ||
                            rec.analysis_status === 'PROCESSING' ? (
                            <Badge tone="primary">
                              {rec.analysis_status === 'QUEUED'
                                ? 'AI Queued'
                                : 'Analyzing Risk'}
                            </Badge>
                          ) : rec.analysis_status === 'FAILED' ? (
                            <Badge tone="error">Analysis Failed</Badge>
                          ) : (
                            <span className="text-[#94A3B8]">Not reviewed</span>
                          )}
                        </td>

                        <td className="px-4 py-3.5">
                          <Badge tone={badge.tone}>{badge.label}</Badge>
                          {rec.latest_job?.status === 'FAILED' &&
                            rec.latest_job.error_message && (
                              <p
                                className="mt-1 max-w-[180px] truncate text-[11px] text-[#EF4444]"
                                title={rec.latest_job.error_message}
                              >
                                {rec.latest_job.error_message}
                              </p>
                            )}
                        </td>

                        <td className="px-4 py-3.5 text-xs text-[#64748B] whitespace-nowrap">
                          {formatDateTime(rec.created_at)}
                        </td>

                        <td className="px-5 py-3.5 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-1.5">
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              leftIcon={<ExternalLink className="h-3.5 w-3.5" />}
                              onClick={() => setActiveRecordingId(rec.id)}
                            >
                              Open
                            </Button>

                            {rec.latest_job?.status === 'FAILED' && (
                              <Button
                                type="button"
                                size="sm"
                                variant="secondary"
                                leftIcon={<RotateCw className="h-3.5 w-3.5" />}
                                isLoading={retryingJobId === rec.latest_job.id}
                                onClick={() =>
                                  rec.latest_job && handleRetryRow(rec.latest_job.id)
                                }
                              >
                                Retry
                              </Button>
                            )}

                            {rec.source_type === 'MANUAL_UPLOAD' && (
                              <Button
                                type="button"
                                size="sm"
                                variant="ghost"
                                aria-label={`Delete ${rec.title}`}
                                disabled={
                                  rec.latest_job?.status === 'PROCESSING' ||
                                  rec.latest_analysis_job?.status === 'PROCESSING' ||
                                  rec.diarization_status === 'PROCESSING'
                                }
                                onClick={() => setDeleteTarget(rec)}
                              >
                                <Trash2 className="h-3.5 w-3.5 text-[#EF4444]" />
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>

            {totalPages > 1 && (
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#E2E8F0] px-5 py-3 text-xs text-[#64748B]">
                <span>
                  Page {page} of {totalPages} ({total} total recordings)
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  >
                    Next
                  </Button>
                </div>
              </div>
            )}
          </>
        )}
      </Card>

      {/* Section D: Honest Phase 6.2+ Roadmap Strip */}
      <div className="grid gap-4 md:grid-cols-2">
        <Card className="border-emerald-200/80 bg-emerald-50/40 p-5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-bold text-[#0F172A]">
              <Users className="h-4 w-4 text-[#10B981]" />
              <span>Local Speaker Diarization Active</span>
            </div>
            <Badge tone="success">Active · Phase 6.2</Badge>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-[#475569]">
            Pyannote Community-1 runs locally on CPU to separate speakers, highlight overlapping speech, and support Admin-verified role assignments without altering original transcripts.
          </p>
        </Card>

        <Card className="border-blue-200/80 bg-blue-50/40 p-5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-bold text-[#0F172A]">
              <ShieldAlert className="h-4 w-4 text-[#2563EB]" />
              <span>Local Qwen3 Risk &amp; Ledger Verification Active</span>
            </div>
            <Badge tone="primary">Active · Phase 6.4</Badge>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-[#475569]">
            Local Ollama `qwen3:4b` extracts multilingual property &amp; monetary statements, and Python backend math verifies quotations against immutable PostgreSQL pricing versions.
          </p>
        </Card>
      </div>

      {/* Split-Panel Transcription Workspace Modal */}
      <TranscriptionDetailModal
        recordingId={activeRecordingId}
        onClose={() => setActiveRecordingId(null)}
        onUpdated={() => void reloadStudio()}
      />

      {/* Delete Recording Confirmation */}
      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
        title="Delete Uploaded Recording & Transcript?"
        description="This permanently removes the private audio file on disk and deletes its derived transcript segments."
        confirmLabel="Delete Permanently"
        tone="danger"
        isLoading={deleting}
      >
        <Input
          id="delete-recording-reason"
          label="Deletion Reason"
          value={deleteReason}
          onChange={(e) => setDeleteReason(e.target.value)}
          minLength={3}
          required
        />
      </ConfirmDialog>
    </div>
  )
}
