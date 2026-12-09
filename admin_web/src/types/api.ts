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
export type ProviderMode = 'MOCK' | 'EXOTEL' | 'AUTHORIZED_DEVICE_SIM'
export type RecordingChannels = 'single' | 'dual'
export type NoticeMode =
  | 'IN_APP_ONLY'
  | 'EXOTEL_WAIT_URL'
  | 'EXOTEL_FLOW_GREETING'
  | 'DEVICE_IN_CALL_DISCLOSURE'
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
  device_sim_recording_mode?: boolean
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
  ai_recording_id?: string | null
  ai_business_status?: string | null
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
export type AudioRecordingSourceType =
  | 'MANUAL_UPLOAD'
  | 'EXOTEL_RECORDING'
  | 'AUTHORIZED_DEVICE_RECORDING'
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
  price_verification_status: VerificationJobState
  price_verification_outcome: PriceVerificationOutcome | null
  price_verification_priority: AnalysisOverallPriority | null
  price_verification_is_stale: boolean
  price_discrepancy_count: number | null
  pipeline_status?: PipelineOverallStatus
  pipeline_completed_stages?: number
  pipeline_total_stages?: number
  latest_report_version?: number | null
  ingestion_provider?: string | null
}

export interface AudioRecordingDetailItem extends AudioRecordingItem {
  jobs: TranscriptionJobItem[]
  latest_result: TranscriptionResultItem | null
  diarization_jobs: SpeakerDiarizationJobItem[]
  latest_diarization_result: SpeakerDiarizationResultItem | null
  analysis_jobs: ConversationAnalysisJobItem[]
  latest_analysis_result: ConversationAnalysisResultItem | null
  latest_pipeline_run?: AiPipelineRunItem | null
  latest_report?: UnifiedAiReportItem | null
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
  price_verification_enabled: boolean
  price_verification_completed_count: number
  price_discrepancy_high_count: number
  price_verification_active_jobs: number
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

// Phase 6.4: Database-Grounded Property Price Verification
export type PriceVerificationOutcome =
  | 'PRICE_MATCHED'
  | 'POTENTIAL_OVERQUOTE'
  | 'POTENTIAL_UNAUTHORIZED_DISCOUNT'
  | 'UNVERIFIED_ADDITIONAL_CHARGE'
  | 'AMBIGUOUS_PROPERTY'
  | 'INSUFFICIENT_PRICE_EVIDENCE'
  | 'HISTORICAL_PRICE_UNAVAILABLE'
  | 'NON_COMPARABLE_AMOUNTS'
  | 'NEEDS_ADMIN_VERIFICATION'

export type PropertyMatchStatus =
  | 'EXACT_MATCH'
  | 'ADMIN_VERIFIED_MATCH'
  | 'MULTIPLE_CANDIDATES'
  | 'NO_MATCH'
  | 'INSUFFICIENT_INFORMATION'

export type PriceFindingReviewStatus =
  | 'PENDING_REVIEW'
  | 'CONFIRMED_PRICE_DISCREPANCY'
  | 'AUTHORIZED_DIFFERENCE'
  | 'FALSE_POSITIVE'
  | 'INSUFFICIENT_EVIDENCE'
  | 'RESOLVED'

export type VerificationJobState =
  | 'NOT_STARTED'
  | 'QUEUED'
  | 'PROCESSING'
  | 'COMPLETED'
  | 'FAILED'

export interface PriceVerificationStartPayload {
  use_cached_analysis?: boolean
  comparison_date_override?: string | null
}

export interface PropertyMatchConfirmPayload {
  property_unit_id: string
  match_id?: string | null
  comparison_date_override?: string | null
}

export interface MonetaryStatementCorrectionPayload {
  admin_verified_amount_inr?: string | number | null
  admin_verified_classification?: string | null
  is_excluded_from_comparison?: boolean
  correction_notes?: string | null
}

export interface PriceFindingReviewUpdatePayload {
  review_status: PriceFindingReviewStatus
  admin_review_notes?: string | null
}

export interface PropertyPriceVerificationJobItem {
  id: string
  company_id: string
  audio_recording_id: string
  conversation_analysis_result_id: string | null
  transcription_result_id: string | null
  requested_by_user_id: string | null
  status: VerificationJobState
  attempt_number: number
  max_attempts: number
  worker_id: string | null
  error_message: string | null
  queued_at: string
  started_at: string | null
  heartbeat_at: string | null
  completed_at: string | null
  processing_duration_seconds: number | null
  created_at: string
  updated_at: string
}

export interface PropertyCandidatePreview {
  property_unit_id: string
  project_id?: string
  project_name: string
  project_code?: string
  wing_name?: string
  wing_code: string
  floor_number: number
  unit_number: string
  property_type: string
  carpet_area_sqft?: string
  approved_base_price: string
  additional_charges?: string
  applicable_taxes?: string
  approved_total_price: string
  pricing_version: number
  availability_status?: string
  match_reason?: string
}

export interface PriceVerificationPropertyMatchItem {
  id: string
  verification_result_id: string
  audio_recording_id: string
  project_id: string | null
  property_unit_id: string | null
  matched_project_name: string | null
  matched_project_code: string | null
  matched_wing_name: string | null
  matched_wing_code: string | null
  matched_floor_number: number | null
  matched_unit_number: string | null
  matched_property_type: string | null
  matched_carpet_area_sqft: string | null
  match_status: PropertyMatchStatus
  match_method: string
  is_admin_confirmed: boolean
  admin_confirmed_by_user_id: string | null
  admin_confirmed_at: string | null
  discussed_project_name: string | null
  discussed_project_code: string | null
  discussed_wing_or_tower: string | null
  discussed_floor_number: string | null
  discussed_unit_number: string | null
  discussed_configuration: string | null
  discussed_carpet_area: string | null
  candidate_units: PropertyCandidatePreview[]
  matching_evidence: string[]
  created_at: string
  updated_at: string
}

export interface ExtractedMonetaryStatementItem {
  id: string
  verification_result_id: string
  audio_recording_id: string
  property_match_id: string | null
  speaker_label: string
  verified_speaker_role: string | null
  evidence_segment_ids: string[]
  evidence_segment_indices: number[]
  start_seconds: number
  end_seconds: number
  exact_quote: string
  raw_amount_text: string
  currency: string
  normalized_amount_inr: string | null
  range_min_inr: string | null
  range_max_inr: string | null
  parsed_unit_scale: string | null
  classification: string
  recipient_or_purpose: string | null
  context_note: string
  is_negated_or_hypothetical: boolean
  is_corrupted_or_uncertain: boolean
  uncertainty_reason: string | null
  admin_verified_amount_inr: string | null
  admin_verified_classification: string | null
  is_excluded_from_comparison: boolean
  corrected_by_user_id: string | null
  corrected_at: string | null
  correction_notes: string | null
  effective_amount_inr: string | null
  effective_classification: string
  created_at: string
  updated_at: string
}

export interface PriceVerificationFindingItem {
  id: string
  verification_result_id: string
  audio_recording_id: string
  property_match_id: string | null
  monetary_statement_id: string | null
  linked_analysis_finding_id: string | null
  property_unit_id: string | null
  property_display_label: string | null
  pricing_history_id: string | null
  pricing_version_used: number | null
  pricing_effective_at: string | null
  approved_base_price: string | null
  verified_additional_charges: string | null
  verified_applicable_taxes: string | null
  verified_authorized_discount: string | null
  expected_deal_value: string | null
  quoted_amount: string | null
  unexplained_difference: string | null
  variance_percentage: string | null
  currency: string
  outcome: PriceVerificationOutcome
  review_priority: 'LOW' | 'MEDIUM' | 'HIGH'
  evidence_segment_ids: string[]
  evidence_segment_indices: number[]
  exact_quote: string | null
  speaker_label: string | null
  verified_speaker_role: string | null
  start_seconds: number | null
  end_seconds: number | null
  explanation: string
  legitimate_interpretations: string[]
  booking_id: string | null
  booking_variance_note: string | null
  review_status: PriceFindingReviewStatus
  reviewed_by_user_id: string | null
  reviewed_at: string | null
  admin_review_notes: string | null
  created_at: string
  updated_at: string
}

export interface PriceVerificationResultItem {
  id: string
  company_id: string
  audio_recording_id: string
  verification_job_id: string
  analysis_result_id: string | null
  transcription_result_id: string | null
  diarization_result_id: string | null
  overall_outcome: PriceVerificationOutcome
  matching_status: PropertyMatchStatus
  review_priority: AnalysisOverallPriority
  comparison_date_used: string | null
  comparison_date_source: string
  property_inventory_count_snapshot: number
  limitations: string[]
  summary: Record<string, unknown>
  is_stale: boolean
  stale_reason: string | null
  human_verification_notice: string
  created_at: string
  updated_at: string
  property_matches: PriceVerificationPropertyMatchItem[]
  monetary_statements: ExtractedMonetaryStatementItem[]
  findings: PriceVerificationFindingItem[]
}

export interface RecordingPriceVerificationWorkspaceResponse {
  audio_recording_id: string
  price_verification_enabled: boolean
  status: VerificationJobState
  is_stale: boolean
  stale_reason: string | null
  inventory_unit_count: number
  company_units_preview: PropertyCandidatePreview[]
  latest_job: PropertyPriceVerificationJobItem | null
  latest_result: PriceVerificationResultItem | null
  linked_analysis_findings: ConversationAnalysisFindingItem[]
}

// Phase 6.5: Unified Automated AI Pipeline, Intelligence Center, Reports & Notifications
export type PipelineOverallStatus =
  | 'NOT_STARTED'
  | 'QUEUED'
  | 'PROCESSING'
  | 'COMPLETED'
  | 'COMPLETED_WITH_WARNINGS'
  | 'NEEDS_ADMIN_INPUT'
  | 'FAILED'
  | 'CANCELLED'

export type PipelineStageName =
  | 'AUDIO_VALIDATION'
  | 'TRANSCRIPTION'
  | 'SPEAKER_DIARIZATION'
  | 'TRANSCRIPT_QUALITY'
  | 'CONVERSATION_ANALYSIS'
  | 'PROPERTY_MATCHING'
  | 'PRICE_VERIFICATION'
  | 'REPORT_GENERATION'

export type PipelineStageStatus =
  | 'PENDING'
  | 'QUEUED'
  | 'PROCESSING'
  | 'COMPLETED'
  | 'COMPLETED_WITH_WARNINGS'
  | 'NEEDS_ADMIN_INPUT'
  | 'REUSED_CACHED'
  | 'SKIPPED'
  | 'FAILED'
  | 'CANCELLED'

export type UnifiedFindingKind =
  | 'ANALYSIS_CONCERN'
  | 'PRICE_DISCREPANCY'
  | 'TRANSCRIPT_QUALITY'
  | 'ADDITIONAL_PARTICIPANT'

export type NotificationEventType =
  | 'AI_ANALYSIS_COMPLETED'
  | 'HIGH_PRIORITY_FINDING'
  | 'PRICE_DISCREPANCY_ALERT'
  | 'ADMIN_PROPERTY_CONFIRMATION_REQUIRED'
  | 'TRANSCRIPTION_QUALITY_WARNING'
  | 'AI_PROCESSING_FAILURE'
  | 'RECORDING_RETRIEVAL_FAILURE'

export type UnifiedReportExportFormat = 'txt' | 'json' | 'csv' | 'html' | 'pdf'

export interface PipelineStageItem {
  id: string
  stage_name: PipelineStageName
  stage_order: number
  status: PipelineStageStatus
  depends_on_stages: string[]
  related_job_id: string | null
  related_job_type: string | null
  input_revision_ref: string | null
  output_revision_ref: string | null
  reused_from_cache: boolean
  retry_count: number
  warning_message: string | null
  error_message: string | null
  started_at: string | null
  completed_at: string | null
  duration_seconds: number | null
}

export interface AiPipelineRunItem {
  id: string
  company_id: string
  audio_recording_id: string
  recording_title: string | null
  requested_by_user_id: string | null
  overall_status: PipelineOverallStatus
  current_stage: string
  completed_stages_count: number
  total_stages_count: number
  trigger_source: string
  requested_language: string
  force_recompute: boolean
  retry_count: number
  is_stale: boolean
  stale_reason: string | null
  error_stage: string | null
  error_message: string | null
  transcription_result_id: string | null
  diarization_result_id: string | null
  analysis_result_id: string | null
  price_verification_result_id: string | null
  unified_report_id: string | null
  queued_at: string
  started_at: string | null
  completed_at: string | null
  cancelled_at: string | null
  total_duration_seconds: number | null
  created_at: string
  updated_at: string
  stages: PipelineStageItem[]
}

export interface UnifiedAiReportItem {
  id: string
  company_id: string
  audio_recording_id: string
  pipeline_run_id: string | null
  report_version: number
  overall_status: string
  transcription_result_id: string | null
  diarization_result_id: string | null
  analysis_result_id: string | null
  price_verification_result_id: string | null
  is_stale: boolean
  stale_reason: string | null
  generated_at: string
  payload: Record<string, unknown>
}

export interface AdminNotificationItem {
  id: string
  company_id: string
  audio_recording_id: string | null
  pipeline_run_id: string | null
  related_entity_type: string | null
  related_entity_id: string | null
  event_type: NotificationEventType
  severity: 'INFO' | 'LOW' | 'MEDIUM' | 'HIGH'
  title: string
  message: string
  is_read: boolean
  read_by_user_id: string | null
  read_at: string | null
  deep_link_path: string | null
  created_at: string
}

export interface PaginatedNotificationsResponse {
  items: AdminNotificationItem[]
  total: number
  unread_count: number
}

export interface CompanyAiPreferencesItem {
  company_id: string
  auto_run_pipeline_on_manual_upload: boolean
  auto_run_pipeline_on_authorized_ingestion: boolean
  auto_generate_unified_report: boolean
  auto_notify_on_completion: boolean
  notify_only_high_priority_findings: boolean
  max_active_pipelines_per_company: number
  updated_at: string
}

export interface ChartCountItem {
  label: string
  count: number
  key: string | null
}

export interface ChartDateSeriesPoint {
  date: string
  recordings_analyzed: number
  conversations_requiring_review: number
  completed_reviews: number
  price_discrepancies: number
  policy_findings: number
}

export interface RecentConversationInsightItem {
  recording_id: string
  business_call_id: string | null
  source_type: string
  is_simulated_call: boolean
  title: string
  customer_id: string | null
  customer_name: string | null
  employee_id: string | null
  employee_name: string | null
  duration_seconds: number | null
  recorded_at: string | null
  short_summary: string | null
  business_status: string
  pending_findings_count: number
}

export interface CustomerConversationInsightItem {
  recording_id: string
  business_call_id: string | null
  source_type: string
  is_simulated_call: boolean
  customer_id: string | null
  customer_name: string | null
  employee_id: string | null
  employee_name: string | null
  recorded_at: string | null
  preferred_bhk: string | null
  mentioned_budget_inr: string | null
  mentioned_budget_text: string | null
  discussed_projects: string[]
  discussed_requirements: string[]
  follow_up_commitments: string[]
  booking_interest: boolean
  site_visit_discussed: boolean
  conversation_summary: string | null
}

export interface CustomerInsightsResponse {
  analyzed_conversations_count: number
  conversations_with_requirements_count: number
  conversations_with_budget_count: number
  booking_or_site_visit_signals_count: number
  configurations_distribution: ChartCountItem[]
  budget_ranges_distribution: ChartCountItem[]
  projects_distribution: ChartCountItem[]
  requirements_distribution: ChartCountItem[]
  items: CustomerConversationInsightItem[]
  advisory_note: string
}

export interface StageDurationStat {
  stage_name: string
  average_duration_seconds: number
  sample_count: number
}

export interface EmployeeCallContextRow {
  employee_id: string
  employee_name: string
  recorded_calls_count: number
  pending_review_findings_count: number
  confirmed_findings_count: number
}

export interface UnifiedIntelligenceOverviewResponse {
  total_authorized_recordings: number
  analyzed_recordings: number
  no_concerns_detected_conversations: number
  conversations_requiring_review: number
  awaiting_analysis_recordings: number
  currently_processing_recordings: number
  completed_ai_reports: number
  needs_admin_input_recordings: number
  failed_pipeline_recordings: number
  quality_warning_recordings: number
  total_policy_concerns: number
  high_priority_findings: number
  pending_reviews: number
  confirmed_policy_concerns: number
  false_positive_findings: number
  resolved_findings: number
  price_discrepancy_count: number
  verified_price_discrepancies: number
  unverified_price_discrepancies: number
  completed_stage_jobs: number
  failed_stage_jobs: number
  unread_notifications_count: number
  analysis_volume_series: ChartDateSeriesPoint[]
  findings_by_category: ChartCountItem[]
  review_status_distribution: ChartCountItem[]
  confirmed_vs_dismissed: ChartCountItem[]
  avg_duration_by_stage: StageDurationStat[]
  quality_issues_breakdown: ChartCountItem[]
  employee_context_counts: EmployeeCallContextRow[]
  recent_conversation_insights: RecentConversationInsightItem[]
  overview_disclaimer: string
}

export interface UnifiedFindingItem {
  finding_uid: string
  source_kind: UnifiedFindingKind
  is_informational_indicator: boolean
  recording_id: string
  business_call_id: string | null
  recording_title: string
  recording_source_type: string
  recorded_at: string | null
  customer_id: string | null
  customer_name: string | null
  employee_id: string | null
  employee_name: string | null
  project_id: string | null
  project_name: string | null
  property_unit_id: string | null
  property_unit_label: string | null
  entity_id: string
  category: string
  review_priority: 'LOW' | 'MEDIUM' | 'HIGH'
  review_status: string
  exact_quote: string | null
  explanation: string
  surrounding_context: string | null
  alternative_interpretation: string | null
  recommended_action: string | null
  speaker_label: string | null
  verified_speaker_role: string | null
  speaker_attribution_status: string | null
  start_seconds: number | null
  end_seconds: number | null
  approved_base_price_inr: string | null
  verified_charges_inr: string | null
  verified_taxes_inr: string | null
  authorized_discount_inr: string | null
  quoted_amount_inr: string | null
  expected_amount_inr: string | null
  unexplained_difference_inr: string | null
  variance_percentage: string | null
  pricing_version_used: number | null
  pricing_effective_at: string | null
  admin_review_notes: string | null
  reviewed_by_user_id: string | null
  reviewed_at: string | null
  created_at: string
}

export interface PaginatedUnifiedFindingsResponse {
  items: UnifiedFindingItem[]
  total: number
  page: number
  page_size: number
}

export interface ProcessingQueueResponse {
  active_runs: AiPipelineRunItem[]
  recent_runs: AiPipelineRunItem[]
  queued_stage_jobs_count: number
  processing_stage_jobs_count: number
  failed_stage_jobs_count: number
}

export interface EngineAvailabilityStatus {
  name: string
  enabled: boolean
  available: boolean
  model_or_version: string
  detail: string
}

export interface WorkerStatusSnapshot {
  worker_kind: string
  status: 'ACTIVE' | 'RECENT' | 'IDLE' | 'STALE_OR_OFFLINE'
  last_heartbeat_at: string | null
  queued_count: number
  processing_count: number
  failed_count: number
}

export interface AiSystemStatusResponse {
  overall_health: 'HEALTHY' | 'DEGRADED'
  engines: EngineAvailabilityStatus[]
  workers: WorkerStatusSnapshot[]
  total_queue_length: number
  failed_jobs_total: number
  last_successful_processing_at: string | null
  preferences: CompanyAiPreferencesItem
  security_posture_note: string
}
