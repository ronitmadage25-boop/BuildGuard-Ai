import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  Building2,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  ExternalLink,
  LayoutDashboard,
  Play,
  RefreshCw,
  Scale,
  Search,
  ShieldAlert,
  SlidersHorizontal,
  Users,
} from 'lucide-react'

import {
  AnalysisVolumeTrendChart,
  EmployeeCallContextTable,
  HorizontalCountBarChart,
  ReviewStatusDonutChart,
} from '../components/AiIntelligenceCharts'
import {
  AiSystemStatusSection,
  ProcessingQueueSection,
} from '../components/AiIntelligenceSections'
import { CustomerInsightsSection } from '../components/CustomerInsightsSection'
import { TranscriptionDetailModal } from '../components/TranscriptionDetailModal'
import { Button } from '../components/ui/Button'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import { Select } from '../components/ui/FormControls'
import { Input } from '../components/ui/Input'
import { Modal } from '../components/ui/Modal'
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
  ANALYSIS_CATEGORY_META,
  ANALYSIS_PRIORITY_META,
  BUSINESS_CONVERSATION_STATUS_META,
  FINDING_REVIEW_STATUS_META,
  PRICE_FINDING_REVIEW_META,
  PRICE_OUTCOME_META,
  type BadgeTone,
  formatDateTime,
  formatDuration,
  formatINR,
} from '../lib/format'
import type {
  AiSystemStatusResponse,
  AnalysisCategory,
  CustomerInsightsResponse,
  CustomerItem,
  EmployeeItem,
  ProcessingQueueResponse,
  ProjectItem,
  UnifiedFindingItem,
  UnifiedIntelligenceOverviewResponse,
} from '../types/api'

type AiInsightsTab = 'overview' | 'risks' | 'pricing' | 'customers' | 'review'
type ModalTab = 'speaker' | 'segments' | 'paragraph' | 'analysis' | 'price' | 'pipeline'

const CONCERN_CATEGORY_LABEL_OVERRIDES: Record<string, string> = {
  UNAUTHORIZED_PERSONAL_PAYMENT: 'Personal Payment Requests',
  POTENTIAL_PRICE_DISCREPANCY: 'Potential Price Discrepancies',
  CONCEALMENT: 'Concealment',
  UNOFFICIAL_TRANSACTIONS: 'Unofficial Transactions',
  UNAUTHORIZED_COMMITMENTS: 'Unauthorized Commitments',
  POTENTIAL_PRICE_MANIPULATION: 'Off-Book Pricing Discussions',
}

function getReviewBadgeMeta(f: UnifiedFindingItem): {
  label: string
  tone: BadgeTone
} {
  if (f.is_informational_indicator && f.review_status === 'INFORMATIONAL') {
    return { label: 'Informational', tone: 'neutral' }
  }
  if (f.source_kind === 'PRICE_DISCREPANCY') {
    const m =
      PRICE_FINDING_REVIEW_META[
        f.review_status as keyof typeof PRICE_FINDING_REVIEW_META
      ]
    if (m) return m
  } else if (f.source_kind === 'ANALYSIS_CONCERN') {
    const m =
      FINDING_REVIEW_STATUS_META[
        f.review_status as keyof typeof FINDING_REVIEW_STATUS_META
      ]
    if (m) return m
  }
  return {
    label: f.review_status.replace(/_/g, ' '),
    tone: f.review_status === 'PENDING_REVIEW' ? 'warning' : 'neutral',
  }
}

function getConcernTitle(f: UnifiedFindingItem): string {
  if (f.source_kind === 'ANALYSIS_CONCERN') {
    return (
      ANALYSIS_CATEGORY_META[f.category as AnalysisCategory]?.label ||
      f.category.replace(/_/g, ' ')
    )
  }
  if (f.source_kind === 'PRICE_DISCREPANCY') {
    return (
      PRICE_OUTCOME_META[f.category as keyof typeof PRICE_OUTCOME_META]?.label ||
      f.category.replace(/_/g, ' ')
    )
  }
  if (f.source_kind === 'ADDITIONAL_PARTICIPANT') {
    return 'Additional Speaker Detected in Conversation'
  }
  return 'Conversation Audio or Transcript Quality Notice'
}

function getSpeakerLabel(f: UnifiedFindingItem): string | null {
  if (!f.speaker_label) return null
  if (f.verified_speaker_role === 'SALESPERSON') return 'Salesperson (Verified)'
  if (f.verified_speaker_role === 'CUSTOMER') return 'Customer (Verified)'
  if (f.verified_speaker_role) {
    return `${f.verified_speaker_role.replace(/_/g, ' ')} (Verified)`
  }
  return `${f.speaker_label.replace(/_/g, ' ')} (Unverified)`
}

export function AiInsightsPage() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()

  const [activeTab, setActiveTab] = useState<AiInsightsTab>(() => {
    const qp = searchParams.get('tab') as AiInsightsTab | null
    return qp && ['overview', 'risks', 'pricing', 'customers', 'review'].includes(qp)
      ? qp
      : 'overview'
  })

  // Shared pickers & filters
  const [employees, setEmployees] = useState<EmployeeItem[]>([])
  const [customers, setCustomers] = useState<CustomerItem[]>([])
  const [projects, setProjects] = useState<ProjectItem[]>([])

  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [employeeFilter, setEmployeeFilter] = useState('')
  const [customerFilter, setCustomerFilter] = useState('')
  const [projectFilter, setProjectFilter] = useState('')

  // Tab datasets
  const [overviewData, setOverviewData] =
    useState<UnifiedIntelligenceOverviewResponse | null>(null)
  const [attentionItems, setAttentionItems] = useState<UnifiedFindingItem[]>([])
  const [riskFindings, setRiskFindings] = useState<UnifiedFindingItem[]>([])
  const [priceFindings, setPriceFindings] = useState<UnifiedFindingItem[]>([])
  const [reviewFindings, setReviewFindings] = useState<UnifiedFindingItem[]>([])
  const [customerInsights, setCustomerInsights] =
    useState<CustomerInsightsResponse | null>(null)

  // Specific sub-filters
  const [riskSearch, setRiskSearch] = useState('')
  const [riskCategory, setRiskCategory] = useState('')
  const [riskPriority, setRiskPriority] = useState('')
  const [riskReviewStatus, setRiskReviewStatus] = useState('')

  const [priceSearch, setPriceSearch] = useState('')
  const [priceOutcome, setPriceOutcome] = useState('')
  const [priceReviewStatus, setPriceReviewStatus] = useState('')

  const [reviewFilterMode, setReviewFilterMode] = useState<
    'PENDING' | 'POLICY' | 'PRICE' | 'QUALITY' | 'COMPLETED'
  >('PENDING')
  const [reviewSearch, setReviewSearch] = useState('')

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Inline / modal finding review
  const [reviewingItem, setReviewingItem] = useState<UnifiedFindingItem | null>(null)
  const [decisionStatus, setDecisionStatus] = useState('')
  const [decisionNotes, setDecisionNotes] = useState('')
  const [savingDecision, setSavingDecision] = useState(false)
  const [decisionError, setDecisionError] = useState<string | null>(null)

  // Deep-link conversation viewer (for historical unlinked recordings only)
  const [modalRecordingId, setModalRecordingId] = useState<string | null>(() =>
    searchParams.get('recordingId'),
  )
  const [modalInitialTab, setModalInitialTab] = useState<ModalTab>('speaker')
  const [modalSeekSeconds, setModalSeekSeconds] = useState<number | null>(null)

  // Restricted Advanced Diagnostics & Recovery Modal
  const [advancedOpen, setAdvancedOpen] = useState(false)
  const [queueData, setQueueData] = useState<ProcessingQueueResponse | null>(null)
  const [sysStatus, setSysStatus] = useState<AiSystemStatusResponse | null>(null)
  const [loadingAdvanced, setLoadingAdvanced] = useState(false)

  useEffect(() => {
    void Promise.all([
      employeesApi.list().then(setEmployees).catch(() => undefined),
      customersApi
        .list({ page_size: 100 })
        .then((r) => setCustomers(r.items))
        .catch(() => undefined),
      projectsApi
        .list({ page_size: 100 })
        .then((r) => setProjects(r.items))
        .catch(() => undefined),
    ])
  }, [])

  const fetchOverviewBundle = useCallback(async () => {
    const commonDateFrom = dateFrom ? `${dateFrom}T00:00:00Z` : undefined
    const commonDateTo = dateTo ? `${dateTo}T23:59:59Z` : undefined
    return Promise.all([
      transcriptionApi.getIntelligenceOverview({
        date_from: commonDateFrom,
        date_to: commonDateTo,
        employee_id: employeeFilter || undefined,
        project_id: projectFilter || undefined,
      }),
      transcriptionApi.listUnifiedFindings({
        date_from: commonDateFrom,
        date_to: commonDateTo,
        employee_id: employeeFilter || undefined,
        project_id: projectFilter || undefined,
        review_status: 'PENDING_REVIEW',
        page: 1,
        page_size: 12,
      }),
      transcriptionApi.listUnifiedFindings({
        source_kind: 'ANALYSIS_CONCERN',
        date_from: commonDateFrom,
        date_to: commonDateTo,
        employee_id: employeeFilter || undefined,
        customer_id: customerFilter || undefined,
        project_id: projectFilter || undefined,
        category: riskCategory || undefined,
        priority: riskPriority || undefined,
        review_status: riskReviewStatus || undefined,
        search: riskSearch.trim() || undefined,
        page: 1,
        page_size: 50,
      }),
      transcriptionApi.listUnifiedFindings({
        source_kind: 'PRICE_DISCREPANCY',
        date_from: commonDateFrom,
        date_to: commonDateTo,
        employee_id: employeeFilter || undefined,
        project_id: projectFilter || undefined,
        category: priceOutcome || undefined,
        review_status: priceReviewStatus || undefined,
        search: priceSearch.trim() || undefined,
        page: 1,
        page_size: 50,
      }),
      transcriptionApi.listUnifiedFindings({
        date_from: commonDateFrom,
        date_to: commonDateTo,
        employee_id: employeeFilter || undefined,
        project_id: projectFilter || undefined,
        source_kind:
          reviewFilterMode === 'POLICY'
            ? 'ANALYSIS_CONCERN'
            : reviewFilterMode === 'PRICE'
              ? 'PRICE_DISCREPANCY'
              : undefined,
        review_status: reviewFilterMode === 'PENDING' ? 'PENDING_REVIEW' : undefined,
        search: reviewSearch.trim() || undefined,
        page: 1,
        page_size: 60,
      }),
      transcriptionApi.getCustomerInsights({
        date_from: commonDateFrom,
        date_to: commonDateTo,
        employee_id: employeeFilter || undefined,
        project_id: projectFilter || undefined,
      }),
    ])
  }, [
    dateFrom,
    dateTo,
    employeeFilter,
    customerFilter,
    projectFilter,
    riskCategory,
    riskPriority,
    riskReviewStatus,
    riskSearch,
    priceOutcome,
    priceReviewStatus,
    priceSearch,
    reviewFilterMode,
    reviewSearch,
  ])

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [ov, attn, risks, prices, reviews, cust] =
        await fetchOverviewBundle()
      setOverviewData(ov)
      setAttentionItems(
        attn.items.filter((i) => !i.is_informational_indicator).slice(0, 8),
      )
      setRiskFindings(risks.items)
      setPriceFindings(prices.items)
      setReviewFindings(reviews.items)
      setCustomerInsights(cust)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to load conversation insights.',
      )
    } finally {
      setLoading(false)
    }
  }, [fetchOverviewBundle])

  useEffect(() => {
    let active = true
    fetchOverviewBundle()
      .then(([ov, attn, risks, prices, reviews, cust]) => {
        if (!active) return
        setOverviewData(ov)
        setAttentionItems(
          attn.items.filter((i) => !i.is_informational_indicator).slice(0, 8),
        )
        setRiskFindings(risks.items)
        setPriceFindings(prices.items)
        setReviewFindings(reviews.items)
        setCustomerInsights(cust)
        setError(null)
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load conversation insights.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [fetchOverviewBundle])

  async function loadAdvancedDiagnostics() {
    setLoadingAdvanced(true)
    try {
      const [qRes, sysRes] = await Promise.all([
        transcriptionApi.getProcessingQueue(),
        transcriptionApi.getSystemStatus(),
      ])
      setQueueData(qRes)
      setSysStatus(sysRes)
    } catch {
      // Errors handled inside advanced modal sections
    } finally {
      setLoadingAdvanced(false)
    }
  }

  function switchTab(tab: AiInsightsTab) {
    setActiveTab(tab)
    const next = new URLSearchParams(searchParams)
    next.set('tab', tab)
    setSearchParams(next, { replace: true })
  }

  function openConversationOrPlay({
    recordingId,
    businessCallId,
    tab = 'speaker',
    seekSeconds = null,
  }: {
    recordingId: string
    businessCallId: string | null | undefined
    tab?: ModalTab
    seekSeconds?: number | null
  }) {
    if (businessCallId) {
      const params = new URLSearchParams({
        callId: businessCallId,
        recordingId,
        aiTab: tab,
      })
      if (seekSeconds !== null && seekSeconds !== undefined) {
        params.set('t', String(seekSeconds))
      }
      navigate(`/calls?${params.toString()}`)
      return
    }
    // Historical recording not linked to an employee BusinessCall
    setModalRecordingId(recordingId)
    setModalInitialTab(tab)
    setModalSeekSeconds(seekSeconds)
  }

  function openReviewDialog(f: UnifiedFindingItem) {
    setReviewingItem(f)
    setDecisionError(null)
    setDecisionNotes(f.admin_review_notes || '')
    if (f.review_status && f.review_status !== 'PENDING_REVIEW') {
      setDecisionStatus(f.review_status)
    } else {
      setDecisionStatus(
        f.source_kind === 'PRICE_DISCREPANCY'
          ? 'CONFIRMED_PRICE_DISCREPANCY'
          : 'CONFIRMED_POLICY_CONCERN',
      )
    }
  }

  async function handleSubmitDecision(e: FormEvent) {
    e.preventDefault()
    if (!reviewingItem) return
    const trimmedNotes = decisionNotes.trim()
    if (
      (decisionStatus === 'CONFIRMED_POLICY_CONCERN' ||
        decisionStatus === 'CONFIRMED_PRICE_DISCREPANCY' ||
        decisionStatus === 'AUTHORIZED_DIFFERENCE') &&
      trimmedNotes.length < 4
    ) {
      setDecisionError(
        'Please enter brief verification notes documenting your audio review before confirming.',
      )
      return
    }

    setSavingDecision(true)
    setDecisionError(null)
    try {
      if (reviewingItem.source_kind === 'PRICE_DISCREPANCY') {
        await transcriptionApi.reviewPriceFinding(
          reviewingItem.recording_id,
          reviewingItem.entity_id,
          {
            review_status: decisionStatus as
              | 'PENDING_REVIEW'
              | 'CONFIRMED_PRICE_DISCREPANCY'
              | 'AUTHORIZED_DIFFERENCE'
              | 'FALSE_POSITIVE'
              | 'INSUFFICIENT_EVIDENCE'
              | 'RESOLVED',
            admin_review_notes: trimmedNotes || undefined,
          },
        )
      } else {
        await transcriptionApi.reviewAnalysisFinding(
          reviewingItem.recording_id,
          reviewingItem.entity_id,
          {
            review_status: decisionStatus as
              | 'PENDING_REVIEW'
              | 'CONFIRMED_POLICY_CONCERN'
              | 'FALSE_POSITIVE'
              | 'INSUFFICIENT_EVIDENCE'
              | 'RESOLVED',
            admin_review_notes: trimmedNotes || undefined,
          },
        )
      }
      setReviewingItem(null)
      await loadAll()
    } catch (err) {
      setDecisionError(
        err instanceof ApiError
          ? err.message
          : 'Unable to save review decision.',
      )
    } finally {
      setSavingDecision(false)
    }
  }

  // Format concern distribution donut items strictly using business labels & excluding informational indicators
  const concernChartItems = useMemo(() => {
    const raw = overviewData?.findings_by_category ?? []
    return raw
      .filter((c) => c.key !== 'ADDITIONAL_SPEAKER_DETECTED' && c.count > 0)
      .map((c) => ({
        ...c,
        label:
          (c.key && CONCERN_CATEGORY_LABEL_OVERRIDES[c.key]) ||
          c.label,
      }))
  }, [overviewData])

  // Price comparison bar chart items (quoted vs approved discrepancies)
  const priceComparisonChartItems = useMemo(() => {
    return priceFindings
      .filter((p) => p.unexplained_difference_inr && Number(p.unexplained_difference_inr) !== 0)
      .slice(0, 6)
      .map((p) => ({
        key: p.finding_uid,
        label:
          (p.property_unit_label || p.project_name || 'Property').slice(0, 22),
        count: Math.abs(Math.round(Number(p.unexplained_difference_inr) / 100000)),
      }))
  }, [priceFindings])

  const filteredReviewItems = useMemo(() => {
    return reviewFindings.filter((item) => {
      if (reviewFilterMode === 'PENDING') {
        return !item.is_informational_indicator && item.review_status === 'PENDING_REVIEW'
      }
      if (reviewFilterMode === 'QUALITY') {
        return (
          item.source_kind === 'TRANSCRIPT_QUALITY' ||
          item.source_kind === 'ADDITIONAL_PARTICIPANT'
        )
      }
      if (reviewFilterMode === 'COMPLETED') {
        return !item.is_informational_indicator && item.review_status !== 'PENDING_REVIEW'
      }
      return true
    })
  }, [reviewFindings, reviewFilterMode])

  const tabs: {
    id: AiInsightsTab
    label: string
    icon: typeof LayoutDashboard
    badge?: number
  }[] = [
    { id: 'overview', label: 'Overview', icon: LayoutDashboard },
    {
      id: 'risks',
      label: 'Risk & Compliance',
      icon: ShieldAlert,
      badge: overviewData?.total_policy_concerns,
    },
    {
      id: 'pricing',
      label: 'Price Verification',
      icon: Scale,
      badge: overviewData?.price_discrepancy_count,
    },
    { id: 'customers', label: 'Customer Insights', icon: Users },
    {
      id: 'review',
      label: 'Review Center',
      icon: ClipboardCheck,
      badge: overviewData?.pending_reviews,
    },
  ]

  return (
    <div className="space-y-6">
      {/* Clean Executive Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-[#0F172A]">AI Insights</h1>
          <p className="mt-1 text-sm text-[#64748B]">
            Understand conversations. Protect your business.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            onClick={() => void loadAll()}
            disabled={loading}
          >
            Refresh
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            leftIcon={<SlidersHorizontal className="h-3.5 w-3.5" />}
            onClick={() => {
              setAdvancedOpen(true)
              void loadAdvancedDiagnostics()
            }}
          >
            Advanced Settings
          </Button>
        </div>
      </div>

      {/* 5-Tab Navigation Bar */}
      <div className="flex flex-wrap gap-1.5 rounded-xl border border-[#E2E8F0] bg-white p-1.5 shadow-2xs">
        {tabs.map((t) => {
          const Icon = t.icon
          const active = activeTab === t.id
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => switchTab(t.id)}
              className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition-all ${
                active
                  ? 'bg-[#0B1F3A] text-white shadow-xs'
                  : 'text-[#475569] hover:bg-[#F8FAFC] hover:text-[#0F172A]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span>{t.label}</span>
              {t.badge !== undefined && t.badge > 0 && (
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold tabular-nums ${
                    active ? 'bg-white/20 text-white' : 'bg-slate-100 text-[#0F172A]'
                  }`}
                >
                  {t.badge}
                </span>
              )}
            </button>
          )
        })}
      </div>

      {/* Global Scope Filters (Date, Employee, Project) */}
      <Card className="p-3.5">
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-5 items-end">
          <Input
            label="From Date"
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
          />
          <Input
            label="To Date"
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
          />
          <Select
            label="Salesperson"
            value={employeeFilter}
            onChange={(e) => setEmployeeFilter(e.target.value)}
          >
            <option value="">All Salespersons</option>
            {employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.full_name}
              </option>
            ))}
          </Select>
          <Select
            label="Project"
            value={projectFilter}
            onChange={(e) => setProjectFilter(e.target.value)}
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
            variant="ghost"
            size="sm"
            onClick={() => {
              setDateFrom('')
              setDateTo('')
              setEmployeeFilter('')
              setCustomerFilter('')
              setProjectFilter('')
            }}
          >
            Reset Filters
          </Button>
        </div>
      </Card>

      {error && (
        <AlertBanner
          tone="error"
          action={
            <Button size="sm" variant="outline" onClick={() => void loadAll()}>
              Retry
            </Button>
          }
        >
          {error}
        </AlertBanner>
      )}

      {/* TAB 1: OVERVIEW */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          {overviewData && (
            <AlertBanner tone="info" title="Human Verification Required">
              {overviewData.overview_disclaimer}
            </AlertBanner>
          )}

          {loading && !overviewData ? (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {[1, 2, 3, 4, 5, 6].map((k) => (
                <Skeleton key={k} className="h-28 w-full" />
              ))}
            </div>
          ) : (
            <StaggerSection className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <StaggerCard className="p-4">
                <div className="flex items-center justify-between text-xs font-semibold text-[#64748B]">
                  <span>Total Analyzed Conversations</span>
                  <CheckCircle2 className="h-4 w-4 text-[#2563EB]" />
                </div>
                <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
                  {overviewData?.analyzed_recordings ?? 0}
                </p>
                <p className="mt-1 text-[11px] text-[#64748B]">
                  Out of {overviewData?.total_authorized_recordings ?? 0} authorized recordings
                </p>
              </StaggerCard>

              <StaggerCard className="p-4">
                <div className="flex items-center justify-between text-xs font-semibold text-[#64748B]">
                  <span>No Concerns Detected</span>
                  <CheckCircle2 className="h-4 w-4 text-[#10B981]" />
                </div>
                <p className="mt-2 text-2xl font-bold text-emerald-700 tabular-nums">
                  {overviewData?.no_concerns_detected_conversations ?? 0}
                </p>
                <p className="mt-1 text-[11px] text-[#64748B]">
                  Completed conversations with zero flags or quality gaps
                </p>
              </StaggerCard>

              <StaggerCard className="p-4">
                <div className="flex items-center justify-between text-xs font-semibold text-[#64748B]">
                  <span>Conversations Requiring Review</span>
                  <AlertTriangle className="h-4 w-4 text-[#F59E0B]" />
                </div>
                <p className="mt-2 text-2xl font-bold text-amber-700 tabular-nums">
                  {overviewData?.conversations_requiring_review ?? 0}
                </p>
                <p className="mt-1 text-[11px] text-[#64748B]">
                  Conversations flagged for policy, price, or info check
                </p>
              </StaggerCard>

              <StaggerCard className="p-4">
                <div className="flex items-center justify-between text-xs font-semibold text-[#64748B]">
                  <span>Potential Price Discrepancies</span>
                  <Scale className="h-4 w-4 text-[#EF4444]" />
                </div>
                <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
                  {overviewData?.price_discrepancy_count ?? 0}
                </p>
                <p className="mt-1 text-[11px] text-[#64748B]">
                  {overviewData?.verified_price_discrepancies ?? 0} confirmed ·{' '}
                  {overviewData?.unverified_price_discrepancies ?? 0} pending check
                </p>
              </StaggerCard>

              <StaggerCard className="p-4">
                <div className="flex items-center justify-between text-xs font-semibold text-[#64748B]">
                  <span>Pending Administrator Reviews</span>
                  <ClipboardCheck className="h-4 w-4 text-[#F59E0B]" />
                </div>
                <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
                  {overviewData?.pending_reviews ?? 0}
                </p>
                <p className="mt-1 text-[11px] text-[#64748B]">
                  Individual findings awaiting decision ({overviewData?.high_priority_findings ?? 0} high priority)
                </p>
              </StaggerCard>

              <StaggerCard className="p-4">
                <div className="flex items-center justify-between text-xs font-semibold text-[#64748B]">
                  <span>Conversations Awaiting Analysis</span>
                  <Clock className="h-4 w-4 text-[#64748B]" />
                </div>
                <p className="mt-2 text-2xl font-bold text-[#0F172A] tabular-nums">
                  {(overviewData?.awaiting_analysis_recordings ?? 0) +
                    (overviewData?.currently_processing_recordings ?? 0)}
                </p>
                <p className="mt-1 text-[11px] text-[#64748B]">
                  {overviewData?.currently_processing_recordings ?? 0} analyzing now ·{' '}
                  {overviewData?.failed_pipeline_recordings ?? 0} need recovery
                </p>
              </StaggerCard>
            </StaggerSection>
          )}

          {/* Charts Row */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <Card className="lg:col-span-7 p-5 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-[#0F172A]">
                    Conversation Activity
                  </h3>
                  <p className="text-xs text-[#64748B]">
                    Analyzed conversations, review-flagged calls, and completed reviews over time.
                  </p>
                </div>
                <Activity className="h-4 w-4 text-[#2563EB]" />
              </div>
              <AnalysisVolumeTrendChart
                data={overviewData?.analysis_volume_series ?? []}
              />
            </Card>

            <Card className="lg:col-span-5 p-5 space-y-3">
              <div>
                <h3 className="text-sm font-bold text-[#0F172A]">
                  Concern Distribution
                </h3>
                <p className="text-xs text-[#64748B]">
                  Potential policy concerns and price discrepancies requiring human verification.
                </p>
              </div>
              <ReviewStatusDonutChart data={concernChartItems} />
            </Card>
          </div>

          {/* Requires Your Attention & Recent Conversation Insights */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <Card className="p-5 space-y-4">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-[#0F172A]">
                    Requires Your Attention
                  </h3>
                  <p className="text-xs text-[#64748B]">
                    Unresolved high-priority findings and items needing verification.
                  </p>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => switchTab('review')}
                >
                  Open Review Center
                </Button>
              </div>

              {attentionItems.length === 0 ? (
                <EmptyState
                  icon={<CheckCircle2 className="h-6 w-6 text-[#10B981]" />}
                  title="Nothing Urgent Pending"
                  description="All detected policy concerns and pricing checks have been reviewed or none were flagged."
                />
              ) : (
                <div className="space-y-2.5">
                  {attentionItems.map((item) => {
                    const revMeta = getReviewBadgeMeta(item)
                    const prioMeta = ANALYSIS_PRIORITY_META[item.review_priority]
                    return (
                      <div
                        key={item.finding_uid}
                        className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC]/70 p-3.5 space-y-2"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge tone={prioMeta.tone}>{prioMeta.label}</Badge>
                            <Badge tone={revMeta.tone}>{revMeta.label}</Badge>
                          </div>
                          <span className="text-[11px] text-[#64748B]">
                            {formatDateTime(item.recorded_at || item.created_at)}
                          </span>
                        </div>
                        <p className="text-xs font-bold text-[#0F172A]">
                          {getConcernTitle(item)}
                        </p>
                        <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-[#64748B]">
                          <span>
                            <strong>Salesperson:</strong> {item.employee_name || 'Unassigned'}
                          </span>
                          <span>
                            <strong>Customer:</strong> {item.customer_name || 'Unlinked'}
                          </span>
                          {(item.property_unit_label || item.project_name) && (
                            <span>
                              <strong>Property:</strong> {item.property_unit_label || item.project_name}
                            </span>
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          {item.start_seconds !== null && (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              leftIcon={<Play className="h-3 w-3" />}
                              onClick={() =>
                                openConversationOrPlay({
                                  recordingId: item.recording_id,
                                  businessCallId: item.business_call_id,
                                  tab:
                                    item.source_kind === 'PRICE_DISCREPANCY'
                                      ? 'price'
                                      : 'analysis',
                                  seekSeconds: item.start_seconds,
                                })
                              }
                            >
                              Play Evidence ({formatDuration(item.start_seconds)})
                            </Button>
                          )}
                          <Button
                            type="button"
                            size="sm"
                            variant="primary"
                            leftIcon={<ExternalLink className="h-3 w-3" />}
                            onClick={() =>
                              openConversationOrPlay({
                                recordingId: item.recording_id,
                                businessCallId: item.business_call_id,
                                tab:
                                  item.source_kind === 'PRICE_DISCREPANCY'
                                    ? 'price'
                                    : 'analysis',
                              })
                            }
                          >
                            View Conversation
                          </Button>
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-4">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-[#0F172A]">
                    Recent Conversation Insights
                  </h3>
                  <p className="text-xs text-[#64748B]">
                    Open full recordings and transcripts inside Calls &amp; Recordings.
                  </p>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => navigate('/calls')}
                >
                  All Calls
                </Button>
              </div>

              {(overviewData?.recent_conversation_insights ?? []).length === 0 ? (
                <EmptyState
                  icon={<Clock className="h-6 w-6 text-[#64748B]" />}
                  title="No Conversations Available Yet"
                  description="Authorized business call recordings will appear here once uploaded and summarized."
                />
              ) : (
                <div className="space-y-2.5">
                  {(overviewData?.recent_conversation_insights ?? []).map((conv) => {
                    const stMeta = BUSINESS_CONVERSATION_STATUS_META[
                      conv.business_status
                    ] ?? { label: conv.business_status.replace(/_/g, ' '), tone: 'neutral' }
                    return (
                      <div
                        key={conv.recording_id}
                        className="rounded-xl border border-[#E2E8F0] bg-white p-3.5 space-y-2"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="space-y-0.5">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-xs font-bold text-[#0F172A]">
                                {conv.customer_name || conv.title}
                              </span>
                              <Badge tone={stMeta.tone}>{stMeta.label}</Badge>
                              {conv.is_simulated_call && (
                                <Badge tone="warning">Simulated</Badge>
                              )}
                              {conv.source_type === 'MANUAL_UPLOAD' && (
                                <Badge tone="neutral">Historical Upload</Badge>
                              )}
                            </div>
                            <p className="text-[11px] text-[#64748B]">
                              Salesperson: {conv.employee_name || 'Unassigned'} · Duration:{' '}
                              {formatDuration(conv.duration_seconds)} ·{' '}
                              {formatDateTime(conv.recorded_at)}
                            </p>
                          </div>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            leftIcon={<ExternalLink className="h-3 w-3" />}
                            onClick={() =>
                              openConversationOrPlay({
                                recordingId: conv.recording_id,
                                businessCallId: conv.business_call_id,
                                tab: 'speaker',
                              })
                            }
                          >
                            View Conversation
                          </Button>
                        </div>

                        {conv.short_summary && (
                          <p className="text-xs text-[#334155] line-clamp-2">
                            {conv.short_summary}
                          </p>
                        )}
                      </div>
                    )
                  })}
                </div>
              )}
            </Card>
          </div>

          <Card className="p-5 space-y-3">
            <h3 className="text-sm font-bold text-[#0F172A]">
              Employee Call &amp; Review Volume Context
            </h3>
            <EmployeeCallContextTable
              rows={overviewData?.employee_context_counts ?? []}
            />
          </Card>
        </div>
      )}

      {/* TAB 2: RISK & COMPLIANCE */}
      {activeTab === 'risks' && (
        <div className="space-y-5">
          <AlertBanner tone="info" title="Human Verification Standard">
            Potential concerns highlight spoken statements for administrator verification against original audio. Flagged items are not determinations of employee misconduct.
          </AlertBanner>

          <Card className="p-4">
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-5 items-end">
              <div className="lg:col-span-2">
                <label className="mb-1 block text-xs font-semibold text-[#334155]">
                  Search
                </label>
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-[#94A3B8]" />
                  <input
                    type="text"
                    value={riskSearch}
                    onChange={(e) => setRiskSearch(e.target.value)}
                    placeholder="Search quote, customer, or salesperson..."
                    className="w-full rounded-lg border border-[#E2E8F0] bg-white py-2 pl-8 pr-3 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                  />
                </div>
              </div>
              <Select
                label="Customer"
                value={customerFilter}
                onChange={(e) => setCustomerFilter(e.target.value)}
              >
                <option value="">All Customers</option>
                {customers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.full_name}
                  </option>
                ))}
              </Select>
              <Select
                label="Category"
                value={riskCategory}
                onChange={(e) => setRiskCategory(e.target.value)}
              >
                <option value="">All Categories</option>
                <option value="UNAUTHORIZED_PERSONAL_PAYMENT">
                  Unauthorized Personal Payment
                </option>
                <option value="CONCEALMENT">Concealment / Withholding Info</option>
                <option value="UNOFFICIAL_TRANSACTIONS">
                  Unofficial / Cash Transactions
                </option>
                <option value="POTENTIAL_PRICE_MANIPULATION">
                  Price Manipulation Discussion
                </option>
                <option value="UNAUTHORIZED_COMMITMENTS">
                  Unauthorized Commitments
                </option>
              </Select>
              <div className="grid grid-cols-2 gap-2">
                <Select
                  label="Priority"
                  value={riskPriority}
                  onChange={(e) => setRiskPriority(e.target.value)}
                >
                  <option value="">All</option>
                  <option value="HIGH">High</option>
                  <option value="MEDIUM">Medium</option>
                  <option value="LOW">Low</option>
                </Select>
                <Select
                  label="Status"
                  value={riskReviewStatus}
                  onChange={(e) => setRiskReviewStatus(e.target.value)}
                >
                  <option value="">All</option>
                  <option value="PENDING_REVIEW">Pending Review</option>
                  <option value="CONFIRMED_POLICY_CONCERN">Confirmed Concern</option>
                  <option value="FALSE_POSITIVE">False Positive</option>
                  <option value="INSUFFICIENT_EVIDENCE">Insufficient Evidence</option>
                  <option value="RESOLVED">Resolved</option>
                </Select>
              </div>
            </div>
          </Card>

          {loading ? (
            <div className="space-y-3">
              {[1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-36 w-full" />
              ))}
            </div>
          ) : riskFindings.length === 0 ? (
            <Card className="p-8">
              <EmptyState
                icon={<ShieldAlert className="h-6 w-6 text-[#10B981]" />}
                title="No Policy Concerns Match Your Filters"
                description="No potential policy or compliance concerns are recorded for the selected criteria."
              />
            </Card>
          ) : (
            <div className="space-y-3">
              {riskFindings.map((f) => {
                const prioMeta = ANALYSIS_PRIORITY_META[f.review_priority]
                const revMeta = getReviewBadgeMeta(f)
                const spkLabel = getSpeakerLabel(f)
                return (
                  <Card key={f.finding_uid} className="p-4 space-y-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge tone={prioMeta.tone}>{prioMeta.label}</Badge>
                          <Badge tone={revMeta.tone}>{revMeta.label}</Badge>
                          {f.start_seconds !== null && (
                            <Badge tone="neutral">
                              Timestamp {formatDuration(f.start_seconds)}
                            </Badge>
                          )}
                        </div>
                        <h3 className="text-sm font-bold text-[#0F172A]">
                          {getConcernTitle(f)}
                        </h3>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5">
                        {f.start_seconds !== null && (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            leftIcon={<Play className="h-3 w-3" />}
                            onClick={() =>
                              openConversationOrPlay({
                                recordingId: f.recording_id,
                                businessCallId: f.business_call_id,
                                tab: 'analysis',
                                seekSeconds: f.start_seconds,
                              })
                            }
                          >
                            Play Evidence
                          </Button>
                        )}
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => openReviewDialog(f)}
                        >
                          Review Finding
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="primary"
                          leftIcon={<ExternalLink className="h-3 w-3" />}
                          onClick={() =>
                            openConversationOrPlay({
                              recordingId: f.recording_id,
                              businessCallId: f.business_call_id,
                              tab: 'analysis',
                            })
                          }
                        >
                          View Conversation
                        </Button>
                      </div>
                    </div>

                    {f.exact_quote && (
                      <blockquote className="rounded-lg border-l-4 border-[#2563EB] bg-[#F8FAFC] px-3 py-2 text-xs italic text-[#0F172A]">
                        &ldquo;{f.exact_quote}&rdquo;
                      </blockquote>
                    )}

                    <div className="grid gap-2 text-xs text-[#334155]">
                      <p>
                        <strong className="text-[#0F172A]">Why it requires review:</strong>{' '}
                        {f.explanation}
                      </p>
                      {f.surrounding_context && (
                        <p className="text-[#64748B]">
                          <strong className="text-[#475569]">Conversation context:</strong>{' '}
                          {f.surrounding_context}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[#64748B]">
                      <span>
                        <strong>Salesperson:</strong> {f.employee_name || 'Unassigned'}
                      </span>
                      <span>
                        <strong>Customer:</strong> {f.customer_name || 'Unlinked'}
                      </span>
                      {spkLabel && (
                        <span>
                          <strong>Speaker:</strong> {spkLabel}
                        </span>
                      )}
                      <span>
                        <strong>Date:</strong> {formatDateTime(f.recorded_at || f.created_at)}
                      </span>
                    </div>

                    {f.admin_review_notes && (
                      <p className="rounded-lg border border-emerald-200 bg-emerald-50/50 px-3 py-1.5 text-[11px] text-[#334155]">
                        <strong>Administrator Review Notes:</strong> {f.admin_review_notes}
                      </p>
                    )}
                  </Card>
                )
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB 3: PRICE VERIFICATION */}
      {activeTab === 'pricing' && (
        <div className="space-y-5">
          <AlertBanner tone="info" title="Approved Pricing Ledger Verification">
            Quoted amounts from analyzed calls are compared against historical company-approved unit pricing. Customer budgets are never compared as salesperson quotations, and potential variances are not confirmed losses until verified by an administrator.
          </AlertBanner>

          <Card className="p-4">
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3 items-end">
              <div>
                <label className="mb-1 block text-xs font-semibold text-[#334155]">
                  Search
                </label>
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-[#94A3B8]" />
                  <input
                    type="text"
                    value={priceSearch}
                    onChange={(e) => setPriceSearch(e.target.value)}
                    placeholder="Search property, unit, or customer..."
                    className="w-full rounded-lg border border-[#E2E8F0] bg-white py-2 pl-8 pr-3 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                  />
                </div>
              </div>
              <Select
                label="Verification Outcome"
                value={priceOutcome}
                onChange={(e) => setPriceOutcome(e.target.value)}
              >
                <option value="">All Verification Outcomes</option>
                <option value="POTENTIAL_OVERQUOTE">Potential Over-Quotation</option>
                <option value="POTENTIAL_UNAUTHORIZED_DISCOUNT">
                  Potential Unauthorized Discount
                </option>
                <option value="UNVERIFIED_ADDITIONAL_CHARGE">
                  Unverified Additional Charges
                </option>
                <option value="AMBIGUOUS_PROPERTY">Ambiguous Property Match</option>
                <option value="HISTORICAL_PRICE_UNAVAILABLE">
                  Historical Price Unavailable
                </option>
                <option value="INSUFFICIENT_PRICE_EVIDENCE">
                  Unclear Monetary Evidence
                </option>
                <option value="PRICE_MATCHED">Price Matched Approved Rate</option>
              </Select>
              <Select
                label="Review Status"
                value={priceReviewStatus}
                onChange={(e) => setPriceReviewStatus(e.target.value)}
              >
                <option value="">All Review Statuses</option>
                <option value="PENDING_REVIEW">Pending Review</option>
                <option value="CONFIRMED_PRICE_DISCREPANCY">
                  Confirmed Discrepancy
                </option>
                <option value="AUTHORIZED_DIFFERENCE">
                  Authorized Price Difference
                </option>
                <option value="FALSE_POSITIVE">False Positive</option>
                <option value="INSUFFICIENT_EVIDENCE">Insufficient Evidence</option>
                <option value="RESOLVED">Resolved</option>
              </Select>
            </div>
          </Card>

          {priceComparisonChartItems.length > 0 && (
            <Card className="p-5 space-y-2">
              <h3 className="text-sm font-bold text-[#0F172A]">
                Unexplained Price Differences by Property (₹ Lakhs)
              </h3>
              <p className="text-xs text-[#64748B]">
                Absolute difference between comparable quoted figures and approved property totals pending or confirmed by review.
              </p>
              <HorizontalCountBarChart
                data={priceComparisonChartItems}
                barColor="#EF4444"
                emptyText="No quantified price differences found."
              />
            </Card>
          )}

          {loading ? (
            <div className="space-y-3">
              {[1, 2].map((k) => (
                <Skeleton key={k} className="h-44 w-full" />
              ))}
            </div>
          ) : priceFindings.length === 0 ? (
            <Card className="p-8">
              <EmptyState
                icon={<Scale className="h-6 w-6 text-[#10B981]" />}
                title="No Price Verification Items Found"
                description="Property price comparisons appear automatically once conversations mentioning property pricing are analyzed."
              />
            </Card>
          ) : (
            <div className="space-y-3">
              {priceFindings.map((pf) => {
                const outcomeMeta =
                  PRICE_OUTCOME_META[
                    pf.category as keyof typeof PRICE_OUTCOME_META
                  ] ?? { label: pf.category.replace(/_/g, ' '), tone: 'warning' }
                const revMeta = getReviewBadgeMeta(pf)
                const diffNum = pf.unexplained_difference_inr
                  ? Number(pf.unexplained_difference_inr)
                  : null
                return (
                  <Card key={pf.finding_uid} className="p-4 space-y-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge tone={outcomeMeta.tone}>{outcomeMeta.label}</Badge>
                          <Badge tone={revMeta.tone}>{revMeta.label}</Badge>
                          {pf.variance_percentage && (
                            <Badge
                              tone={
                                diffNum && diffNum !== 0 ? 'error' : 'neutral'
                              }
                            >
                              {Number(pf.variance_percentage) > 0 ? '+' : ''}
                              {pf.variance_percentage}% Variance
                            </Badge>
                          )}
                        </div>
                        <h3 className="mt-1 text-sm font-bold text-[#0F172A]">
                          {pf.property_unit_label ||
                            pf.project_name ||
                            'Property Confirmation Required'}
                        </h3>
                        <p className="text-xs text-[#64748B]">
                          {pf.project_name ? `Project: ${pf.project_name} · ` : ''}
                          Customer: {pf.customer_name || 'Unlinked'} · Salesperson:{' '}
                          {pf.employee_name || 'Unassigned'}
                        </p>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5">
                        {pf.project_id && (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            leftIcon={<Building2 className="h-3 w-3" />}
                            onClick={() => navigate(`/projects/${pf.project_id}`)}
                          >
                            View Property
                          </Button>
                        )}
                        {pf.start_seconds !== null && (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            leftIcon={<Play className="h-3 w-3" />}
                            onClick={() =>
                              openConversationOrPlay({
                                recordingId: pf.recording_id,
                                businessCallId: pf.business_call_id,
                                tab: 'price',
                                seekSeconds: pf.start_seconds,
                              })
                            }
                          >
                            Play Evidence
                          </Button>
                        )}
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => openReviewDialog(pf)}
                        >
                          Review Finding
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="primary"
                          leftIcon={<ExternalLink className="h-3 w-3" />}
                          onClick={() =>
                            openConversationOrPlay({
                              recordingId: pf.recording_id,
                              businessCallId: pf.business_call_id,
                              tab: 'price',
                            })
                          }
                        >
                          View Conversation
                        </Button>
                      </div>
                    </div>

                    {/* Ledger Price Breakdown */}
                    <div className="grid grid-cols-2 gap-2.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs sm:grid-cols-5">
                      <div>
                        <span className="text-[11px] text-[#64748B]">
                          Approved Base Price
                        </span>
                        <p className="mt-0.5 font-semibold text-[#0F172A] tabular-nums">
                          {pf.approved_base_price_inr
                            ? formatINR(pf.approved_base_price_inr)
                            : pf.expected_amount_inr
                              ? formatINR(pf.expected_amount_inr)
                              : '—'}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] text-[#64748B]">
                          Verified Charges &amp; Taxes
                        </span>
                        <p className="mt-0.5 font-semibold text-[#0F172A] tabular-nums">
                          {formatINR(
                            (Number(pf.verified_charges_inr || 0) +
                              Number(pf.verified_taxes_inr || 0)) ||
                              0,
                          )}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] text-[#64748B]">
                          Authorized Discounts
                        </span>
                        <p className="mt-0.5 font-semibold text-[#0F172A] tabular-nums">
                          {pf.authorized_discount_inr
                            ? formatINR(pf.authorized_discount_inr)
                            : '₹0'}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] text-[#64748B]">
                          Comparable Quoted Price
                        </span>
                        <p className="mt-0.5 font-bold text-[#0F172A] tabular-nums">
                          {pf.quoted_amount_inr
                            ? formatINR(pf.quoted_amount_inr)
                            : 'Unclear'}
                        </p>
                      </div>
                      <div>
                        <span className="text-[11px] text-[#64748B]">
                          Unexplained Difference
                        </span>
                        <p
                          className={`mt-0.5 font-bold tabular-nums ${
                            diffNum && diffNum !== 0
                              ? 'text-rose-700'
                              : 'text-emerald-700'
                          }`}
                        >
                          {pf.unexplained_difference_inr
                            ? formatINR(pf.unexplained_difference_inr)
                            : '—'}
                        </p>
                      </div>
                    </div>

                    {pf.exact_quote && (
                      <blockquote className="rounded-lg border-l-4 border-[#2563EB] bg-white px-3 py-1.5 text-xs italic text-[#334155]">
                        &ldquo;{pf.exact_quote}&rdquo;
                      </blockquote>
                    )}

                    <p className="text-xs text-[#334155]">{pf.explanation}</p>
                    {pf.pricing_effective_at && (
                      <p className="text-[11px] text-[#64748B]">
                        Compared using historical approved pricing effective{' '}
                        {formatDateTime(pf.pricing_effective_at)}
                      </p>
                    )}
                  </Card>
                )
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB 4: CUSTOMER INSIGHTS */}
      {activeTab === 'customers' && (
        <CustomerInsightsSection
          data={customerInsights}
          loading={loading}
          onViewConversation={({ recordingId, businessCallId }) =>
            openConversationOrPlay({
              recordingId,
              businessCallId,
              tab: 'speaker',
            })
          }
        />
      )}

      {/* TAB 5: REVIEW CENTER */}
      {activeTab === 'review' && (
        <div className="space-y-4">
          <Card className="p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5">
                {(
                  [
                    { id: 'PENDING', label: 'Pending Review' },
                    { id: 'POLICY', label: 'Policy Concerns' },
                    { id: 'PRICE', label: 'Price Verifications' },
                    { id: 'QUALITY', label: 'Quality & Extra Voices' },
                    { id: 'COMPLETED', label: 'Completed Decisions' },
                  ] as const
                ).map((chip) => (
                  <button
                    key={chip.id}
                    type="button"
                    onClick={() => setReviewFilterMode(chip.id)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-all ${
                      reviewFilterMode === chip.id
                        ? 'bg-[#2563EB] text-white'
                        : 'bg-[#F1F5F9] text-[#475569] hover:text-[#0F172A]'
                    }`}
                  >
                    {chip.label}
                  </button>
                ))}
              </div>
              <div className="relative w-full sm:w-64">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-[#94A3B8]" />
                <input
                  type="text"
                  value={reviewSearch}
                  onChange={(e) => setReviewSearch(e.target.value)}
                  placeholder="Search reviews..."
                  className="w-full rounded-lg border border-[#E2E8F0] bg-white py-2 pl-8 pr-3 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                />
              </div>
            </div>
          </Card>

          {loading ? (
            <div className="space-y-3">
              {[1, 2, 3].map((k) => (
                <Skeleton key={k} className="h-32 w-full" />
              ))}
            </div>
          ) : filteredReviewItems.length === 0 ? (
            <Card className="p-8">
              <EmptyState
                icon={<CheckCircle2 className="h-6 w-6 text-[#10B981]" />}
                title="Review Queue Clear"
                description="No pending or matching findings remain under this filter."
              />
            </Card>
          ) : (
            <div className="space-y-3">
              {filteredReviewItems.map((item) => {
                const revMeta = getReviewBadgeMeta(item)
                const prioMeta = ANALYSIS_PRIORITY_META[item.review_priority]
                return (
                  <Card key={item.finding_uid} className="p-4 space-y-2.5">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {item.is_informational_indicator ? (
                          <Badge tone="neutral">Informational Notice</Badge>
                        ) : (
                          <Badge tone={prioMeta.tone}>{prioMeta.label}</Badge>
                        )}
                        <span className="text-sm font-bold text-[#0F172A]">
                          {getConcernTitle(item)}
                        </span>
                        <Badge tone={revMeta.tone}>{revMeta.label}</Badge>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {item.start_seconds !== null && (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            leftIcon={<Play className="h-3 w-3" />}
                            onClick={() =>
                              openConversationOrPlay({
                                recordingId: item.recording_id,
                                businessCallId: item.business_call_id,
                                tab:
                                  item.source_kind === 'PRICE_DISCREPANCY'
                                    ? 'price'
                                    : item.source_kind === 'ANALYSIS_CONCERN'
                                      ? 'analysis'
                                      : 'speaker',
                                seekSeconds: item.start_seconds,
                              })
                            }
                          >
                            Play {formatDuration(item.start_seconds)}
                          </Button>
                        )}
                        {!item.is_informational_indicator && (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => openReviewDialog(item)}
                          >
                            Record Decision
                          </Button>
                        )}
                        <Button
                          type="button"
                          size="sm"
                          variant="primary"
                          leftIcon={<ExternalLink className="h-3 w-3" />}
                          onClick={() =>
                            openConversationOrPlay({
                              recordingId: item.recording_id,
                              businessCallId: item.business_call_id,
                              tab:
                                item.source_kind === 'PRICE_DISCREPANCY'
                                  ? 'price'
                                  : item.source_kind === 'ANALYSIS_CONCERN'
                                    ? 'analysis'
                                    : 'speaker',
                            })
                          }
                        >
                          View Conversation
                        </Button>
                      </div>
                    </div>

                    {item.exact_quote && (
                      <blockquote className="rounded-lg border-l-4 border-[#2563EB] bg-[#F8FAFC] px-3 py-1.5 text-xs italic text-[#0F172A]">
                        &ldquo;{item.exact_quote}&rdquo;
                      </blockquote>
                    )}

                    <p className="text-xs text-[#334155]">{item.explanation}</p>

                    <div className="flex flex-wrap gap-3 text-[11px] text-[#64748B]">
                      <span>
                        <strong>Customer:</strong> {item.customer_name || 'Unlinked'}
                      </span>
                      <span>
                        <strong>Salesperson:</strong> {item.employee_name || 'Unassigned'}
                      </span>
                      {item.property_unit_label && (
                        <span>
                          <strong>Property:</strong> {item.property_unit_label}
                        </span>
                      )}
                      {item.reviewed_at && (
                        <span>
                          <strong>Reviewed:</strong> {formatDateTime(item.reviewed_at)}
                        </span>
                      )}
                    </div>

                    {item.admin_review_notes && (
                      <p className="rounded-lg border border-emerald-200 bg-emerald-50/50 px-3 py-1.5 text-[11px] text-[#334155]">
                        <strong>Decision Notes:</strong> {item.admin_review_notes}
                      </p>
                    )}
                  </Card>
                )
              })}
            </div>
          )}
        </div>
      )}

      {/* Finding Review Modal */}
      <Modal
        open={reviewingItem !== null}
        onClose={() => setReviewingItem(null)}
        title={
          reviewingItem
            ? `Review Decision · ${getConcernTitle(reviewingItem)}`
            : 'Review Finding'
        }
        description="Document verified findings after listening to original conversation audio."
      >
        {reviewingItem && (
          <form onSubmit={(e) => void handleSubmitDecision(e)} className="space-y-4">
            {decisionError && <AlertBanner tone="error">{decisionError}</AlertBanner>}
            {reviewingItem.exact_quote && (
              <blockquote className="rounded-lg border-l-4 border-[#2563EB] bg-[#F8FAFC] px-3 py-2 text-xs italic text-[#0F172A]">
                &ldquo;{reviewingItem.exact_quote}&rdquo;
              </blockquote>
            )}
            <Select
              label="Administrator Decision"
              value={decisionStatus}
              onChange={(e) => setDecisionStatus(e.target.value)}
            >
              {reviewingItem.source_kind === 'PRICE_DISCREPANCY' ? (
                <>
                  <option value="CONFIRMED_PRICE_DISCREPANCY">
                    Confirmed Price Discrepancy
                  </option>
                  <option value="AUTHORIZED_DIFFERENCE">
                    Authorized Price Difference
                  </option>
                  <option value="FALSE_POSITIVE">False Positive</option>
                  <option value="INSUFFICIENT_EVIDENCE">Insufficient Evidence</option>
                  <option value="RESOLVED">Resolved</option>
                  <option value="PENDING_REVIEW">Pending Review</option>
                </>
              ) : (
                <>
                  <option value="CONFIRMED_POLICY_CONCERN">Confirmed Concern</option>
                  <option value="FALSE_POSITIVE">False Positive</option>
                  <option value="INSUFFICIENT_EVIDENCE">Insufficient Evidence</option>
                  <option value="RESOLVED">Resolved</option>
                  <option value="PENDING_REVIEW">Pending Review</option>
                </>
              )}
            </Select>
            <div>
              <label className="mb-1 block text-xs font-semibold text-[#334155]">
                Verification Notes
              </label>
              <textarea
                rows={3}
                value={decisionNotes}
                onChange={(e) => setDecisionNotes(e.target.value)}
                placeholder="Summarize what was heard on the recording and any follow-up taken..."
                className="w-full rounded-lg border border-[#CBD5E1] px-3 py-2 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setReviewingItem(null)}
              >
                Cancel
              </Button>
              <Button type="submit" isLoading={savingDecision}>
                Save Decision
              </Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Historical Unlinked Conversation Modal */}
      <TranscriptionDetailModal
        recordingId={modalRecordingId}
        initialTab={modalInitialTab}
        initialSeekSeconds={modalSeekSeconds}
        onClose={() => {
          setModalRecordingId(null)
          setModalSeekSeconds(null)
          if (searchParams.has('recordingId')) {
            const next = new URLSearchParams(searchParams)
            next.delete('recordingId')
            setSearchParams(next, { replace: true })
          }
        }}
        onUpdated={() => void loadAll()}
      />

      {/* Restricted Technical Diagnostics & Recovery Modal */}
      <Modal
        open={advancedOpen}
        onClose={() => setAdvancedOpen(false)}
        title="Advanced System Diagnostics & Recovery"
        description="Restricted operational controls for retrying interrupted analyses and automation preferences."
      >
        <div className="max-h-[75vh] space-y-5 overflow-y-auto pr-1">
          {loadingAdvanced ? (
            <Skeleton className="h-40 w-full" />
          ) : (
            <>
              <ProcessingQueueSection
                queue={queueData}
                onOpenRecording={(recId, t) => {
                  setAdvancedOpen(false)
                  setModalRecordingId(recId)
                  setModalInitialTab(t || 'pipeline')
                }}
                onReload={() => void loadAdvancedDiagnostics()}
              />
              <AiSystemStatusSection
                statusData={sysStatus}
                onReload={() => void loadAdvancedDiagnostics()}
              />
            </>
          )}
        </div>
      </Modal>
    </div>
  )
}
