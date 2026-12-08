import { useMemo, useState } from 'react'
import { motion } from 'motion/react'
import {
  AlertTriangle,
  Building2,
  Calendar,
  CheckCircle2,
  Edit3,
  ExternalLink,
  History,
  IndianRupee,
  Play,
  RefreshCw,
  Scale,
  ShieldAlert,
  Sparkles,
} from 'lucide-react'

import { Button } from './ui/Button'
import { AlertBanner } from './ui/Feedback'
import { Badge } from './ui/Primitives'
import { ApiError, transcriptionApi } from '../lib/api'
import {
  ANALYSIS_CATEGORY_META,
  MONETARY_CLASSIFICATION_LABELS,
  PRICE_FINDING_REVIEW_META,
  PRICE_OUTCOME_META,
  PROPERTY_MATCH_STATUS_META,
  SPEAKER_ROLE_META,
  formatDateTime,
  formatDuration,
  formatINR,
  toNumber,
} from '../lib/format'
import type {
  ExtractedMonetaryStatementItem,
  PriceFindingReviewStatus,
  PriceVerificationFindingItem,
  RecordingPriceVerificationWorkspaceResponse,
} from '../types/api'

export function PriceVerificationPanel({
  recordingId,
  workspace,
  onSeekAndPlay,
  onOpenInventory,
  onWorkspaceChanged,
}: {
  recordingId: string
  workspace: RecordingPriceVerificationWorkspaceResponse | null
  onSeekAndPlay: (seconds: number) => void
  onOpenInventory: () => void
  onWorkspaceChanged: () => void
}) {
  const [runningVerify, setRunningVerify] = useState(false)
  const [confirmingUnitId, setConfirmingUnitId] = useState('')
  const [confirmingMatch, setConfirmingMatch] = useState(false)

  // Inline statement correction state
  const [editingStmtId, setEditingStmtId] = useState<string | null>(null)
  const [stmtAmountDraft, setStmtAmountDraft] = useState('')
  const [stmtClassDraft, setStmtClassDraft] = useState('SALESPERSON_QUOTED_PRICE')
  const [stmtExcludeDraft, setStmtExcludeDraft] = useState(false)
  const [stmtNotesDraft, setStmtNotesDraft] = useState('')
  const [savingStmt, setSavingStmt] = useState(false)

  // Admin review state
  const [reviewDrafts, setReviewDrafts] = useState<
    Record<string, { status: PriceFindingReviewStatus; notes: string }>
  >({})
  const [savingFindingId, setSavingFindingId] = useState<string | null>(null)
  const [savedFindingId, setSavedFindingId] = useState<string | null>(null)

  const [panelError, setPanelError] = useState<string | null>(null)

  const result = workspace?.latest_result ?? null
  const primaryMatch = result?.property_matches[0] ?? null
  const primaryFinding = result?.findings[0] ?? null
  const linkedAnalysisFindings = workspace?.linked_analysis_findings ?? []

  const selectableUnits = useMemo(() => {
    const candidates = primaryMatch?.candidate_units ?? []
    const preview = workspace?.company_units_preview ?? []
    const seen = new Set<string>()
    const combined = [...candidates, ...preview].filter((u) => {
      if (seen.has(u.property_unit_id)) return false
      seen.add(u.property_unit_id)
      return true
    })
    return combined
  }, [primaryMatch, workspace?.company_units_preview])

  async function handleRunVerification(useCachedAnalysis: boolean) {
    setRunningVerify(true)
    setPanelError(null)
    try {
      await transcriptionApi.startPriceVerification(recordingId, {
        use_cached_analysis: useCachedAnalysis,
      })
      onWorkspaceChanged()
    } catch (err) {
      setPanelError(
        err instanceof ApiError
          ? err.message
          : 'Unable to run database-grounded price verification.',
      )
    } finally {
      setRunningVerify(false)
    }
  }

  async function handleConfirmProperty(unitIdOverride?: string) {
    const targetId = unitIdOverride || confirmingUnitId
    if (!targetId) return
    setConfirmingMatch(true)
    setPanelError(null)
    try {
      await transcriptionApi.confirmPropertyMatch(recordingId, {
        property_unit_id: targetId,
        match_id: primaryMatch?.id,
      })
      onWorkspaceChanged()
    } catch (err) {
      setPanelError(
        err instanceof ApiError
          ? err.message
          : 'Unable to confirm property unit match.',
      )
    } finally {
      setConfirmingMatch(false)
    }
  }

  function openStatementEditor(st: ExtractedMonetaryStatementItem) {
    setEditingStmtId(st.id)
    setStmtAmountDraft(st.effective_amount_inr ?? '')
    setStmtClassDraft(st.effective_classification)
    setStmtExcludeDraft(st.is_excluded_from_comparison)
    setStmtNotesDraft(st.correction_notes ?? '')
    setPanelError(null)
  }

  async function handleSaveStatement(e: React.FormEvent) {
    e.preventDefault()
    if (!editingStmtId) return
    setSavingStmt(true)
    setPanelError(null)
    try {
      await transcriptionApi.correctMonetaryStatement(recordingId, editingStmtId, {
        admin_verified_amount_inr: stmtAmountDraft.trim() || null,
        admin_verified_classification: stmtClassDraft,
        is_excluded_from_comparison: stmtExcludeDraft,
        correction_notes: stmtNotesDraft.trim() || null,
      })
      setEditingStmtId(null)
      onWorkspaceChanged()
    } catch (err) {
      setPanelError(
        err instanceof ApiError
          ? err.message
          : 'Failed saving verified monetary statement.',
      )
    } finally {
      setSavingStmt(false)
    }
  }

  function getDraftForFinding(f: PriceVerificationFindingItem) {
    return (
      reviewDrafts[f.id] ?? {
        status: f.review_status,
        notes: f.admin_review_notes ?? '',
      }
    )
  }

  async function handleSaveFindingReview(f: PriceVerificationFindingItem) {
    const draft = getDraftForFinding(f)
    setSavingFindingId(f.id)
    setPanelError(null)
    setSavedFindingId(null)
    try {
      await transcriptionApi.reviewPriceFinding(recordingId, f.id, {
        review_status: draft.status,
        admin_review_notes: draft.notes.trim() || null,
      })
      setSavedFindingId(f.id)
      onWorkspaceChanged()
    } catch (err) {
      setPanelError(
        err instanceof ApiError
          ? err.message
          : 'Failed saving administrator review decision.',
      )
    } finally {
      setSavingFindingId(null)
    }
  }

  if (!workspace) {
    return (
      <div className="py-12 text-center text-xs text-[#64748B]">
        Loading database-grounded property price verification workspace...
      </div>
    )
  }

  // Section 16F: Missing Property Inventory empty state
  if (workspace.inventory_unit_count === 0) {
    return (
      <div className="space-y-4">
        <AlertBanner tone="warning" title="Property Inventory Required">
          No property inventory is available for price verification. Add property units and approved prices first.
        </AlertBanner>
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-8 text-center">
          <Building2 className="h-8 w-8 text-[#2563EB]" />
          <h4 className="mt-3 text-sm font-bold text-[#0F172A]">
            No Company Property Units Configured
          </h4>
          <p className="mt-1 max-w-md text-xs text-[#64748B]">
            BuildGuard AI compares spoken quotes strictly against real builder-approved prices stored in PostgreSQL without creating fictional units.
          </p>
          <Button
            type="button"
            variant="primary"
            size="sm"
            className="mt-4"
            leftIcon={<ExternalLink className="h-3.5 w-3.5" />}
            onClick={onOpenInventory}
          >
            Go to Property Inventory
          </Button>
        </div>
      </div>
    )
  }

  // Animated Comparison Chart math
  const expectedVal = primaryFinding?.expected_deal_value
    ? toNumber(primaryFinding.expected_deal_value)
    : 0
  const quotedVal = primaryFinding?.quoted_amount
    ? toNumber(primaryFinding.quoted_amount)
    : 0
  const diffVal = primaryFinding?.unexplained_difference
    ? Math.abs(toNumber(primaryFinding.unexplained_difference))
    : 0
  const maxChartVal = Math.max(expectedVal, quotedVal, diffVal, 1)

  const outcomeTone =
    primaryFinding && primaryFinding.outcome === 'PRICE_MATCHED'
      ? 'emerald'
      : primaryFinding &&
          (primaryFinding.outcome === 'POTENTIAL_OVERQUOTE' ||
            primaryFinding.outcome === 'POTENTIAL_UNAUTHORIZED_DISCOUNT')
        ? 'rose'
        : 'amber'

  return (
    <div className="space-y-5">
      {/* Top Action Controls & Notice */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <Scale className="h-4 w-4 text-[#2563EB]" />
            <h4 className="text-xs font-bold uppercase tracking-wide text-[#0F172A]">
              Database-Grounded Property Price Verification
            </h4>
            {result && (
              <Badge tone={PRICE_OUTCOME_META[result.overall_outcome].tone}>
                {PRICE_OUTCOME_META[result.overall_outcome].label}
              </Badge>
            )}
          </div>
          <p className="text-[11px] text-[#64748B]">
            Compares extracted conversation figures strictly against PostgreSQL historical pricing versions (`{workspace.inventory_unit_count}` inventory unit
            {workspace.inventory_unit_count === 1 ? '' : 's'}).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant={result && !workspace.is_stale ? 'outline' : 'primary'}
            isLoading={runningVerify}
            leftIcon={<Sparkles className="h-3.5 w-3.5" />}
            onClick={() => void handleRunVerification(true)}
          >
            {result ? 'Re-verify Prices' : 'Verify Against Ledger'}
          </Button>
          <Button
            type="button"
            size="sm"
            variant="outline"
            isLoading={runningVerify}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            onClick={() => void handleRunVerification(false)}
          >
            Queue Fresh Qwen3 + Verify
          </Button>
        </div>
      </div>

      {panelError && <AlertBanner tone="error">{panelError}</AlertBanner>}

      {workspace.is_stale && (
        <AlertBanner tone="warning" title="Verification Outdated">
          {workspace.stale_reason ||
            'Upstream transcript, speaker roles, approved unit prices, or bookings changed. Click Re-verify Prices to refresh ledger calculations.'}
        </AlertBanner>
      )}

      {workspace.status === 'QUEUED' || workspace.status === 'PROCESSING' ? (
        <AlertBanner tone="info" title="Fresh AI Extraction & Verification Queued">
          Job status: {workspace.status}. Ensure `analysis_worker` is running to execute Qwen3 extraction and database price verification.
        </AlertBanner>
      ) : null}

      {!result ? (
        <div className="rounded-xl border border-dashed border-[#CBD5E1] bg-white p-8 text-center">
          <IndianRupee className="mx-auto h-7 w-7 text-[#2563EB]" />
          <h4 className="mt-2.5 text-sm font-bold text-[#0F172A]">
            No Price Verification Run Yet
          </h4>
          <p className="mt-1 max-w-md mx-auto text-xs text-[#64748B]">
            Click &quot;Verify Against Ledger&quot; above to match discussed properties, resolve historical ledger versions, and compute deterministic price variances.
          </p>
        </div>
      ) : (
        <>
          <AlertBanner tone="info" title="Auditor Judgment Required">
            {result.human_verification_notice}
          </AlertBanner>

          {/* A. Property Matching Panel */}
          <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Building2 className="h-4 w-4 text-[#0F172A]" />
                <h5 className="text-xs font-bold uppercase tracking-wide text-[#0F172A]">
                  A. Property Matching Panel
                </h5>
                {primaryMatch && (
                  <Badge tone={PROPERTY_MATCH_STATUS_META[primaryMatch.match_status].tone}>
                    {PROPERTY_MATCH_STATUS_META[primaryMatch.match_status].label}
                  </Badge>
                )}
              </div>
              <Button
                type="button"
                size="sm"
                variant="outline"
                leftIcon={<ExternalLink className="h-3.5 w-3.5" />}
                onClick={onOpenInventory}
              >
                View Property Inventory
              </Button>
            </div>

            {primaryMatch && (
              <div className="grid gap-3 md:grid-cols-2 text-xs">
                <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 space-y-1">
                  <p className="font-semibold text-[#475569] uppercase text-[10px]">
                    Extracted Conversation Clues
                  </p>
                  <p className="text-[#0F172A]">
                    <span className="font-medium">Project:</span>{' '}
                    {primaryMatch.discussed_project_name ||
                      primaryMatch.discussed_project_code ||
                      'Not explicitly named'}
                  </p>
                  <p className="text-[#0F172A]">
                    <span className="font-medium">Flat / Unit:</span>{' '}
                    {primaryMatch.discussed_unit_number || 'Unspecified'}
                    {primaryMatch.discussed_wing_or_tower
                      ? ` · Wing ${primaryMatch.discussed_wing_or_tower}`
                      : ''}
                    {primaryMatch.discussed_configuration
                      ? ` · ${primaryMatch.discussed_configuration}`
                      : ''}
                  </p>
                  <p className="text-[11px] text-[#64748B]">
                    Method: {primaryMatch.match_method.replace(/_/g, ' ')}
                  </p>
                </div>

                <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 space-y-1">
                  <p className="font-semibold text-[#475569] uppercase text-[10px]">
                    Matched Database Property Unit
                  </p>
                  {primaryMatch.property_unit_id ? (
                    <>
                      <p className="font-bold text-[#0F172A]">
                        {primaryMatch.matched_project_name} · Wing{' '}
                        {primaryMatch.matched_wing_code} · Flat{' '}
                        {primaryMatch.matched_unit_number}
                      </p>
                      <p className="text-[#334155]">
                        {primaryMatch.matched_property_type} · Floor{' '}
                        {primaryMatch.matched_floor_number} ·{' '}
                        {primaryMatch.matched_carpet_area_sqft} sq.ft
                      </p>
                    </>
                  ) : (
                    <p className="text-amber-700 font-medium">
                      No unambiguous property unit locked yet — select and confirm a candidate below.
                    </p>
                  )}
                </div>
              </div>
            )}

            {/* Candidate Picker & Manual Confirm */}
            {selectableUnits.length > 0 && (
              <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <select
                  aria-label="Select property unit to confirm"
                  value={confirmingUnitId || primaryMatch?.property_unit_id || ''}
                  onChange={(e) => setConfirmingUnitId(e.target.value)}
                  className="h-9 flex-1 min-w-[240px] rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs font-medium text-[#0F172A]"
                >
                  <option value="">Choose Property Unit to Confirm...</option>
                  {selectableUnits.map((u) => (
                    <option key={u.property_unit_id} value={u.property_unit_id}>
                      {u.project_name} · Wing {u.wing_code} · Unit {u.unit_number} (
                      {u.property_type} · {formatINR(u.approved_total_price)} · v
                      {u.pricing_version})
                      {u.match_reason ? ` — ${u.match_reason}` : ''}
                    </option>
                  ))}
                </select>
                <Button
                  type="button"
                  size="sm"
                  variant="primary"
                  isLoading={confirmingMatch}
                  disabled={!confirmingUnitId && !primaryMatch?.property_unit_id}
                  onClick={() =>
                    void handleConfirmProperty(
                      confirmingUnitId || primaryMatch?.property_unit_id || '',
                    )
                  }
                >
                  Confirm Property Match
                </Button>
              </div>
            )}

            {primaryMatch && primaryMatch.matching_evidence.length > 0 && (
              <ul className="text-[11px] text-[#64748B] space-y-0.5 pl-1">
                {primaryMatch.matching_evidence.map((ev, i) => (
                  <li key={i}>• {ev}</li>
                ))}
              </ul>
            )}
          </div>

          {/* C & D: Price Comparison Cards + Animated Comparison Visualization */}
          {primaryFinding && (
            <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h5 className="text-xs font-bold uppercase tracking-wide text-[#0F172A]">
                  C. Approved vs Quoted Price Comparison
                </h5>
                <span className="inline-flex items-center gap-1 text-[11px] text-[#64748B]">
                  <Calendar className="h-3.5 w-3.5 text-[#2563EB]" />
                  {result.comparison_date_used
                    ? `Compared @ ${formatDateTime(result.comparison_date_used)} (${result.comparison_date_source.replace(/_/g, ' ')})`
                    : `Comparison date: ${result.comparison_date_source}`}
                </span>
              </div>

              <div className="grid gap-2.5 sm:grid-cols-3 lg:grid-cols-4">
                <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                  <p className="text-[11px] text-[#64748B]">Approved Base Price</p>
                  <p className="mt-1 text-sm font-bold text-[#0F172A] tabular-nums">
                    {formatINR(primaryFinding.approved_base_price)}
                  </p>
                </div>
                <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                  <p className="text-[11px] text-[#64748B]">Verified Charges + Taxes</p>
                  <p className="mt-1 text-sm font-bold text-[#0F172A] tabular-nums">
                    {formatINR(
                      toNumber(primaryFinding.verified_additional_charges) +
                        toNumber(primaryFinding.verified_applicable_taxes),
                    )}
                  </p>
                </div>
                <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                  <p className="text-[11px] text-[#64748B]">Authorized Discounts</p>
                  <p className="mt-1 text-sm font-bold text-[#0F172A] tabular-nums">
                    {formatINR(primaryFinding.verified_authorized_discount)}
                  </p>
                </div>
                <div className="rounded-lg border border-blue-200 bg-blue-50/60 p-3">
                  <p className="text-[11px] font-medium text-[#1D4ED8]">
                    Expected Deal Value
                  </p>
                  <p className="mt-1 text-sm font-bold text-[#1E3A8A] tabular-nums">
                    {formatINR(primaryFinding.expected_deal_value)}
                  </p>
                </div>
                <div className="rounded-lg border border-[#E2E8F0] bg-white p-3">
                  <p className="text-[11px] text-[#64748B]">Salesperson Quoted</p>
                  <p className="mt-1 text-sm font-bold text-[#0F172A] tabular-nums">
                    {formatINR(primaryFinding.quoted_amount)}
                  </p>
                </div>
                <div
                  className={`rounded-lg border p-3 ${
                    outcomeTone === 'emerald'
                      ? 'border-emerald-200 bg-emerald-50/60'
                      : outcomeTone === 'rose'
                        ? 'border-rose-200 bg-rose-50/70'
                        : 'border-amber-200 bg-amber-50/70'
                  }`}
                >
                  <p className="text-[11px] text-[#475569]">Unexplained Difference</p>
                  <p className="mt-1 text-sm font-bold text-[#0F172A] tabular-nums">
                    {formatINR(primaryFinding.unexplained_difference)}
                  </p>
                </div>
                <div
                  className={`rounded-lg border p-3 ${
                    outcomeTone === 'emerald'
                      ? 'border-emerald-200 bg-emerald-50/60'
                      : outcomeTone === 'rose'
                        ? 'border-rose-200 bg-rose-50/70'
                        : 'border-amber-200 bg-amber-50/70'
                  }`}
                >
                  <p className="text-[11px] text-[#475569]">Percentage Variance</p>
                  <p className="mt-1 text-sm font-bold text-[#0F172A] tabular-nums">
                    {primaryFinding.variance_percentage !== null
                      ? `${primaryFinding.variance_percentage}%`
                      : '—'}
                  </p>
                </div>
                <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                  <p className="text-[11px] text-[#64748B]">Ledger Version</p>
                  <p className="mt-1 text-sm font-bold text-[#0F172A]">
                    {primaryFinding.pricing_version_used
                      ? `v${primaryFinding.pricing_version_used}`
                      : 'Unavailable'}
                  </p>
                </div>
              </div>

              {/* D. Animated Price Comparison Chart */}
              {(expectedVal > 0 || quotedVal > 0) && (
                <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-3">
                  <p className="text-[11px] font-bold uppercase tracking-wide text-[#475569]">
                    D. Visual Price Variance Comparison (INR)
                  </p>
                  <div className="space-y-2.5 text-xs">
                    <div className="space-y-1">
                      <div className="flex justify-between font-medium text-[#0F172A]">
                        <span>Official Approved Expected Value</span>
                        <span className="tabular-nums font-bold text-[#2563EB]">
                          {formatINR(expectedVal)}
                        </span>
                      </div>
                      <div className="h-3 overflow-hidden rounded-full bg-slate-200">
                        <motion.div
                          initial={{ width: 0 }}
                          animate={{
                            width: `${Math.min(100, Math.round((expectedVal / maxChartVal) * 100))}%`,
                          }}
                          transition={{ duration: 0.55, ease: 'easeOut' }}
                          className="h-full rounded-full bg-[#2563EB]"
                        />
                      </div>
                    </div>

                    <div className="space-y-1">
                      <div className="flex justify-between font-medium text-[#0F172A]">
                        <span>Spoken Salesperson Quotation</span>
                        <span
                          className={`tabular-nums font-bold ${
                            outcomeTone === 'emerald'
                              ? 'text-[#10B981]'
                              : outcomeTone === 'rose'
                                ? 'text-[#EF4444]'
                                : 'text-[#F59E0B]'
                          }`}
                        >
                          {formatINR(quotedVal)}
                        </span>
                      </div>
                      <div className="h-3 overflow-hidden rounded-full bg-slate-200">
                        <motion.div
                          initial={{ width: 0 }}
                          animate={{
                            width: `${Math.min(100, Math.round((quotedVal / maxChartVal) * 100))}%`,
                          }}
                          transition={{ duration: 0.65, ease: 'easeOut' }}
                          className={`h-full rounded-full ${
                            outcomeTone === 'emerald'
                              ? 'bg-[#10B981]'
                              : outcomeTone === 'rose'
                                ? 'bg-[#EF4444]'
                                : 'bg-[#F59E0B]'
                          }`}
                        />
                      </div>
                    </div>

                    {diffVal > 0 && (
                      <div className="space-y-1">
                        <div className="flex justify-between font-medium text-[#0F172A]">
                          <span>Unexplained Difference</span>
                          <span
                            className={`tabular-nums font-bold ${
                              outcomeTone === 'rose'
                                ? 'text-[#EF4444]'
                                : 'text-[#F59E0B]'
                            }`}
                          >
                            {formatINR(diffVal)}
                          </span>
                        </div>
                        <div className="h-3 overflow-hidden rounded-full bg-slate-200">
                          <motion.div
                            initial={{ width: 0 }}
                            animate={{
                              width: `${Math.max(4, Math.min(100, Math.round((diffVal / maxChartVal) * 100)))}%`,
                            }}
                            transition={{ duration: 0.75, ease: 'easeOut' }}
                            className={`h-full rounded-full ${
                              outcomeTone === 'rose'
                                ? 'bg-[#EF4444]'
                                : 'bg-[#F59E0B]'
                            }`}
                          />
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* B. Monetary Statements Panel */}
          <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h5 className="text-xs font-bold uppercase tracking-wide text-[#0F172A]">
                B. Extracted Monetary Statements ({result.monetary_statements.length})
              </h5>
              <span className="text-[11px] text-[#64748B]">
                Audited human corrections never overwrite original AI transcripts
              </span>
            </div>

            {result.monetary_statements.length === 0 ? (
              <p className="text-xs text-[#64748B]">
                No monetary figures were extracted from the transcript.
              </p>
            ) : (
              <div className="space-y-2.5">
                {result.monetary_statements.map((st) => {
                  const roleMeta =
                    st.verified_speaker_role &&
                    st.verified_speaker_role in SPEAKER_ROLE_META
                      ? SPEAKER_ROLE_META[
                          st.verified_speaker_role as keyof typeof SPEAKER_ROLE_META
                        ]
                      : null
                  return (
                    <div
                      key={st.id}
                      className={`rounded-lg border p-3 text-xs space-y-2 ${
                        st.is_excluded_from_comparison
                          ? 'border-[#E2E8F0] bg-slate-50 opacity-75'
                          : st.is_corrupted_or_uncertain
                            ? 'border-amber-200 bg-amber-50/40'
                            : 'border-[#E2E8F0] bg-[#F8FAFC]'
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge tone="navy">
                            {MONETARY_CLASSIFICATION_LABELS[
                              st.effective_classification
                            ] || st.effective_classification}
                          </Badge>
                          <span className="font-bold text-[#0F172A] tabular-nums">
                            {st.effective_amount_inr
                              ? formatINR(st.effective_amount_inr)
                              : st.range_min_inr && st.range_max_inr
                                ? `${formatINR(st.range_min_inr)} – ${formatINR(st.range_max_inr)}`
                                : 'Unresolved Unit'}
                          </span>
                          <span className="text-[#64748B]">
                            (&ldquo;{st.raw_amount_text}&rdquo;)
                          </span>
                          {st.admin_verified_amount_inr && (
                            <Badge tone="primary">Admin Verified</Badge>
                          )}
                          {st.is_corrupted_or_uncertain && !st.admin_verified_amount_inr && (
                            <Badge tone="warning">Verify Audio</Badge>
                          )}
                          {roleMeta && (
                            <Badge tone={roleMeta.tone}>{roleMeta.label}</Badge>
                          )}
                        </div>

                        <div className="flex items-center gap-1.5">
                          <span className="rounded bg-white px-2 py-0.5 border border-[#E2E8F0] tabular-nums text-[11px]">
                            {formatDuration(st.start_seconds)} –{' '}
                            {formatDuration(st.end_seconds)}
                          </span>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            leftIcon={<Play className="h-3 w-3" />}
                            onClick={() => onSeekAndPlay(st.start_seconds)}
                          >
                            Play
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            leftIcon={<Edit3 className="h-3 w-3" />}
                            onClick={() => openStatementEditor(st)}
                          >
                            Verify
                          </Button>
                        </div>
                      </div>

                      <p dir="auto" className="text-[#334155]">
                        &ldquo;{st.exact_quote}&rdquo;
                      </p>

                      {editingStmtId === st.id && (
                        <form
                          onSubmit={(e) => void handleSaveStatement(e)}
                          className="rounded-lg border border-blue-200 bg-white p-3 space-y-2.5"
                        >
                          <div className="grid gap-2 sm:grid-cols-2">
                            <div>
                              <label className="block text-[11px] font-semibold text-[#0F172A]">
                                Verified Amount (INR)
                              </label>
                              <input
                                type="number"
                                step="0.01"
                                min="0"
                                value={stmtAmountDraft}
                                onChange={(e) => setStmtAmountDraft(e.target.value)}
                                placeholder="e.g. 5000000"
                                className="mt-1 h-8 w-full rounded border border-[#CBD5E1] px-2 text-xs"
                              />
                            </div>
                            <div>
                              <label className="block text-[11px] font-semibold text-[#0F172A]">
                                Classification
                              </label>
                              <select
                                value={stmtClassDraft}
                                onChange={(e) => setStmtClassDraft(e.target.value)}
                                className="mt-1 h-8 w-full rounded border border-[#CBD5E1] px-2 text-xs"
                              >
                                {Object.entries(MONETARY_CLASSIFICATION_LABELS).map(
                                  ([k, lbl]) => (
                                    <option key={k} value={k}>
                                      {lbl}
                                    </option>
                                  ),
                                )}
                              </select>
                            </div>
                          </div>

                          <label className="flex items-center gap-2 text-xs text-[#0F172A] cursor-pointer">
                            <input
                              type="checkbox"
                              checked={stmtExcludeDraft}
                              onChange={(e) => setStmtExcludeDraft(e.target.checked)}
                            />
                            <span>Exclude this statement from property comparison</span>
                          </label>

                          <input
                            type="text"
                            value={stmtNotesDraft}
                            onChange={(e) => setStmtNotesDraft(e.target.value)}
                            placeholder="Optional verification note..."
                            className="h-8 w-full rounded border border-[#CBD5E1] px-2 text-xs"
                          />

                          <div className="flex items-center gap-2">
                            <Button
                              type="submit"
                              size="sm"
                              variant="primary"
                              isLoading={savingStmt}
                            >
                              Save &amp; Recompute
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant="ghost"
                              onClick={() => setEditingStmtId(null)}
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

          {/* E. Evidence, Linked Phase 6.3 Context & Admin Review Decisions */}
          <div className="space-y-3">
            <h5 className="text-xs font-bold uppercase tracking-wide text-[#0F172A]">
              E. Price Verification Findings &amp; Review Decisions ({result.findings.length})
            </h5>

            {result.findings.map((f) => {
              const outMeta = PRICE_OUTCOME_META[f.outcome]
              const revMeta = PRICE_FINDING_REVIEW_META[f.review_status]
              const draft = getDraftForFinding(f)
              const linkedAnalysis = linkedAnalysisFindings.find(
                (af) => af.id === f.linked_analysis_finding_id,
              )

              return (
                <div
                  key={f.id}
                  className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge tone={outMeta.tone}>{outMeta.label}</Badge>
                      <Badge tone={revMeta.tone}>{revMeta.label}</Badge>
                      {f.property_display_label && (
                        <Badge tone="neutral">{f.property_display_label}</Badge>
                      )}
                      {f.pricing_version_used && (
                        <Badge tone="primary">
                          Ledger v{f.pricing_version_used}
                          {f.pricing_effective_at
                            ? ` (${formatDateTime(f.pricing_effective_at)})`
                            : ''}
                        </Badge>
                      )}
                    </div>

                    <div className="flex items-center gap-1.5">
                      {f.start_seconds !== null && (
                        <Button
                          type="button"
                          size="sm"
                          variant="primary"
                          leftIcon={<Play className="h-3.5 w-3.5" />}
                          onClick={() => onSeekAndPlay(f.start_seconds ?? 0)}
                        >
                          Play Evidence ({formatDuration(f.start_seconds)})
                        </Button>
                      )}
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        leftIcon={<ExternalLink className="h-3.5 w-3.5" />}
                        onClick={onOpenInventory}
                      >
                        View Property
                      </Button>
                    </div>
                  </div>

                  {f.exact_quote && (
                    <blockquote
                      dir="auto"
                      className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-sm text-[#0F172A]"
                    >
                      &ldquo;{f.exact_quote}&rdquo;
                    </blockquote>
                  )}

                  <p className="text-[#0F172A] leading-relaxed">{f.explanation}</p>

                  {f.booking_variance_note && (
                    <div className="flex items-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50/60 px-3 py-2 text-[11px] text-blue-900">
                      <History className="h-3.5 w-3.5 shrink-0 text-[#2563EB]" />
                      <span>{f.booking_variance_note}</span>
                    </div>
                  )}

                  {linkedAnalysis && (
                    <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-2 text-[11px] text-amber-950">
                      <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-700" />
                      <div>
                        <span className="font-bold">
                          Linked Phase 6.3 Contextual Alert (
                          {ANALYSIS_CATEGORY_META[linkedAnalysis.category].shortLabel}):{' '}
                        </span>
                        <span>{linkedAnalysis.reason}</span>
                      </div>
                    </div>
                  )}

                  {f.legitimate_interpretations.length > 0 && (
                    <div className="rounded-lg bg-[#F8FAFC] p-2.5 text-[11px] text-[#475569]">
                      <span className="font-semibold text-[#0F172A]">
                        Possible Legitimate Explanations (Possibilities):{' '}
                      </span>
                      {f.legitimate_interpretations.join(' · ')}
                    </div>
                  )}

                  {/* Admin Review Decision */}
                  <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[11px] font-semibold uppercase tracking-wide text-[#0F172A]">
                        Administrator Verification Decision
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
                          aria-label="Price verification decision"
                          value={draft.status}
                          onChange={(e) =>
                            setReviewDrafts((prev) => ({
                              ...prev,
                              [f.id]: {
                                status: e.target.value as PriceFindingReviewStatus,
                                notes: draft.notes,
                              },
                            }))
                          }
                          className="h-9 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs font-medium text-[#0F172A]"
                        >
                          <option value="PENDING_REVIEW">Pending Review</option>
                          <option value="CONFIRMED_PRICE_DISCREPANCY">
                            Confirm Price Discrepancy
                          </option>
                          <option value="AUTHORIZED_DIFFERENCE">
                            Authorized Difference
                          </option>
                          <option value="FALSE_POSITIVE">False Positive</option>
                          <option value="INSUFFICIENT_EVIDENCE">
                            Insufficient Evidence
                          </option>
                          <option value="RESOLVED">Resolved</option>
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
                          placeholder="Review notes (required for Confirmed Discrepancy / Authorized)..."
                          className="h-9 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 text-xs text-[#0F172A]"
                        />
                      </div>
                      <div className="sm:col-span-3 flex justify-end">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          isLoading={savingFindingId === f.id}
                          onClick={() => void handleSaveFindingReview(f)}
                        >
                          {savedFindingId === f.id ? 'Saved' : 'Save Decision'}
                        </Button>
                      </div>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>

          {result.limitations.length > 0 && (
            <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-3 text-[11px] text-amber-950 space-y-1">
              <p className="flex items-center gap-1.5 font-semibold text-amber-900">
                <AlertTriangle className="h-3.5 w-3.5 text-amber-700" />
                Verification Scope &amp; Limitations
              </p>
              {result.limitations.map((l, i) => (
                <p key={i}>• {l}</p>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}
