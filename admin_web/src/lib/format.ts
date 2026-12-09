import type {
  AdminNotificationItem,
  AnalysisCategory,
  AnalysisOverallPriority,
  ApprovalStatus,
  AvailabilityStatus,
  BookingStatus,
  CallStatus,
  ConstructionStatus,
  FindingReviewStatus,
  LeadPriority,
  LeadStatus,
  MilestoneStatus,
  PipelineOverallStatus,
  PipelineStageName,
  PriceFindingReviewStatus,
  PriceVerificationOutcome,
  ProjectStatus,
  PropertyMatchStatus,
  RecordingStatus,
  SpeakerRole,
  TranscriptionJobStatus,
} from '../types/api'

export type BadgeTone = 'success' | 'warning' | 'error' | 'primary' | 'navy' | 'neutral'

export function toNumber(value: string | number | null | undefined): number {
  if (value === null || value === undefined || value === '') return 0
  const parsed = typeof value === 'number' ? value : Number(value)
  return Number.isFinite(parsed) ? parsed : 0
}

export function formatINR(
  value: string | number | null | undefined,
  options?: { decimals?: number },
): string {
  const num = toNumber(value)
  const decimals = options?.decimals ?? (Number.isInteger(num) ? 0 : 2)
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(num)
}

export function formatINRCompact(value: string | number | null | undefined): string {
  const num = toNumber(value)
  const abs = Math.abs(num)
  const sign = num < 0 ? '-' : ''
  if (abs >= 10000000) {
    return `${sign}₹${(abs / 10000000).toFixed(2)} Cr`
  }
  if (abs >= 100000) {
    return `${sign}₹${(abs / 100000).toFixed(2)} Lakh`
  }
  return formatINR(num)
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(date)
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

export function formatReservationCountdown(
  expiresAt: string,
  nowMs?: number,
): {
  label: string
  isExpired: boolean
  isUrgent: boolean
} {
  const diffMs = new Date(expiresAt).getTime() - (nowMs ?? Date.now())
  if (Number.isNaN(diffMs)) {
    return { label: 'Invalid expiry', isExpired: false, isUrgent: false }
  }
  if (diffMs <= 0) {
    return { label: 'Expired', isExpired: true, isUrgent: true }
  }
  const totalMinutes = Math.floor(diffMs / 60000)
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  if (hours >= 24) {
    const days = Math.floor(hours / 24)
    const remHours = hours % 24
    return {
      label: `${days}d ${remHours}h remaining`,
      isExpired: false,
      isUrgent: false,
    }
  }
  return {
    label: `${hours}h ${minutes}m remaining`,
    isExpired: false,
    isUrgent: hours < 6,
  }
}

export function formatStatusLabel(status: string): string {
  return status
    .toLowerCase()
    .split('_')
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

export const PROJECT_STATUS_META: Record<ProjectStatus, { label: string; tone: BadgeTone }> = {
  PLANNED: { label: 'Planned', tone: 'neutral' },
  UNDER_CONSTRUCTION: { label: 'Under Construction', tone: 'primary' },
  COMPLETED: { label: 'Completed', tone: 'success' },
  ON_HOLD: { label: 'On Hold', tone: 'warning' },
}

export const AVAILABILITY_STATUS_META: Record<
  AvailabilityStatus,
  { label: string; tone: BadgeTone; tileClass: string }
> = {
  AVAILABLE: {
    label: 'Available',
    tone: 'success',
    tileClass: 'border-emerald-200 bg-emerald-50/70 text-emerald-900 hover:border-emerald-400',
  },
  ON_HOLD: {
    label: 'On Hold',
    tone: 'warning',
    tileClass: 'border-amber-200 bg-amber-50/70 text-amber-900 hover:border-amber-400',
  },
  RESERVED: {
    label: 'Reserved',
    tone: 'primary',
    tileClass: 'border-blue-200 bg-blue-50/70 text-blue-900 hover:border-blue-400',
  },
  BOOKED: {
    label: 'Booked',
    tone: 'navy',
    tileClass: 'border-slate-700 bg-[#0F172A] text-white hover:border-slate-500',
  },
  SOLD: {
    label: 'Sold',
    tone: 'neutral',
    tileClass: 'border-slate-300 bg-slate-100 text-[#0F172A] hover:border-slate-400',
  },
}

export const CONSTRUCTION_STATUS_META: Record<
  ConstructionStatus,
  { label: string; tone: BadgeTone }
> = {
  PLANNED: { label: 'Planned', tone: 'neutral' },
  IN_PROGRESS: { label: 'In Progress', tone: 'primary' },
  FINISHING: { label: 'Finishing', tone: 'warning' },
  READY_FOR_POSSESSION: { label: 'Ready for Possession', tone: 'success' },
}

export const LEAD_STATUS_ORDER: LeadStatus[] = [
  'NEW',
  'CONTACTED',
  'SITE_VISIT',
  'NEGOTIATION',
  'BOOKING_REQUESTED',
  'CONVERTED',
  'LOST',
]

export const LEAD_STATUS_META: Record<LeadStatus, { label: string; tone: BadgeTone; color: string }> = {
  NEW: { label: 'New', tone: 'primary', color: '#2563EB' },
  CONTACTED: { label: 'Contacted', tone: 'neutral', color: '#64748B' },
  SITE_VISIT: { label: 'Site Visit', tone: 'warning', color: '#F59E0B' },
  NEGOTIATION: { label: 'Negotiation', tone: 'warning', color: '#D97706' },
  BOOKING_REQUESTED: { label: 'Booking Requested', tone: 'primary', color: '#1D4ED8' },
  CONVERTED: { label: 'Converted', tone: 'success', color: '#10B981' },
  LOST: { label: 'Lost', tone: 'error', color: '#EF4444' },
}

export const LEAD_PRIORITY_META: Record<LeadPriority, { label: string; tone: BadgeTone }> = {
  HIGH: { label: 'High Priority', tone: 'error' },
  MEDIUM: { label: 'Medium', tone: 'warning' },
  LOW: { label: 'Low', tone: 'neutral' },
}

export const BOOKING_STATUS_META: Record<BookingStatus, { label: string; tone: BadgeTone }> = {
  PENDING_APPROVAL: { label: 'Pending Approval', tone: 'warning' },
  APPROVED: { label: 'Approved', tone: 'success' },
  REJECTED: { label: 'Rejected', tone: 'error' },
  CANCELLED: { label: 'Cancelled', tone: 'neutral' },
  EXPIRED: { label: 'Expired', tone: 'neutral' },
}

export const APPROVAL_STATUS_META: Record<ApprovalStatus, { label: string; tone: BadgeTone }> = {
  PENDING_APPROVAL: { label: 'Pending Review', tone: 'warning' },
  APPROVED: { label: 'Approved', tone: 'success' },
  REJECTED: { label: 'Rejected', tone: 'error' },
}

export const MILESTONE_STATUS_META: Record<MilestoneStatus, { label: string; tone: BadgeTone }> = {
  NOT_STARTED: { label: 'Not Started', tone: 'neutral' },
  IN_PROGRESS: { label: 'In Progress', tone: 'primary' },
  COMPLETED: { label: 'Completed', tone: 'success' },
  DELAYED: { label: 'Delayed', tone: 'error' },
}

export const CALL_STATUS_META: Record<CallStatus, { label: string; tone: BadgeTone }> = {
  INITIATED: { label: 'Initiated', tone: 'primary' },
  QUEUED: { label: 'Queued', tone: 'primary' },
  RINGING: { label: 'Ringing', tone: 'warning' },
  SALESPERSON_ANSWERED: { label: 'Employee Picked Up', tone: 'primary' },
  IN_PROGRESS: { label: 'Connected', tone: 'primary' },
  COMPLETED: { label: 'Completed', tone: 'success' },
  BUSY: { label: 'Busy', tone: 'warning' },
  NO_ANSWER: { label: 'No Answer', tone: 'warning' },
  FAILED: { label: 'Failed', tone: 'error' },
  CANCELED: { label: 'Canceled', tone: 'neutral' },
}

export const RECORDING_STATUS_META: Record<RecordingStatus, { label: string; tone: BadgeTone }> = {
  NONE: { label: 'Not Recorded', tone: 'neutral' },
  PENDING: { label: 'Pending', tone: 'neutral' },
  PROVIDER_READY: { label: 'Ready to Fetch', tone: 'primary' },
  DOWNLOADING: { label: 'Downloading', tone: 'primary' },
  STORED: { label: 'Available', tone: 'success' },
  FAILED_DOWNLOAD: { label: 'Download Failed', tone: 'error' },
  DELETED: { label: 'Deleted', tone: 'neutral' },
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || seconds < 0) return '00:00'
  const total = Math.floor(seconds)
  const hrs = Math.floor(total / 3600)
  const mins = Math.floor((total % 3600) / 60)
  const secs = total % 60
  const mm = String(mins).padStart(2, '0')
  const ss = String(secs).padStart(2, '0')
  if (hrs > 0) {
    return `${String(hrs).padStart(2, '0')}:${mm}:${ss}`
  }
  return `${mm}:${ss}`
}

export function formatBytes(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export const TRANSCRIPTION_JOB_STATUS_META: Record<
  TranscriptionJobStatus | 'UNPROCESSED',
  { label: string; tone: BadgeTone }
> = {
  QUEUED: { label: 'Queued', tone: 'primary' },
  PROCESSING: { label: 'Processing', tone: 'warning' },
  COMPLETED: { label: 'Completed', tone: 'success' },
  FAILED: { label: 'Failed', tone: 'error' },
  UNPROCESSED: { label: 'Unprocessed', tone: 'neutral' },
}

const LANGUAGE_LABELS: Record<string, string> = {
  en: 'English (en)',
  hi: 'Hindi (hi)',
  mr: 'Marathi (mr)',
  auto: 'Auto-Detect',
}

export function formatLanguageLabel(code: string | null | undefined): string {
  if (!code) return 'Auto / Unknown'
  const clean = code.trim().toLowerCase()
  return LANGUAGE_LABELS[clean] || clean.toUpperCase()
}

export const SPEAKER_ROLE_META: Record<
  SpeakerRole,
  { label: string; tone: BadgeTone }
> = {
  SALESPERSON: { label: 'Salesperson', tone: 'primary' },
  CUSTOMER: { label: 'Customer', tone: 'success' },
  ADDITIONAL_PARTICIPANT: { label: 'Additional Participant', tone: 'warning' },
  UNKNOWN: { label: 'Unassigned Role', tone: 'neutral' },
}

export interface SpeakerColorStyle {
  hex: string
  bg: string
  text: string
  border: string
  bar: string
}

const SPEAKER_COLOR_PALETTE: SpeakerColorStyle[] = [
  {
    hex: '#2563EB',
    bg: 'bg-blue-50',
    text: 'text-[#1D4ED8]',
    border: 'border-blue-200',
    bar: 'bg-[#2563EB]',
  },
  {
    hex: '#10B981',
    bg: 'bg-emerald-50',
    text: 'text-emerald-700',
    border: 'border-emerald-200',
    bar: 'bg-[#10B981]',
  },
  {
    hex: '#F59E0B',
    bg: 'bg-amber-50',
    text: 'text-amber-800',
    border: 'border-amber-200',
    bar: 'bg-[#F59E0B]',
  },
  {
    hex: '#8B5CF6',
    bg: 'bg-violet-50',
    text: 'text-violet-700',
    border: 'border-violet-200',
    bar: 'bg-[#8B5CF6]',
  },
  {
    hex: '#0D9488',
    bg: 'bg-teal-50',
    text: 'text-teal-700',
    border: 'border-teal-200',
    bar: 'bg-[#0D9488]',
  },
]

const UNCERTAIN_SPEAKER_STYLE: SpeakerColorStyle = {
  hex: '#64748B',
  bg: 'bg-slate-100',
  text: 'text-[#475569]',
  border: 'border-slate-300',
  bar: 'bg-slate-400',
}

export function getSpeakerColorStyle(
  speakerLabel: string,
  orderedSpeakerLabels?: string[],
): SpeakerColorStyle {
  if (!speakerLabel || speakerLabel === 'UNCERTAIN') {
    return UNCERTAIN_SPEAKER_STYLE
  }
  const idx =
    orderedSpeakerLabels && orderedSpeakerLabels.includes(speakerLabel)
      ? orderedSpeakerLabels.indexOf(speakerLabel)
      : Number(speakerLabel.replace(/\D+/g, '')) || 0
  return SPEAKER_COLOR_PALETTE[Math.abs(idx) % SPEAKER_COLOR_PALETTE.length]
}

export const ANALYSIS_CATEGORY_META: Record<
  AnalysisCategory,
  { label: string; shortLabel: string }
> = {
  UNAUTHORIZED_PERSONAL_PAYMENT: {
    label: 'Unauthorized Personal Payment Request',
    shortLabel: 'Personal Payment',
  },
  CONCEALMENT: {
    label: 'Concealment / Do Not Inform Office',
    shortLabel: 'Concealment',
  },
  UNOFFICIAL_TRANSACTIONS: {
    label: 'Unofficial / Non-Receipt Transaction',
    shortLabel: 'Unofficial Deal',
  },
  POTENTIAL_PRICE_MANIPULATION: {
    label: 'Potential Off-Book Price Manipulation',
    shortLabel: 'Price Manipulation',
  },
  UNAUTHORIZED_COMMITMENTS: {
    label: 'Unauthorized Commitment / Guarantee',
    shortLabel: 'Unauth Commitment',
  },
}

export const ANALYSIS_PRIORITY_META: Record<
  AnalysisOverallPriority,
  { label: string; tone: BadgeTone }
> = {
  NONE: { label: 'No Flags', tone: 'success' },
  LOW: { label: 'Low Priority', tone: 'primary' },
  MEDIUM: { label: 'Medium Priority', tone: 'warning' },
  HIGH: { label: 'High Priority', tone: 'error' },
}

export const FINDING_REVIEW_STATUS_META: Record<
  FindingReviewStatus,
  { label: string; tone: BadgeTone }
> = {
  PENDING_REVIEW: { label: 'Pending Review', tone: 'warning' },
  CONFIRMED_POLICY_CONCERN: { label: 'Confirmed Concern', tone: 'error' },
  FALSE_POSITIVE: { label: 'False Positive', tone: 'neutral' },
  INSUFFICIENT_EVIDENCE: { label: 'Insufficient Evidence', tone: 'neutral' },
  RESOLVED: { label: 'Resolved', tone: 'success' },
}

export const PIPELINE_STATUS_META: Record<
  PipelineOverallStatus,
  { label: string; tone: BadgeTone }
> = {
  NOT_STARTED: { label: 'Awaiting Analysis', tone: 'neutral' },
  QUEUED: { label: 'Queued for Analysis', tone: 'warning' },
  PROCESSING: { label: 'Analyzing Conversation', tone: 'primary' },
  COMPLETED: { label: 'Analysis Complete', tone: 'success' },
  COMPLETED_WITH_WARNINGS: { label: 'Completed with Warnings', tone: 'warning' },
  NEEDS_ADMIN_INPUT: { label: 'Requires Your Attention', tone: 'warning' },
  FAILED: { label: 'Analysis Failed', tone: 'error' },
  CANCELLED: { label: 'Cancelled', tone: 'neutral' },
}

export const PIPELINE_STAGE_LABELS: Record<PipelineStageName, string> = {
  AUDIO_VALIDATION: '1. Audio Verification',
  TRANSCRIPTION: '2. Speech Transcription',
  SPEAKER_DIARIZATION: '3. Speaker Analysis',
  TRANSCRIPT_QUALITY: '4. Audio & Text Quality Check',
  CONVERSATION_ANALYSIS: '5. Conversation Risk Review',
  PROPERTY_MATCHING: '6. Property Matching',
  PRICE_VERIFICATION: '7. Approved Price Comparison',
  REPORT_GENERATION: '8. Summary Report',
}

export const BUSINESS_CONVERSATION_STATUS_META: Record<
  string,
  { label: string; tone: BadgeTone }
> = {
  AWAITING_ANALYSIS: { label: 'Awaiting Analysis', tone: 'neutral' },
  ANALYZING: { label: 'Analyzing Conversation', tone: 'primary' },
  NO_CONCERNS_DETECTED: { label: 'No Concerns Detected', tone: 'success' },
  REQUIRES_REVIEW: { label: 'Requires Review', tone: 'warning' },
  HIGH_PRIORITY_CONCERN: { label: 'High-Priority Concern', tone: 'error' },
  INFORMATION_REQUIRED: { label: 'Information Required', tone: 'warning' },
  RECORDING_UNAVAILABLE: { label: 'Recording Unavailable', tone: 'neutral' },
  ANALYSIS_FAILED: { label: 'Analysis Failed', tone: 'error' },
  REVIEWED: { label: 'Reviewed', tone: 'success' },
}

export const NOTIFICATION_EVENT_LABELS: Record<
  AdminNotificationItem['event_type'],
  string
> = {
  AI_ANALYSIS_COMPLETED: 'AI Pipeline Completed',
  HIGH_PRIORITY_FINDING: 'High-Priority Finding',
  PRICE_DISCREPANCY_ALERT: 'Price Discrepancy Alert',
  ADMIN_PROPERTY_CONFIRMATION_REQUIRED: 'Confirm Property Unit',
  TRANSCRIPTION_QUALITY_WARNING: 'Transcript Quality Warning',
  AI_PROCESSING_FAILURE: 'AI Processing Failure',
  RECORDING_RETRIEVAL_FAILURE: 'Audio Validation Failure',
}

export const PRICE_OUTCOME_META: Record<
  PriceVerificationOutcome,
  { label: string; tone: BadgeTone }
> = {
  PRICE_MATCHED: { label: 'Price Matched', tone: 'success' },
  POTENTIAL_OVERQUOTE: { label: 'Potential Overquote', tone: 'error' },
  POTENTIAL_UNAUTHORIZED_DISCOUNT: {
    label: 'Unauthorized Discount?',
    tone: 'error',
  },
  UNVERIFIED_ADDITIONAL_CHARGE: {
    label: 'Unverified Charge',
    tone: 'warning',
  },
  AMBIGUOUS_PROPERTY: { label: 'Ambiguous Property', tone: 'warning' },
  INSUFFICIENT_PRICE_EVIDENCE: {
    label: 'Insufficient Price Data',
    tone: 'neutral',
  },
  HISTORICAL_PRICE_UNAVAILABLE: {
    label: 'Historical Price Missing',
    tone: 'warning',
  },
  NON_COMPARABLE_AMOUNTS: { label: 'Non-Comparable Quote', tone: 'warning' },
  NEEDS_ADMIN_VERIFICATION: {
    label: 'Needs Audio Verification',
    tone: 'warning',
  },
}

export const PROPERTY_MATCH_STATUS_META: Record<
  PropertyMatchStatus,
  { label: string; tone: BadgeTone }
> = {
  EXACT_MATCH: { label: 'Exact Property Match', tone: 'success' },
  ADMIN_VERIFIED_MATCH: { label: 'Admin Verified Property', tone: 'primary' },
  MULTIPLE_CANDIDATES: { label: 'Multiple Candidates', tone: 'warning' },
  NO_MATCH: { label: 'No Matching Unit', tone: 'error' },
  INSUFFICIENT_INFORMATION: { label: 'Property Unspecified', tone: 'neutral' },
}

export const PRICE_FINDING_REVIEW_META: Record<
  PriceFindingReviewStatus,
  { label: string; tone: BadgeTone }
> = {
  PENDING_REVIEW: { label: 'Pending Review', tone: 'warning' },
  CONFIRMED_PRICE_DISCREPANCY: {
    label: 'Confirmed Price Discrepancy',
    tone: 'error',
  },
  AUTHORIZED_DIFFERENCE: { label: 'Authorized Difference', tone: 'primary' },
  FALSE_POSITIVE: { label: 'False Positive', tone: 'neutral' },
  INSUFFICIENT_EVIDENCE: { label: 'Insufficient Evidence', tone: 'neutral' },
  RESOLVED: { label: 'Resolved', tone: 'success' },
}

export const MONETARY_CLASSIFICATION_LABELS: Record<string, string> = {
  OFFICIAL_PROPERTY_PRICE: 'Official Price Mention',
  SALESPERSON_QUOTED_PRICE: 'Salesperson Quoted Price',
  CUSTOMER_BUDGET: 'Customer Budget',
  NEGOTIATED_OFFER: 'Negotiated Offer',
  FINAL_AGREED_DEAL_VALUE: 'Final Agreed Deal',
  BOOKING_TOKEN: 'Booking Token',
  INSTALLMENT: 'Installment',
  LEGITIMATE_ADDITIONAL_CHARGE: 'Additional Charge',
  AUTHORIZED_DISCOUNT: 'Discount Mention',
  UNOFFICIAL_ADDITIONAL_PAYMENT: 'Unofficial Additional Pay',
  PERSONAL_PAYMENT_REQUEST: 'Personal Payment Request',
  HYPOTHETICAL_PRICE: 'Hypothetical / Question',
  HISTORICAL_PRICE: 'Historical Price',
  OTHER_PROPERTY_PRICE: 'Other Property Price',
  QUOTED_THIRD_PARTY_STATEMENT: 'Third-Party Statement',
}

export function formatUserFriendlyError(
  err: unknown,
  fallback = 'Something went wrong. Please try again.',
): string {
  if (err instanceof Error) {
    const msg = err.message.trim()
    const lower = msg.toLowerCase()
    if (!msg) return fallback
    if (lower.includes('failed to fetch') || lower.includes('networkerror')) {
      return 'Unable to reach the server. Check your connection and try again.'
    }
    if (lower.includes('500') || lower.includes('internal server error')) {
      return 'Something went wrong. Please try again.'
    }
    if (lower.includes('cross-tenant') || lower.includes('forbidden')) {
      return 'You do not have permission to access this information.'
    }
    return msg
  }
  return fallback
}
