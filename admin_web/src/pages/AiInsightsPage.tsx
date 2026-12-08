import { useCallback, useEffect, useState, type DragEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Activity,
  BarChart3,
  ClipboardCheck,
  Cpu,
  ExternalLink,
  FileAudio,
  Library,
  Play,
  RefreshCw,
  RotateCw,
  Scale,
  Search,
  Server,
  ShieldAlert,
  Sparkles,
  Trash2,
  UploadCloud,
} from 'lucide-react'

import {
  AnalysisVolumeTrendChart,
  EmployeeCallContextTable,
  HorizontalCountBarChart,
  ReviewStatusDonutChart,
  StageDurationBarChart,
} from '../components/AiIntelligenceCharts'
import {
  AiSystemStatusSection,
  ProcessingQueueSection,
  UnifiedReviewSection,
} from '../components/AiIntelligenceSections'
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
  projectsApi,
  transcriptionApi,
} from '../lib/api'
import {
  ANALYSIS_PRIORITY_META,
  PIPELINE_STATUS_META,
  PRICE_OUTCOME_META,
  TRANSCRIPTION_JOB_STATUS_META,
  formatBytes,
  formatDateTime,
  formatDuration,
  formatLanguageLabel,
} from '../lib/format'
import type {
  AiSystemStatusResponse,
  AudioRecordingItem,
  AudioRecordingSourceType,
  CustomerItem,
  EmployeeItem,
  ProcessingQueueResponse,
  ProjectItem,
  TranscriptionOverviewResponse,
  UnifiedFindingItem,
  UnifiedIntelligenceOverviewResponse,
} from '../types/api'

type AiCenterTab =
  | 'overview'
  | 'library'
  | 'queue'
  | 'risks'
  | 'pricing'
  | 'review'
  | 'status'

type ModalViewTab =
  | 'speaker'
  | 'segments'
  | 'paragraph'
  | 'analysis'
  | 'price'
  | 'pipeline'

const ACCEPTED_AUDIO_EXTENSIONS =
  '.mp3,.wav,.m4a,.aac,.ogg,.oga,.opus,.flac,.webm,audio/*'

export function AiInsightsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [activeTab, setActiveTab] = useState<AiCenterTab>(() => {
    const qp = searchParams.get('tab') as AiCenterTab | null
    return qp &&
      ['overview', 'library', 'queue', 'risks', 'pricing', 'review', 'status'].includes(qp)
      ? qp
      : 'overview'
  })

  // Shared context pickers
  const [customers, setCustomers] = useState<CustomerItem[]>([])
  const [employees, setEmployees] = useState<EmployeeItem[]>([])
  const [projects, setProjects] = useState<ProjectItem[]>([])

  // Unified AI Overview + Filters (Tab 1)
  const [intelOverview, setIntelOverview] =
    useState<UnifiedIntelligenceOverviewResponse | null>(null)
  const [overviewDateFrom, setOverviewDateFrom] = useState('')
  const [overviewDateTo, setOverviewDateTo] = useState('')
  const [overviewEmployeeId, setOverviewEmployeeId] = useState('')
  const [overviewProjectId, setOverviewProjectId] = useState('')

  // Existing Transcription Studio / Library State (Tab 2)
  const [overview, setOverview] = useState<TranscriptionOverviewResponse | null>(null)
  const [recordings, setRecordings] = useState<AudioRecordingItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const pageSize = 15

  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [jobStatusFilter, setJobStatusFilter] = useState('')
  const [languageFilter, setLanguageFilter] = useState('')
  const [sourceFilter, setSourceFilter] = useState<AudioRecordingSourceType | ''>('')

  // Processing Queue (Tab 3)
  const [queueData, setQueueData] = useState<ProcessingQueueResponse | null>(null)

  // Findings / Discrepancies / Review Center (Tabs 4, 5, 6)
  const [findings, setFindings] = useState<UnifiedFindingItem[]>([])
  const [findingsTotal, setFindingsTotal] = useState(0)
  const [findingsPage, setFindingsPage] = useState(1)
  const [findingsLoading, setFindingsLoading] = useState(false)
  const [findingFilters, setFindingFilters] = useState({
    source_kind: '',
    priority: '',
    review_status: '',
    employee_id: '',
    search: '',
  })

  // System Status (Tab 7)
  const [systemStatus, setSystemStatus] = useState<AiSystemStatusResponse | null>(null)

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
  const [runCompletePipelineOnUpload, setRunCompletePipelineOnUpload] = useState(true)
  const [consentConfirmed, setConsentConfirmed] = useState(false)

  const [uploading, setUploading] = useState(false)
  const [uploadPercent, setUploadPercent] = useState(0)
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null)

  // Modal & row actions
  const [activeRecordingId, setActiveRecordingId] = useState<string | null>(() =>
    searchParams.get('recording'),
  )
  const [modalInitialTab, setModalInitialTab] = useState<ModalViewTab | undefined>(() => {
    const t = searchParams.get('modalTab') || searchParams.get('tab')
    if (t === 'verification') return 'price'
    if (t === 'analysis') return 'analysis'
    if (t === 'pipeline') return 'pipeline'
    return undefined
  })
  const [modalSeekSeconds, setModalSeekSeconds] = useState<number | null>(null)

  const [startingPipelineRecId, setStartingPipelineRecId] = useState<string | null>(null)
  const [retryingJobId, setRetryingJobId] = useState<string | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<AudioRecordingItem | null>(null)
  const [deleteReason, setDeleteReason] = useState('Administrator manual deletion')
  const [deleting, setDeleting] = useState(false)

  // Derive deep-linked recording cleanly without triggering effect-time setState
  const queryRecordingId = searchParams.get('recording')
  const effectiveRecordingId = activeRecordingId ?? queryRecordingId
  const queryModalTab = searchParams.get('tab')
  const effectiveModalTab: ModalViewTab | undefined =
    modalInitialTab ??
    (queryModalTab === 'verification'
      ? 'price'
      : queryModalTab === 'analysis'
        ? 'analysis'
        : queryModalTab === 'transcript'
          ? 'speaker'
          : undefined)

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(search.trim())
      setPage(1)
    }, 300)
    return () => window.clearTimeout(timer)
  }, [search])

  // Attribution pickers
  useEffect(() => {
    let active = true
    Promise.all([
      customersApi.list({ page: 1, page_size: 100 }),
      employeesApi.list(),
      projectsApi.list({ page: 1, page_size: 100 }),
    ])
      .then(([custRes, empRes, projRes]) => {
        if (!active) return
        setCustomers(custRes.items)
        setEmployees(empRes)
        setProjects(projRes.items)
      })
      .catch(() => {
        // Optional pickers degrade gracefully
      })
    return () => {
      active = false
    }
  }, [])

  const loadIntelligenceOverview = useCallback(async () => {
    try {
      const ov = await transcriptionApi.getIntelligenceOverview({
        date_from: overviewDateFrom ? new Date(overviewDateFrom).toISOString() : undefined,
        date_to: overviewDateTo ? new Date(`${overviewDateTo}T23:59:59`).toISOString() : undefined,
        employee_id: overviewEmployeeId || undefined,
        project_id: overviewProjectId || undefined,
      })
      setIntelOverview(ov)
    } catch {
      // Handled via studio loader if needed
    }
  }, [overviewDateFrom, overviewDateTo, overviewEmployeeId, overviewProjectId])

  const fetchStudioData = useCallback(async () => {
    const [ovRes, listRes, qRes] = await Promise.all([
      transcriptionApi.getOverview(),
      transcriptionApi.listRecordings({
        search: debouncedSearch || undefined,
        job_status: jobStatusFilter || undefined,
        language: languageFilter || undefined,
        source_type: sourceFilter || undefined,
        page,
        page_size: pageSize,
      }),
      transcriptionApi.getProcessingQueue(),
    ])
    return { ovRes, listRes, qRes }
  }, [debouncedSearch, jobStatusFilter, languageFilter, sourceFilter, page])

  const loadFindings = useCallback(async () => {
    if (activeTab !== 'risks' && activeTab !== 'pricing' && activeTab !== 'review') {
      return
    }
    setFindingsLoading(true)
    try {
      const fixedKind =
        activeTab === 'risks'
          ? 'ANALYSIS_CONCERN'
          : activeTab === 'pricing'
            ? 'PRICE_DISCREPANCY'
            : findingFilters.source_kind || undefined
      const res = await transcriptionApi.listUnifiedFindings({
        source_kind: fixedKind,
        priority: findingFilters.priority || undefined,
        review_status: findingFilters.review_status || undefined,
        employee_id: findingFilters.employee_id || undefined,
        search: findingFilters.search.trim() || undefined,
        page: findingsPage,
        page_size: 25,
      })
      setFindings(res.items)
      setFindingsTotal(res.total)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load unified findings.')
    } finally {
      setFindingsLoading(false)
    }
  }, [activeTab, findingFilters, findingsPage])

  const loadSystemStatus = useCallback(async () => {
    try {
      const st = await transcriptionApi.getSystemStatus()
      setSystemStatus(st)
    } catch {
      // Ignore transient status failures
    }
  }, [])

  const reloadAll = useCallback(async () => {
    setLoading(true)
    try {
      const [{ ovRes, listRes, qRes }] = await Promise.all([
        fetchStudioData(),
        loadIntelligenceOverview(),
        loadFindings(),
        activeTab === 'status' ? loadSystemStatus() : Promise.resolve(),
      ])
      setOverview(ovRes)
      setRecordings(listRes.items)
      setTotal(listRes.total)
      setQueueData(qRes)
      setError(null)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to load AI Intelligence Center data.',
      )
    } finally {
      setLoading(false)
    }
  }, [fetchStudioData, loadIntelligenceOverview, loadFindings, loadSystemStatus, activeTab])

  useEffect(() => {
    let active = true
    Promise.all([
      fetchStudioData(),
      transcriptionApi
        .getIntelligenceOverview({
          date_from: overviewDateFrom ? new Date(overviewDateFrom).toISOString() : undefined,
          date_to: overviewDateTo ? new Date(`${overviewDateTo}T23:59:59`).toISOString() : undefined,
          employee_id: overviewEmployeeId || undefined,
          project_id: overviewProjectId || undefined,
        })
        .catch(() => null),
      activeTab === 'risks' || activeTab === 'pricing' || activeTab === 'review'
        ? transcriptionApi
            .listUnifiedFindings({
              source_kind:
                activeTab === 'risks'
                  ? 'ANALYSIS_CONCERN'
                  : activeTab === 'pricing'
                    ? 'PRICE_DISCREPANCY'
                    : findingFilters.source_kind || undefined,
              priority: findingFilters.priority || undefined,
              review_status: findingFilters.review_status || undefined,
              employee_id: findingFilters.employee_id || undefined,
              search: findingFilters.search.trim() || undefined,
              page: findingsPage,
              page_size: 25,
            })
            .catch(() => null)
        : Promise.resolve(null),
      activeTab === 'status'
        ? transcriptionApi.getSystemStatus().catch(() => null)
        : Promise.resolve(null),
    ])
      .then(([{ ovRes, listRes, qRes }, intelRes, findRes, sysRes]) => {
        if (!active) return
        setOverview(ovRes)
        setRecordings(listRes.items)
        setTotal(listRes.total)
        setQueueData(qRes)
        if (intelRes) setIntelOverview(intelRes)
        if (findRes) {
          setFindings(findRes.items)
          setFindingsTotal(findRes.total)
        }
        if (sysRes) setSystemStatus(sysRes)
        setError(null)
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load AI Intelligence Center data.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [
    fetchStudioData,
    overviewDateFrom,
    overviewDateTo,
    overviewEmployeeId,
    overviewProjectId,
    activeTab,
    findingFilters,
    findingsPage,
  ])

  const hasActiveQueueItems =
    (queueData?.active_runs.length ?? 0) > 0 ||
    (overview?.queued_jobs ?? 0) > 0 ||
    (overview?.processing_jobs ?? 0) > 0 ||
    (overview?.diarization_active_jobs ?? 0) > 0 ||
    (overview?.analysis_active_jobs ?? 0) > 0 ||
    recordings.some(
      (r) =>
        r.pipeline_status === 'QUEUED' ||
        r.pipeline_status === 'PROCESSING' ||
        r.latest_job?.status === 'QUEUED' ||
        r.latest_job?.status === 'PROCESSING' ||
        r.diarization_status === 'QUEUED' ||
        r.diarization_status === 'PROCESSING' ||
        r.analysis_status === 'QUEUED' ||
        r.analysis_status === 'PROCESSING',
    )

  useEffect(() => {
    if (!hasActiveQueueItems) return
    const timer = window.setInterval(async () => {
      try {
        const [{ ovRes, listRes, qRes }] = await Promise.all([
          fetchStudioData(),
          loadIntelligenceOverview(),
        ])
        setOverview(ovRes)
        setRecordings(listRes.items)
        setTotal(listRes.total)
        setQueueData(qRes)
      } catch {
        // Silent background refresh
      }
    }, 3000)
    return () => window.clearInterval(timer)
  }, [hasActiveQueueItems, fetchStudioData, loadIntelligenceOverview])

  function switchTab(next: AiCenterTab) {
    setActiveTab(next)
    setFindingsPage(1)
    setSearchParams((prev) => {
      const p = new URLSearchParams(prev)
      p.set('tab', next)
      p.delete('recording')
      return p
    })
  }

  function openRecordingWorkspace(
    id: string,
    tab?: ModalViewTab,
    seekSec?: number | null,
  ) {
    setModalInitialTab(tab)
    setModalSeekSeconds(seekSec ?? null)
    setActiveRecordingId(id)
  }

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
          runCompletePipeline: runCompletePipelineOnUpload,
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
        runCompletePipelineOnUpload
          ? `"${created.title}" uploaded cleanly and queued for complete 8-stage automated AI analysis.`
          : startTranscription
            ? `"${created.title}" uploaded cleanly and queued for local Faster-Whisper transcription.`
            : `"${created.title}" stored securely in private company storage.`,
      )

      await reloadAll()
      openRecordingWorkspace(created.id, runCompletePipelineOnUpload ? 'pipeline' : undefined)
    } catch (err) {
      setUploadError(
        err instanceof ApiError ? err.message : 'Failed uploading recording audio.',
      )
    } finally {
      setUploading(false)
    }
  }

  async function handleRunCompletePipelineRow(recId: string) {
    setStartingPipelineRecId(recId)
    setError(null)
    try {
      await transcriptionApi.runCompletePipeline(recId, {
        requested_language: 'auto',
        force_recompute: false,
      })
      await reloadAll()
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Could not start complete AI pipeline.',
      )
    } finally {
      setStartingPipelineRecId(null)
    }
  }

  async function handleRetryRow(jobId: string) {
    setRetryingJobId(jobId)
    setError(null)
    try {
      await transcriptionApi.retryJob(jobId)
      await reloadAll()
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
      await reloadAll()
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

  const tabs: Array<{
    id: AiCenterTab
    label: string
    icon: typeof BarChart3
    countBadge?: number
  }> = [
    { id: 'overview', label: 'AI Overview', icon: BarChart3 },
    { id: 'library', label: 'Recording Library', icon: Library, countBadge: total },
    {
      id: 'queue',
      label: 'Processing Queue',
      icon: Activity,
      countBadge: queueData?.active_runs.length ?? 0,
    },
    {
      id: 'risks',
      label: 'Risk Findings',
      icon: ShieldAlert,
      countBadge: intelOverview?.total_policy_concerns,
    },
    {
      id: 'pricing',
      label: 'Price Discrepancies',
      icon: Scale,
      countBadge: intelOverview?.price_discrepancy_count,
    },
    {
      id: 'review',
      label: 'Review Center',
      icon: ClipboardCheck,
      countBadge: intelOverview?.pending_reviews,
    },
    { id: 'status', label: 'AI System Status', icon: Server },
  ]

  return (
    <div className="space-y-6">
      {/* Executive Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold text-[#0F172A]">
              Unified AI Intelligence Center
            </h1>
            <Badge tone="primary">Phase 6.5 · Automated Open-Source AI Platform</Badge>
          </div>
          <p className="mt-1 text-sm text-[#64748B]">
            End-to-end local Whisper transcription, Pyannote diarization, Qwen3 risk review, database price audits, and unified administrator reports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {overview && (
            <Badge tone={overview.ai_transcription_enabled ? 'navy' : 'error'}>
              <Cpu className="h-3 w-3" />
              {overview.whisper_model} · {overview.analysis_model}
            </Badge>
          )}
          <Button
            type="button"
            variant="outline"
            size="sm"
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            onClick={() => void reloadAll()}
            disabled={loading}
          >
            Refresh All
          </Button>
        </div>
      </div>

      {/* 7-Section Navigation Strip */}
      <div className="flex flex-wrap gap-1.5 rounded-xl border border-[#E2E8F0] bg-white p-1.5 shadow-2xs">
        {tabs.map((t) => {
          const Icon = t.icon
          const active = activeTab === t.id
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => switchTab(t.id)}
              className={`inline-flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold transition-all ${
                active
                  ? 'bg-[#0B1F3A] text-white shadow-xs'
                  : 'text-[#475569] hover:bg-[#F8FAFC] hover:text-[#0F172A]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span>{t.label}</span>
              {t.countBadge !== undefined && t.countBadge > 0 && (
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold tabular-nums ${
                    active ? 'bg-white/20 text-white' : 'bg-slate-100 text-[#0F172A]'
                  }`}
                >
                  {t.countBadge}
                </span>
              )}
            </button>
          )
        })}
      </div>

      {error && <AlertBanner tone="error">{error}</AlertBanner>}

      {/* ============================================================
          TAB 1: AI OVERVIEW & POSTGRESQL ANALYTICS
      ============================================================ */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          <Card className="p-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5 items-end">
              <Input
                id="ov-date-from"
                label="From Date"
                type="date"
                value={overviewDateFrom}
                onChange={(e) => setOverviewDateFrom(e.target.value)}
              />
              <Input
                id="ov-date-to"
                label="To Date"
                type="date"
                value={overviewDateTo}
                onChange={(e) => setOverviewDateTo(e.target.value)}
              />
              <Select
                id="ov-employee"
                label="Salesperson Filter"
                value={overviewEmployeeId}
                onChange={(e) => setOverviewEmployeeId(e.target.value)}
              >
                <option value="">All Employees</option>
                {employees.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.full_name}
                  </option>
                ))}
              </Select>
              <Select
                id="ov-project"
                label="Project Filter"
                value={overviewProjectId}
                onChange={(e) => setOverviewProjectId(e.target.value)}
              >
                <option value="">All Projects</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </Select>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setOverviewDateFrom('')
                  setOverviewDateTo('')
                  setOverviewEmployeeId('')
                  setOverviewProjectId('')
                }}
              >
                Reset Filters
              </Button>
            </div>
          </Card>

          {intelOverview ? (
            <>
              {/* Recording Counts */}
              <div>
                <h2 className="mb-2 text-xs font-bold uppercase tracking-wider text-[#64748B]">
                  Authorized Recording Pipeline Metrics
                </h2>
                <StaggerSection className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
                  {[
                    ['Authorized Recordings', intelOverview.total_authorized_recordings, 'text-[#0F172A]'],
                    ['Analyzed Recordings', intelOverview.analyzed_recordings, 'text-[#2563EB]'],
                    ['Processing Now', intelOverview.currently_processing_recordings, 'text-[#F59E0B]'],
                    ['Completed Reports', intelOverview.completed_ai_reports, 'text-[#10B981]'],
                    ['Needs Admin Input', intelOverview.needs_admin_input_recordings, 'text-amber-700'],
                    ['Failed Pipelines', intelOverview.failed_pipeline_recordings, 'text-[#EF4444]'],
                    ['Quality Warnings', intelOverview.quality_warning_recordings, 'text-[#475569]'],
                  ].map(([lbl, val, cls]) => (
                    <StaggerCard key={String(lbl)}>
                      <Card className="p-3.5">
                        <span className="text-[11px] font-medium text-[#64748B]">{lbl}</span>
                        <p className={`mt-1 text-2xl font-bold tabular-nums ${cls}`}>{val}</p>
                      </Card>
                    </StaggerCard>
                  ))}
                </StaggerSection>
              </div>

              {/* Distinct Finding & Discrepancy Counts */}
              <div>
                <h2 className="mb-2 text-xs font-bold uppercase tracking-wider text-[#64748B]">
                  Compliance Finding &amp; Price Verification Counts (Human Review Required)
                </h2>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
                  {[
                    ['Policy Concerns', intelOverview.total_policy_concerns, 'text-[#0F172A]'],
                    ['High Priority', intelOverview.high_priority_findings, 'text-[#EF4444]'],
                    ['Pending Review', intelOverview.pending_reviews, 'text-amber-700'],
                    ['Confirmed Concerns', intelOverview.confirmed_policy_concerns, 'text-rose-700'],
                    ['False Positives', intelOverview.false_positive_findings, 'text-[#64748B]'],
                    ['Resolved', intelOverview.resolved_findings, 'text-[#10B981]'],
                    ['Price Discrepancies', intelOverview.price_discrepancy_count, 'text-[#2563EB]'],
                    ['Verified Price Flags', intelOverview.verified_price_discrepancies, 'text-rose-700'],
                  ].map(([lbl, val, cls]) => (
                    <Card key={String(lbl)} className="p-3.5">
                      <span className="text-[11px] font-medium text-[#64748B]">{lbl}</span>
                      <p className={`mt-1 text-xl font-bold tabular-nums ${cls}`}>{val}</p>
                    </Card>
                  ))}
                </div>
              </div>

              <AlertBanner tone="info">{intelOverview.overview_disclaimer}</AlertBanner>

              {/* Charts Grid */}
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                <Card className="p-5 space-y-3">
                  <h3 className="text-sm font-bold text-[#0F172A]">
                    Recording Analysis &amp; Flag Trends Over Time
                  </h3>
                  <AnalysisVolumeTrendChart data={intelOverview.analysis_volume_series} />
                </Card>

                <Card className="p-5 space-y-3">
                  <h3 className="text-sm font-bold text-[#0F172A]">
                    Potential Policy Findings by Category
                  </h3>
                  <HorizontalCountBarChart
                    data={intelOverview.findings_by_category}
                    barColor="#2563EB"
                    emptyText="No contextual policy findings recorded in this date window."
                  />
                </Card>

                <Card className="p-5 space-y-3">
                  <h3 className="text-sm font-bold text-[#0F172A]">
                    Review Status Distribution
                  </h3>
                  <ReviewStatusDonutChart data={intelOverview.review_status_distribution} />
                </Card>

                <Card className="p-5 space-y-3">
                  <h3 className="text-sm font-bold text-[#0F172A]">
                    Average Processing Duration by AI Stage (Seconds)
                  </h3>
                  <StageDurationBarChart data={intelOverview.avg_duration_by_stage} />
                </Card>

                <Card className="p-5 space-y-3">
                  <h3 className="text-sm font-bold text-[#0F172A]">
                    Confirmed vs Dismissed Findings &amp; Quality Breakdown
                  </h3>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div>
                      <p className="text-[11px] font-semibold text-[#64748B] mb-1">
                        Human Review Outcomes
                      </p>
                      <HorizontalCountBarChart
                        data={intelOverview.confirmed_vs_dismissed}
                        barColor="#10B981"
                      />
                    </div>
                    <div>
                      <p className="text-[11px] font-semibold text-[#64748B] mb-1">
                        Recording Quality Warnings
                      </p>
                      <HorizontalCountBarChart
                        data={intelOverview.quality_issues_breakdown}
                        barColor="#F59E0B"
                        emptyText="Zero transcript quality issues detected."
                      />
                    </div>
                  </div>
                </Card>

                <Card className="p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-bold text-[#0F172A]">
                      Employee Recorded-Call Context (Factual Counts)
                    </h3>
                    <Badge tone="neutral">
                      Jobs: {intelOverview.completed_stage_jobs} done · {intelOverview.failed_stage_jobs} failed
                    </Badge>
                  </div>
                  <EmployeeCallContextTable rows={intelOverview.employee_context_counts} />
                </Card>
              </div>
            </>
          ) : (
            <Skeleton className="h-44 w-full" />
          )}
        </div>
      )}

      {/* ============================================================
          TAB 2: RECORDING LIBRARY & AUTHORIZED AUDIO UPLOAD
      ============================================================ */}
      {activeTab === 'library' && (
        <div className="space-y-6">
          <Card className="p-6">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-[#0F172A]">
                  Upload Authorized Audio Recording
                </h2>
                <p className="text-xs text-[#64748B]">
                  Supports MP3, WAV, M4A, AAC, OGG, FLAC, and WebM up to 100 MB (60 minutes max).
                </p>
              </div>
              <Badge tone="warning">Consent Required · Private Storage</Badge>
            </div>

            <form onSubmit={handleUploadSubmit} className="grid gap-6 lg:grid-cols-12">
              <div className="space-y-3 lg:col-span-5">
                <div
                  onDragOver={(e) => {
                    e.preventDefault()
                    setDragActive(true)
                  }}
                  onDragLeave={() => setDragActive(false)}
                  onDrop={handleDrop}
                  className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition-all ${
                    dragActive
                      ? 'border-[#2563EB] bg-blue-50/70'
                      : selectedFile
                        ? 'border-emerald-300 bg-emerald-50/40'
                        : 'border-[#CBD5E1] bg-[#F8FAFC] hover:border-[#2563EB]'
                  }`}
                >
                  <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-white shadow-2xs text-[#2563EB]">
                    <UploadCloud className="h-6 w-6" />
                  </div>
                  {selectedFile ? (
                    <>
                      <p className="text-sm font-semibold text-[#0F172A] break-all">
                        {selectedFile.name}
                      </p>
                      <p className="mt-1 text-xs text-[#64748B]">
                        {formatBytes(selectedFile.size)}
                      </p>
                      <button
                        type="button"
                        onClick={() => handleSelectFile(null)}
                        className="mt-2 text-xs font-semibold text-[#EF4444] hover:underline"
                      >
                        Remove file
                      </button>
                    </>
                  ) : (
                    <>
                      <p className="text-sm font-semibold text-[#0F172A]">
                        Drag and drop audio file here
                      </p>
                      <p className="mt-1 text-xs text-[#64748B]">
                        Hindi, Marathi, English, or mixed Hinglish
                      </p>
                    </>
                  )}

                  <label className="mt-4 inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-2 text-xs font-semibold text-[#0F172A] shadow-2xs hover:bg-[#F8FAFC]">
                    <FileAudio className="h-3.5 w-3.5 text-[#2563EB]" />
                    <span>Browse Audio File</span>
                    <input
                      type="file"
                      accept={ACCEPTED_AUDIO_EXTENSIONS}
                      className="sr-only"
                      onChange={(e) => handleSelectFile(e.target.files?.[0] ?? null)}
                    />
                  </label>
                </div>

                {uploading && (
                  <div className="space-y-1.5 rounded-xl border border-blue-200 bg-blue-50/60 p-3">
                    <div className="flex items-center justify-between text-xs font-semibold text-[#1D4ED8]">
                      <span>Uploading private audio...</span>
                      <span>{uploadPercent}%</span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-blue-100">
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

                  <label className="flex items-center gap-2.5 text-xs font-medium text-[#0F172A] cursor-pointer">
                    <input
                      type="checkbox"
                      checked={runCompletePipelineOnUpload}
                      onChange={(e) => setRunCompletePipelineOnUpload(e.target.checked)}
                      className="h-4 w-4 rounded border-[#CBD5E1] text-[#2563EB] focus:ring-[#2563EB]"
                    />
                    <span>
                      <strong>Run Complete AI Analysis</strong> automatically (Transcription → Speakers → Quality → Qwen3 Risk → Price Check → Report)
                    </span>
                  </label>

                  {!runCompletePipelineOnUpload && (
                    <label className="flex items-center gap-2.5 text-xs text-[#475569] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={startTranscription}
                        onChange={(e) => setStartTranscription(e.target.checked)}
                        className="h-4 w-4 rounded border-[#CBD5E1] text-[#2563EB]"
                      />
                      <span>Queue Transcription only right after upload</span>
                    </label>
                  )}
                </div>

                <div className="flex justify-end">
                  <Button
                    type="submit"
                    variant="primary"
                    isLoading={uploading}
                    leftIcon={<Sparkles className="h-4 w-4" />}
                  >
                    {runCompletePipelineOnUpload
                      ? 'Upload & Run Complete AI Analysis'
                      : startTranscription
                        ? 'Upload & Start Transcription'
                        : 'Upload Audio Only'}
                  </Button>
                </div>
              </div>
            </form>
          </Card>

          <Card className="overflow-hidden">
            <div className="border-b border-[#E2E8F0] p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-[#0F172A]">Recording Library</h2>
                  <p className="text-xs text-[#64748B]">
                    Trigger end-to-end AI analysis or open any recording workspace to inspect audio, transcripts, speakers, risks, price checks, and reports.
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
                    className="w-full rounded-lg border border-[#E2E8F0] bg-white py-2 pl-9 pr-3 text-sm text-[#0F172A]"
                  />
                </div>

                <select
                  aria-label="Filter by transcription status"
                  value={jobStatusFilter}
                  onChange={(e) => {
                    setJobStatusFilter(e.target.value)
                    setPage(1)
                  }}
                  className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm text-[#0F172A]"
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
                  className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm text-[#0F172A]"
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
                  className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm text-[#0F172A]"
                >
                  <option value="">All Sources</option>
                  <option value="MANUAL_UPLOAD">Manual Upload</option>
                  <option value="EXOTEL_RECORDING">Exotel Recording</option>
                  <option value="AUTHORIZED_DEVICE_RECORDING">Authorized Device</option>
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
                  description="Upload a Hindi, Marathi, or English audio recording above to run private local analysis."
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
                        <th className="px-4 py-3">Pipeline &amp; Transcript</th>
                        <th className="px-4 py-3">Speakers &amp; Risk</th>
                        <th className="px-4 py-3">Uploaded</th>
                        <th className="px-5 py-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E2E8F0]">
                      {recordings.map((rec) => {
                        const jobState = rec.latest_job?.status ?? 'UNPROCESSED'
                        const badge = TRANSCRIPTION_JOB_STATUS_META[jobState]
                        const pMeta = rec.pipeline_status
                          ? PIPELINE_STATUS_META[rec.pipeline_status]
                          : PIPELINE_STATUS_META.NOT_STARTED
                        return (
                          <tr key={rec.id} className="hover:bg-[#F8FAFC]/80 transition-colors">
                            <td className="px-5 py-3.5 max-w-[240px]">
                              <button
                                type="button"
                                onClick={() => openRecordingWorkspace(rec.id)}
                                className="text-left group"
                              >
                                <p className="font-semibold text-[#0F172A] group-hover:text-[#2563EB] truncate">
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
                              <p className="text-[#64748B]">{formatBytes(rec.size_bytes)}</p>
                            </td>

                            <td className="px-4 py-3.5 text-xs space-y-1">
                              <div className="flex flex-wrap items-center gap-1">
                                <Badge tone={pMeta.tone}>{pMeta.label}</Badge>
                                {rec.pipeline_status && rec.pipeline_status !== 'NOT_STARTED' && (
                                  <span className="text-[11px] text-[#64748B]">
                                    {rec.pipeline_completed_stages ?? 0}/{rec.pipeline_total_stages ?? 8}
                                  </span>
                                )}
                              </div>
                              <div className="flex items-center gap-1.5">
                                <Badge tone={badge.tone}>{badge.label}</Badge>
                                {rec.detected_language && (
                                  <Badge tone="primary">{rec.detected_language.toUpperCase()}</Badge>
                                )}
                              </div>
                            </td>

                            <td className="px-4 py-3.5 text-xs space-y-1">
                              {rec.diarization_status === 'COMPLETED' && (
                                <Badge tone={rec.possible_additional_speaker ? 'warning' : 'success'}>
                                  {rec.detected_speaker_count ?? 0} Spk
                                </Badge>
                              )}
                              {rec.analysis_status === 'COMPLETED' && rec.analysis_priority && (
                                <Badge tone={ANALYSIS_PRIORITY_META[rec.analysis_priority].tone}>
                                  {ANALYSIS_PRIORITY_META[rec.analysis_priority].label}
                                </Badge>
                              )}
                              {rec.price_verification_outcome && (
                                <Badge tone={PRICE_OUTCOME_META[rec.price_verification_outcome].tone}>
                                  {PRICE_OUTCOME_META[rec.price_verification_outcome].label}
                                </Badge>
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
                                  variant="primary"
                                  isLoading={startingPipelineRecId === rec.id}
                                  disabled={
                                    rec.pipeline_status === 'QUEUED' ||
                                    rec.pipeline_status === 'PROCESSING'
                                  }
                                  leftIcon={<Play className="h-3.5 w-3.5" />}
                                  onClick={() => void handleRunCompletePipelineRow(rec.id)}
                                >
                                  Run Complete AI
                                </Button>

                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  leftIcon={<ExternalLink className="h-3.5 w-3.5" />}
                                  onClick={() => openRecordingWorkspace(rec.id)}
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

                                {(rec.source_type === 'MANUAL_UPLOAD' ||
                                  rec.source_type === 'AUTHORIZED_DEVICE_RECORDING') && (
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="ghost"
                                    aria-label={`Delete ${rec.title}`}
                                    disabled={
                                      rec.latest_job?.status === 'PROCESSING' ||
                                      rec.latest_analysis_job?.status === 'PROCESSING' ||
                                      rec.diarization_status === 'PROCESSING' ||
                                      rec.pipeline_status === 'PROCESSING'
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
        </div>
      )}

      {/* ============================================================
          TAB 3: PROCESSING QUEUE
      ============================================================ */}
      {activeTab === 'queue' && (
        <ProcessingQueueSection
          queue={queueData}
          onOpenRecording={(id, t) => openRecordingWorkspace(id, t)}
          onReload={() => void reloadAll()}
        />
      )}

      {/* ============================================================
          TABS 4, 5, 6: RISK FINDINGS, PRICE DISCREPANCIES & REVIEW CENTER
      ============================================================ */}
      {(activeTab === 'risks' || activeTab === 'pricing' || activeTab === 'review') && (
        <UnifiedReviewSection
          mode={activeTab}
          findings={findings}
          total={findingsTotal}
          page={findingsPage}
          employees={employees}
          loading={findingsLoading}
          filters={findingFilters}
          onFiltersChange={(next) => {
            setFindingFilters(next)
            setFindingsPage(1)
          }}
          onPageChange={(p) => setFindingsPage(p)}
          onOpenRecording={(id, t, sec) => openRecordingWorkspace(id, t, sec)}
          onReload={() => void reloadAll()}
        />
      )}

      {/* ============================================================
          TAB 7: AI SYSTEM STATUS & DIAGNOSTICS
      ============================================================ */}
      {activeTab === 'status' && (
        <AiSystemStatusSection
          statusData={systemStatus}
          onReload={() => void loadSystemStatus()}
        />
      )}

      {/* Unified Recording Workspace Modal */}
      <TranscriptionDetailModal
        recordingId={effectiveRecordingId}
        initialTab={effectiveModalTab}
        initialSeekSeconds={modalSeekSeconds}
        onClose={() => {
          setActiveRecordingId(null)
          setModalInitialTab(undefined)
          setModalSeekSeconds(null)
          if (searchParams.get('recording')) {
            setSearchParams((prev) => {
              const p = new URLSearchParams(prev)
              p.delete('recording')
              return p
            })
          }
        }}
        onUpdated={() => void reloadAll()}
      />

      {/* Delete Recording Confirmation */}
      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
        title="Delete Uploaded Recording & Derived AI Results?"
        description="This permanently removes the private audio file on disk and cleans up derived transcripts, speakers, analysis findings, price verification records, reports, and notifications."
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
