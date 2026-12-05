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

export interface HealthResponse {
  status: string
  service: string
}

export interface ReadinessResponse {
  status: string
  service: string
  database: string
}
