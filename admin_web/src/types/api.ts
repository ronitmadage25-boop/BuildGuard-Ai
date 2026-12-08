export type UserRole = 'ADMIN' | 'SALESPERSON'
export type AccountStatus = 'PENDING_ACTIVATION' | 'ACTIVE' | 'DISABLED'

export interface CompanySummary {
  id: string
  name: string
  slug: string
  status: string
}

export interface ProfileSummary {
  full_name: string
  phone: string | null
  employee_code: string | null
  designation: string | null
}

export interface AuthenticatedUser {
  id: string
  email: string
  role: UserRole
  status: AccountStatus
  is_active: boolean
  company: CompanySummary
  profile: ProfileSummary | null
  last_login_at: string | null
}

export interface TokenResponse {
  access_token: string
  refresh_token: string | null
  token_type: string
  expires_in: number
  user: AuthenticatedUser
}

export interface EmployeeItem {
  id: string
  company_id: string
  email: string
  role: UserRole
  status: AccountStatus
  is_active: boolean
  full_name: string
  phone: string | null
  employee_code: string | null
  designation: string | null
  last_login_at: string | null
  created_at: string
}

export interface EmployeeCreatePayload {
  email: string
  full_name: string
  phone?: string | null
  employee_code?: string | null
  designation?: string | null
  role: UserRole
}

export interface EmployeeCreateResponse extends EmployeeItem {
  activation_expires_at: string
  activation_token: string | null
}

export interface ActivationTokenValidateResponse {
  valid: boolean
  email: string
  full_name: string
  company_name: string
  role: UserRole
  expires_at: string
}

export interface ActivationResponse {
  message: string
  email: string
  role: UserRole
}

export interface ActivationTokenIssueResponse {
  employee_id: string
  email: string
  status: AccountStatus
  activation_expires_at: string
  activation_token: string | null
}

export interface HealthResponse {
  status: string
  service: string
}

export interface ReadinessResponse {
  status: string
  service: string
  database: string
}

// Phase 4: Projects, Wings, Floors, Property Inventory
export type ProjectStatus = 'PLANNED' | 'UNDER_CONSTRUCTION' | 'COMPLETED' | 'ON_HOLD'
export type AvailabilityStatus = 'AVAILABLE' | 'ON_HOLD' | 'RESERVED' | 'BOOKED' | 'SOLD'
export type ConstructionStatus =
  | 'PLANNED'
  | 'IN_PROGRESS'
  | 'FINISHING'
  | 'READY_FOR_POSSESSION'

export interface PaginatedResponse<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface ProjectItem {
  id: string
  company_id: string
  name: string
  code: string
  description: string | null
  address: string
  city: string
  state: string
  pin_code: string
  rera_number: string | null
  project_type: string
  start_date: string | null
  expected_completion_date: string | null
  status: ProjectStatus
  construction_progress_percent: string | number
  is_published: boolean
  is_archived: boolean
  archived_at: string | null
  created_at: string
  updated_at: string
}

export interface ProjectCreatePayload {
  name: string
  code: string
  description?: string | null
  address: string
  city: string
  state: string
  pin_code: string
  rera_number?: string | null
  project_type: string
  start_date?: string | null
  expected_completion_date?: string | null
  status: ProjectStatus
  construction_progress_percent: number
  is_published: boolean
}

export interface ProjectUpdatePayload {
  name?: string
  description?: string | null
  address?: string
  city?: string
  state?: string
  pin_code?: string
  rera_number?: string | null
  project_type?: string
  start_date?: string | null
  expected_completion_date?: string | null
  status?: ProjectStatus
  construction_progress_percent?: number
  is_published?: boolean
}

export interface WingItem {
  id: string
  company_id: string
  project_id: string
  name: string
  code: string
  total_floors: number
  construction_progress_percent: string | number
  created_at: string
  updated_at: string
}

export interface FloorItem {
  id: string
  company_id: string
  project_id: string
  wing_id: string
  floor_number: number
  label: string
  created_at: string
  updated_at: string
}

export interface ProjectAssignmentItem {
  id: string
  company_id: string
  project_id: string
  user_id: string
  assigned_by_user_id: string | null
  created_at: string
}

export interface PropertyUnitItem {
  id: string
  company_id: string
  project_id: string
  wing_id: string
  floor_id: string
  unit_number: string
  property_type: string
  carpet_area_sqft: string | number
  built_up_area_sqft: string | number | null
  facing: string | null
  description: string | null
  approved_base_price: string | number
  additional_charges: string | number
  applicable_taxes: string | number
  approved_total_price: string | number
  pricing_version: number
  availability_status: AvailabilityStatus
  construction_status: ConstructionStatus
  is_published: boolean
  created_at: string
  updated_at: string
}

export interface PropertyUnitCreatePayload {
  project_id: string
  wing_id: string
  floor_id: string
  unit_number: string
  property_type: string
  carpet_area_sqft: number
  built_up_area_sqft?: number | null
  facing?: string | null
  description?: string | null
  approved_base_price: number
  additional_charges: number
  applicable_taxes: number
  construction_status: ConstructionStatus
  is_published: boolean
  price_reason: string
}

export interface PropertyUnitUpdatePayload {
  property_type?: string
  carpet_area_sqft?: number
  built_up_area_sqft?: number | null
  facing?: string | null
  description?: string | null
  construction_status?: ConstructionStatus
  availability_status?: 'AVAILABLE' | 'ON_HOLD'
  is_published?: boolean
}

export interface PropertyPriceUpdatePayload {
  approved_base_price: number
  additional_charges: number
  applicable_taxes: number
  reason: string
}

export interface PropertyPriceHistoryItem {
  id: string
  company_id: string
  property_unit_id: string
  pricing_version: number
  old_base_price: string | number | null
  new_base_price: string | number
  old_additional_charges: string | number | null
  new_additional_charges: string | number
  old_applicable_taxes: string | number | null
  new_applicable_taxes: string | number
  old_total_price: string | number | null
  new_total_price: string | number
  change_reason: string
  changed_by_user_id: string
  created_at: string
}

// Phase 4: Customers & Leads
export type LeadPriority = 'LOW' | 'MEDIUM' | 'HIGH'
export type LeadStatus =
  | 'NEW'
  | 'CONTACTED'
  | 'SITE_VISIT'
  | 'NEGOTIATION'
  | 'BOOKING_REQUESTED'
  | 'CONVERTED'
  | 'LOST'
export type PreferredChannel = 'PHONE' | 'WHATSAPP' | 'EMAIL' | 'SMS'
export type PurchasePurpose = 'SELF_USE' | 'INVESTMENT'

export interface CustomerItem {
  id: string
  company_id: string
  full_name: string
  primary_phone: string
  alternate_phone: string | null
  email: string | null
  address: string | null
  budget_min: string | number | null
  budget_max: string | number | null
  preferred_location: string | null
  preferred_property_type: string | null
  purchase_purpose?: PurchasePurpose | null
  expected_purchase_timeline?: string | null
  requirements: string | null
  source: string
  notes: string | null
  contact_consent: boolean
  preferred_channel: PreferredChannel
  created_by_user_id?: string | null
  created_by_name?: string | null
  assigned_to_user_id?: string | null
  assigned_to_name?: string | null
  assigned_by_user_id?: string | null
  assigned_at?: string | null
  initial_lead_id?: string | null
  created_at: string
  updated_at: string
}

export interface CustomerCreatePayload {
  full_name: string
  primary_phone: string
  alternate_phone?: string | null
  email?: string | null
  address?: string | null
  budget_min?: number | null
  budget_max?: number | null
  preferred_location?: string | null
  preferred_property_type?: string | null
  purchase_purpose?: PurchasePurpose | null
  expected_purchase_timeline?: string | null
  requirements?: string | null
  source?: string
  notes?: string | null
  contact_consent: boolean
  preferred_channel: PreferredChannel
  create_lead?: boolean
  interested_project_id?: string | null
  interested_unit_id?: string | null
  priority?: LeadPriority
  next_follow_up_at?: string | null
  lead_notes?: string | null
  assigned_to_user_id?: string | null
}

export type CustomerUpdatePayload = Partial<Omit<CustomerCreatePayload, 'primary_phone'>>

export interface LeadItem {
  id: string
  company_id: string
  customer_id: string
  interested_project_id: string | null
  interested_unit_id: string | null
  assigned_to_user_id: string | null
  assigned_by_user_id: string | null
  assigned_at: string | null
  priority: LeadPriority
  status: LeadStatus
  next_follow_up_at: string | null
  notes: string | null
  created_at: string
  updated_at: string
}

export interface LeadActivityItem {
  id: string
  company_id: string
  lead_id: string
  actor_user_id: string | null
  activity_type: string
  previous_status: string | null
  new_status: string | null
  note: string | null
  follow_up_at: string | null
  created_at: string
}

export interface LeadDetailItem extends LeadItem {
  customer: CustomerItem
  activities: LeadActivityItem[]
}

export interface LeadCreatePayload {
  customer_id: string
  interested_project_id?: string | null
  interested_unit_id?: string | null
  assigned_to_user_id?: string | null
  priority: LeadPriority
  next_follow_up_at?: string | null
  notes?: string | null
}

// Phase 4: Construction Milestones, Updates & Media
export type MilestoneStatus = 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED' | 'DELAYED'
export type ApprovalStatus = 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED'

export interface MilestoneItem {
  id: string
  company_id: string
  project_id: string
  wing_id: string | null
  name: string
  description: string | null
  target_date: string | null
  completion_percent: string | number
  status: MilestoneStatus
  sort_order: number
  created_at: string
  updated_at: string
}

export interface MilestoneCreatePayload {
  project_id: string
  wing_id?: string | null
  name: string
  description?: string | null
  target_date?: string | null
  completion_percent: number
  status: MilestoneStatus
  sort_order: number
}

export interface ConstructionMediaItem {
  id: string
  company_id: string
  construction_update_id: string
  uploaded_by_user_id: string
  storage_backend: string
  original_filename: string
  mime_type: string
  size_bytes: number
  sha256_checksum: string
  created_at: string
}

export interface ConstructionUpdateItem {
  id: string
  company_id: string
  project_id: string
  wing_id: string | null
  milestone_id: string | null
  title: string
  description: string
  update_date: string
  progress_percent: string | number
  submitted_by_user_id: string
  approval_status: ApprovalStatus
  is_published: boolean
  reviewed_by_user_id: string | null
  reviewed_at: string | null
  review_notes: string | null
  media_items: ConstructionMediaItem[]
  created_at: string
  updated_at: string
}

export interface ConstructionUpdateCreatePayload {
  project_id: string
  wing_id?: string | null
  milestone_id?: string | null
  title: string
  description: string
  update_date: string
  progress_percent: number
  publish_immediately: boolean
}

// Phase 4: Bookings & Approvals
export type BookingStatus =
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'REJECTED'
  | 'CANCELLED'
  | 'EXPIRED'

export interface BookingItem {
  id: string
  company_id: string
  booking_reference: string
  customer_id: string
  lead_id: string | null
  property_unit_id: string
  salesperson_id: string
  approved_base_price_snapshot: string | number
  approved_additional_charges_snapshot: string | number
  approved_taxes_snapshot: string | number
  approved_total_price_snapshot: string | number
  pricing_version_snapshot: number
  proposed_price: string | number
  has_price_exception: boolean
  price_variance_amount: string | number
  price_exception_authorized: boolean
  booking_amount: string | number | null
  status: BookingStatus
  reservation_expires_at: string
  requested_at: string
  reviewed_by_user_id: string | null
  reviewed_at: string | null
  review_remarks: string | null
  cancelled_by_user_id: string | null
  cancelled_at: string | null
  created_at: string
  updated_at: string
}

export interface BookingCreatePayload {
  customer_id: string
  property_unit_id: string
  lead_id?: string | null
  proposed_price?: number | null
  booking_amount?: number | null
  reservation_ttl_hours?: number | null
}

// Phase 4: Dashboard & Audit
export interface SalespersonStatsSummary {
  salesperson_id: string
  full_name: string
  email: string
  assigned_leads_total: number
  active_leads: number
  converted_leads: number
  upcoming_follow_ups: number
  overdue_follow_ups: number
  pending_bookings: number
  approved_bookings: number
  booked_property_value_inr: string | number
  collected_revenue_inr: string | number
}

export interface AdminDashboardSummary {
  total_projects: number
  published_projects: number
  total_units: number
  available_units: number
  on_hold_units: number
  reserved_units: number
  booked_units: number
  sold_units: number
  total_customers: number
  active_leads: number
  leads_by_status: Record<string, number>
  upcoming_follow_ups: number
  overdue_follow_ups: number
  pending_booking_approvals: number
  average_construction_progress_percent: string | number
  booked_property_value_inr: string | number
  pending_booking_value_inr: string | number
  requested_booking_amount_inr: string | number
  collected_revenue_inr: string | number
  revenue_classification_note: string
  salesperson_breakdown: SalespersonStatsSummary[]
}

export interface AuditLogItem {
  id: string
  company_id: string | null
  actor_user_id: string | null
  actor_role: string | null
  action: string
  resource_type: string
  resource_id: string | null
  details: Record<string, unknown> | null
  created_at: string
}

// Phase 5: Business Calling, Office Networks & Recordings
export type NetworkType = 'OFFICE_STATIC_IP' | 'OFFICE_CIDR' | 'CORPORATE_VPN'
export type ProviderMode = 'MOCK' | 'EXOTEL'
export type RecordingChannels = 'single' | 'dual'
export type NoticeMode = 'IN_APP_ONLY' | 'EXOTEL_WAIT_URL' | 'EXOTEL_FLOW_GREETING'
export type CallStatus =
  | 'INITIATED'
  | 'QUEUED'
  | 'RINGING'
  | 'SALESPERSON_ANSWERED'
  | 'IN_PROGRESS'
  | 'COMPLETED'
  | 'BUSY'
  | 'NO_ANSWER'
  | 'FAILED'
  | 'CANCELED'
export type RecordingStatus =
  | 'NONE'
  | 'PENDING'
  | 'PROVIDER_READY'
  | 'DOWNLOADING'
  | 'STORED'
  | 'FAILED_DOWNLOAD'
  | 'DELETED'

export interface OfficeNetworkItem {
  id: string
  company_id: string
  label: string
  cidr: string
  network_type: NetworkType
  notes: string | null
  is_active: boolean
  created_by_user_id: string | null
  created_at: string
  updated_at: string
}

export interface OfficeNetworkListResponse {
  items: OfficeNetworkItem[]
  your_detected_ip: string | null
  your_network_authorized: boolean
  matched_network_label: string | null
  forwarded_header_ignored: boolean
  ip_detection_note: string | null
}

export interface EmployeePhoneReadinessItem {
  user_id: string
  full_name: string
  email: string
  role: string
  phone: string | null
  valid: boolean
  reason: string | null
}

export interface TelephonyConfigItem {
  company_id: string
  provider_name: ProviderMode
  is_enabled: boolean
  is_simulation_mode: boolean
  kyc_verified: boolean
  caller_id_number: string | null
  account_sid_ref: string | null
  exotel_subdomain: string
  flow_app_id: string | null
  recording_enabled: boolean
  recording_channels: RecordingChannels
  recording_notice_mode: NoticeMode
  recording_notice_text: string
  retention_days: number
  exotel_credentials_configured: boolean
  exotel_caller_id_configured: boolean
  webhook_security_configured: boolean
  public_webhook_url_configured?: boolean
  provider_disclosure_configured: boolean
  exotel_ready_for_production: boolean
  blocking_reasons: string[]
  provider_notice_limitations: string[]
  employee_phone_readiness: EmployeePhoneReadinessItem[]
  updated_at: string | null
}

export interface TelephonyConfigUpdatePayload {
  provider_name: ProviderMode
  is_enabled: boolean
  kyc_verified: boolean
  caller_id_number?: string | null
  account_sid_ref?: string | null
  exotel_subdomain?: string | null
  flow_app_id?: string | null
  recording_enabled: boolean
  recording_channels: RecordingChannels
  recording_notice_mode: NoticeMode
  recording_notice_text: string
  retention_days: number
}

export interface CallStatusEventItem {
  id: string
  event_source: string
  normalized_status: CallStatus
  raw_status: string | null
  sequence_applied: boolean
  event_timestamp: string | null
  created_at: string
}

export interface CallRecordingSummaryItem {
  id: string
  business_call_id: string
  storage_backend: string
  mime_type: string | null
  size_bytes: number | null
  sha256_checksum: string | null
  duration_seconds: number | null
  recording_channels: RecordingChannels | null
  status: 'PENDING' | 'AVAILABLE' | 'FAILED_DOWNLOAD' | 'DELETED'
  download_attempts: number
  last_error: string | null
  retention_expires_at: string | null
  deleted_at: string | null
  deletion_reason: string | null
  transcription_status: 'PENDING_PHASE_6' | 'NOT_APPLICABLE'
  ai_analysis_status: 'PENDING_PHASE_6' | 'NOT_APPLICABLE'
  created_at: string
  updated_at: string
}

export interface BusinessCallItem {
  id: string
  company_id: string
  employee_id: string
  employee_name: string | null
  customer_id: string
  customer_name: string | null
  lead_id: string | null
  property_unit_id: string | null
  idempotency_key: string | null
  provider_name: ProviderMode
  is_simulated: boolean
  provider_call_sid: string | null
  from_number_masked: string
  to_number_masked: string
  caller_id_number: string | null
  direction: string
  status: CallStatus
  recording_status: RecordingStatus
  consent_notice_status: string
  consent_notice_text: string | null
  salesperson_notice_acknowledged_at: string | null
  verified_network_id: string | null
  verified_client_ip: string | null
  network_verification_status: string
  provider_status_raw: string | null
  failure_reason: string | null
  duration_seconds: number | null
  conversation_duration_seconds: number | null
  deduplicated: boolean
  simulation_disclaimer: string | null
  initiated_at: string
  answered_at: string | null
  ended_at: string | null
  created_at: string
  events: CallStatusEventItem[]
  recording: CallRecordingSummaryItem | null
}

export interface EmployeeCallingSummaryItem {
  employee_id: string
  employee_name: string
  total_calls: number
  connected_calls: number
  failed_or_unanswered: number
  total_conversation_duration_seconds: number
  available_recordings: number
}

export interface CallingSummaryResponse {
  total_calls: number
  connected_calls: number
  failed_and_unanswered_calls: number
  total_conversation_duration_seconds: number
  total_duration_seconds: number
  available_recordings: number
  failed_recording_downloads: number
  simulated_calls: number
  real_calls: number
  employee_breakdown: EmployeeCallingSummaryItem[]
}

// Phase 6.1: Local AI Audio Transcription Studio
export type TranscriptionJobStatus = 'QUEUED' | 'PROCESSING' | 'COMPLETED' | 'FAILED'
export type AudioRecordingStatus = 'AVAILABLE' | 'DELETED' | 'EXPIRED'
export type AudioRecordingSourceType = 'MANUAL_UPLOAD' | 'EXOTEL_RECORDING'
export type TranscriptExportFormat = 'txt' | 'srt' | 'vtt'

export interface TranscriptionSegmentItem {
  id: string
  sequence_index: number
  start_seconds: number
  end_seconds: number
  text: string
  avg_logprob: number | null
  no_speech_prob: number | null
  compression_ratio: number | null
  words_json: Array<{
    start: number
    end: number
    word: string
    probability: number
  }> | null
}

export interface TranscriptionResultItem {
  id: string
  audio_recording_id: string
  transcription_job_id: string
  full_text: string
  detected_language: string | null
  language_probability: number | null
  audio_duration_seconds: number
  model_name: string
  compute_type: string
  processing_duration_seconds: number
  vad_filter_used: boolean
  segment_count: number
  created_at: string
  segments: TranscriptionSegmentItem[]
}

export interface TranscriptionJobItem {
  id: string
  company_id: string
  audio_recording_id: string
  requested_by_user_id: string | null
  status: TranscriptionJobStatus
  attempt_number: number
  max_attempts: number
  worker_id: string | null
  model_name: string
  device: string
  compute_type: string
  requested_language: string
  error_message: string | null
  queued_at: string
  started_at: string | null
  heartbeat_at: string | null
  completed_at: string | null
  processing_duration_seconds: number | null
  created_at: string
  updated_at: string
}

export interface AudioRecordingItem {
  id: string
  company_id: string
  uploaded_by_user_id: string | null
  uploaded_by_name: string | null
  customer_id: string | null
  customer_name: string | null
  employee_id: string | null
  employee_name: string | null
  business_call_id: string | null
  call_recording_id: string | null
  title: string
  source_type: AudioRecordingSourceType
  notes: string | null
  recorded_at: string | null
  consent_confirmed: boolean
  consent_confirmed_at: string | null
  original_filename: string
  mime_type: string
  size_bytes: number
  sha256_checksum: string
  duration_seconds: number
  sample_rate: number | null
  channels: number | null
  status: AudioRecordingStatus
  retention_expires_at: string | null
  deleted_at: string | null
  deletion_reason: string | null
  created_at: string
  updated_at: string
  latest_job: TranscriptionJobItem | null
  detected_language: string | null
  language_probability: number | null
  processing_duration_seconds: number | null
  segment_count: number | null
  diarization_status: DiarizationStatus
  detected_speaker_count: number | null
  possible_additional_speaker: boolean
  latest_diarization_job: SpeakerDiarizationJobItem | null
  analysis_status: AnalysisJobState
  analysis_priority: AnalysisOverallPriority | null
  analysis_findings_count: number | null
  analysis_is_stale: boolean
  latest_analysis_job: ConversationAnalysisJobItem | null
}

export interface AudioRecordingDetailItem extends AudioRecordingItem {
  jobs: TranscriptionJobItem[]
  latest_result: TranscriptionResultItem | null
  diarization_jobs: SpeakerDiarizationJobItem[]
  latest_diarization_result: SpeakerDiarizationResultItem | null
  analysis_jobs: ConversationAnalysisJobItem[]
  latest_analysis_result: ConversationAnalysisResultItem | null
}

export interface TranscriptionOverviewResponse {
  ai_transcription_enabled: boolean
  whisper_model: string
  whisper_device: string
  whisper_compute_type: string
  total_recordings: number
  available_recordings: number
  queued_jobs: number
  processing_jobs: number
  completed_transcriptions: number
  failed_jobs: number
  total_processed_audio_seconds: number
  languages_detected: string[]
  diarization_enabled: boolean
  diarization_model: string
  diarization_completed_count: number
  diarization_active_jobs: number
  ai_analysis_enabled: boolean
  analysis_model: string
  analysis_completed_count: number
  analysis_high_priority_count: number
  analysis_active_jobs: number
}

// Phase 6.2: Local AI Speaker Diarization & Speaker-Attributed Transcripts
export type DiarizationStatus =
  | 'NOT_STARTED'
  | 'QUEUED'
  | 'PROCESSING'
  | 'COMPLETED'
  | 'FAILED'
export type SpeakerRole =
  | 'SALESPERSON'
  | 'CUSTOMER'
  | 'ADDITIONAL_PARTICIPANT'
  | 'UNKNOWN'
export type SpeakerAttributionStatus = 'ASSIGNED' | 'UNCERTAIN'
export type SpeakerTimelineKind = 'REGULAR' | 'EXCLUSIVE'

export interface DiarizationStartPayload {
  auto_speaker_count?: boolean
  expected_speakers?: number | null
  min_speakers?: number | null
  max_speakers?: number | null
}

export interface SpeakerAttributionUpdatePayload {
  assigned_role: SpeakerRole
  display_name?: string | null
  attribution_note?: string | null
}

export interface SpeakerDiarizationJobItem {
  id: string
  company_id: string
  audio_recording_id: string
  transcription_result_id: string | null
  requested_by_user_id: string | null
  status: TranscriptionJobStatus
  attempt_number: number
  max_attempts: number
  worker_id: string | null
  model_name: string
  device: string
  auto_speaker_count: boolean
  expected_speakers: number | null
  min_speakers: number | null
  max_speakers: number | null
  error_message: string | null
  queued_at: string
  started_at: string | null
  heartbeat_at: string | null
  completed_at: string | null
  processing_duration_seconds: number | null
  created_at: string
  updated_at: string
}

export interface DetectedSpeakerItem {
  id: string
  diarization_result_id: string
  audio_recording_id: string
  speaker_label: string
  display_name: string | null
  assigned_role: SpeakerRole
  role_confirmed_by_user_id: string | null
  role_confirmed_at: string | null
  attribution_note: string | null
  total_speaking_seconds: number
  exclusive_speaking_seconds: number
  turn_count: number
  speaking_percentage: number
  is_additional_speaker: boolean
  created_at: string
  updated_at: string
}

export interface SpeakerIntervalItem {
  id: string
  diarization_result_id: string
  detected_speaker_id: string | null
  speaker_label: string
  timeline_kind: SpeakerTimelineKind
  sequence_index: number
  start_seconds: number
  end_seconds: number
  duration_seconds: number
  is_overlapping: boolean
  overlapping_speakers: string[]
}

export interface SpeakerAttributedSegmentItem {
  id: string
  diarization_result_id: string
  transcription_result_id: string | null
  source_transcription_segment_id: string | null
  detected_speaker_id: string | null
  sequence_index: number
  speaker_label: string
  display_name: string | null
  assigned_role: SpeakerRole | null
  attribution_status: SpeakerAttributionStatus
  attribution_confidence: number | null
  overlap_detected: boolean
  split_from_word_timestamps: boolean
  start_seconds: number
  end_seconds: number
  text: string
}

export interface SpeakerDiarizationResultItem {
  id: string
  company_id: string
  audio_recording_id: string
  diarization_job_id: string
  transcription_result_id: string | null
  is_stale_against_transcript: boolean
  model_name: string
  model_attribution: string
  processing_duration_seconds: number
  audio_duration_seconds: number
  detected_speaker_count: number
  expected_speaker_count: number | null
  possible_additional_speaker: boolean
  overlap_segment_count: number
  total_overlap_seconds: number
  total_speech_seconds: number
  overlap_counting_note: string
  summary_metadata_json: Record<string, unknown> | null
  created_at: string
  updated_at: string
  speakers: DetectedSpeakerItem[]
  intervals: SpeakerIntervalItem[]
  attributed_segments: SpeakerAttributedSegmentItem[]
}

export interface RecordingDiarizationWorkspaceResponse {
  audio_recording_id: string
  diarization_enabled: boolean
  status: DiarizationStatus
  latest_job: SpeakerDiarizationJobItem | null
  latest_result: SpeakerDiarizationResultItem | null
}

// Phase 6.3: Local Qwen3 Contextual Conversation Analysis & Human Review
export type AnalysisCategory =
  | 'UNAUTHORIZED_PERSONAL_PAYMENT'
  | 'CONCEALMENT'
  | 'UNOFFICIAL_TRANSACTIONS'
  | 'POTENTIAL_PRICE_MANIPULATION'
  | 'UNAUTHORIZED_COMMITMENTS'

export type AnalysisFindingPriority = 'LOW' | 'MEDIUM' | 'HIGH'
export type AnalysisOverallPriority = 'NONE' | 'LOW' | 'MEDIUM' | 'HIGH'
export type AnalysisResultStatus =
  | 'COMPLETED'
  | 'NEEDS_REVIEW'
  | 'INSUFFICIENT_EVIDENCE'
export type AnalysisJobState =
  | 'NOT_STARTED'
  | 'QUEUED'
  | 'PROCESSING'
  | 'COMPLETED'
  | 'FAILED'
export type FindingReviewStatus =
  | 'PENDING_REVIEW'
  | 'CONFIRMED_POLICY_CONCERN'
  | 'FALSE_POSITIVE'
  | 'INSUFFICIENT_EVIDENCE'
  | 'RESOLVED'

export interface OllamaHealthResponse {
  ai_analysis_enabled: boolean
  reachable: boolean
  model_available: boolean
  model_name: string
  ollama_version: string | null
  model_digest: string | null
  parameter_size: string | null
  quantization_level: string | null
  loaded_in_memory: boolean
  license_summary: string | null
  error: string | null
}

export interface TranscriptCorrectionCreatePayload {
  segment_index: number
  source_transcription_segment_id?: string | null
  corrected_text: string
  correction_reason?: string | null
}

export interface TranscriptCorrectionItem {
  id: string
  audio_recording_id: string
  transcription_result_id: string
  source_transcription_segment_id: string | null
  segment_index: number
  original_text_snapshot: string
  corrected_text: string
  correction_reason: string | null
  is_active: boolean
  corrected_by_user_id: string | null
  created_at: string
}

export interface FindingReviewUpdatePayload {
  review_status: FindingReviewStatus
  admin_review_notes?: string | null
}

export interface ConversationAnalysisJobItem {
  id: string
  company_id: string
  audio_recording_id: string
  transcription_result_id: string | null
  diarization_result_id: string | null
  requested_by_user_id: string | null
  status: AnalysisJobState
  attempt_number: number
  max_attempts: number
  worker_id: string | null
  model_name: string
  rule_version: string
  prompt_version: string
  error_message: string | null
  queued_at: string
  started_at: string | null
  heartbeat_at: string | null
  completed_at: string | null
  processing_duration_seconds: number | null
  created_at: string
  updated_at: string
}

export interface ConversationAnalysisFindingItem {
  id: string
  analysis_result_id: string
  audio_recording_id: string
  category: AnalysisCategory
  review_priority: AnalysisFindingPriority
  detection_source: 'HYBRID' | 'AI_CONTEXTUAL' | 'RULE_VERIFIED'
  evidence_segment_ids: string[]
  evidence_segment_indices: number[]
  exact_quote: string
  highlighted_phrase: string | null
  start_seconds: number
  end_seconds: number
  speaker_label: string
  verified_speaker_role: string | null
  reason: string
  surrounding_context: string
  alternative_interpretation: string
  recommended_action: string
  review_status: FindingReviewStatus
  reviewed_by_user_id: string | null
  reviewed_at: string | null
  admin_review_notes: string | null
  created_at: string
  updated_at: string
}

export interface AnalysisMentionedAmount {
  raw_text: string
  context: string
  segment_index: number
  start_seconds: number
  end_seconds: number
}

export interface AnalysisQualityWarning {
  code: string
  severity: 'WARNING' | 'CRITICAL'
  segment_index: number | null
  message: string
  excerpt: string | null
}

export interface ConversationAnalysisResultItem {
  id: string
  company_id: string
  audio_recording_id: string
  analysis_job_id: string
  transcription_result_id: string | null
  diarization_result_id: string | null
  customer_id: string | null
  employee_id: string | null
  model_name: string
  model_version: string | null
  rule_version: string
  prompt_version: string
  processing_duration_seconds: number
  analysis_status: AnalysisResultStatus
  overall_priority: AnalysisOverallPriority
  analyzed_segment_count: number
  total_segment_count: number
  coverage_ratio: number
  chunk_count: number
  rejected_ungrounded_count: number
  conversation_overview: string
  discussed_requirements: string[]
  mentioned_amounts: AnalysisMentionedAmount[]
  commitments: string[]
  quality_warnings: AnalysisQualityWarning[]
  limitations: string[]
  additional_speaker_notice: boolean
  prompt_injection_detected: boolean
  is_stale: boolean
  stale_reason: string | null
  human_verification_notice: string
  created_at: string
  updated_at: string
  findings: ConversationAnalysisFindingItem[]
}

export interface RecordingAnalysisWorkspaceResponse {
  audio_recording_id: string
  ai_analysis_enabled: boolean
  ollama_status: OllamaHealthResponse
  status: AnalysisJobState
  is_stale: boolean
  stale_reason: string | null
  latest_job: ConversationAnalysisJobItem | null
  latest_result: ConversationAnalysisResultItem | null
  corrections: TranscriptCorrectionItem[]
}
