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
  requirements: string | null
  source: string
  notes: string | null
  contact_consent: boolean
  preferred_channel: PreferredChannel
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
  requirements?: string | null
  source: string
  notes?: string | null
  contact_consent: boolean
  preferred_channel: PreferredChannel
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
