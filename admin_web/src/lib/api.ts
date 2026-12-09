import type {
  ActivationResponse,
  ActivationTokenIssueResponse,
  ActivationTokenValidateResponse,
  AdminDashboardSummary,
  AdminNotificationItem,
  AiPipelineRunItem,
  AiSystemStatusResponse,
  ApprovalStatus,
  AudioRecordingDetailItem,
  AudioRecordingItem,
  AuditLogItem,
  AuthenticatedUser,
  AvailabilityStatus,
  BookingCreatePayload,
  BookingItem,
  BookingStatus,
  BusinessCallItem,
  CallingSummaryResponse,
  CallRecordingSummaryItem,
  CallStatus,
  CompanyAiPreferencesItem,
  ConstructionMediaItem,
  ConversationAnalysisFindingItem,
  ConversationAnalysisJobItem,
  DetectedSpeakerItem,
  DiarizationStartPayload,
  FindingReviewUpdatePayload,
  NetworkType,
  OfficeNetworkItem,
  OfficeNetworkListResponse,
  OllamaHealthResponse,
  PaginatedNotificationsResponse,
  PaginatedUnifiedFindingsResponse,
  PipelineStageName,
  ProcessingQueueResponse,
  RecordingAnalysisWorkspaceResponse,
  RecordingDiarizationWorkspaceResponse,
  RecordingStatus,
  SpeakerAttributionUpdatePayload,
  SpeakerDiarizationJobItem,
  SpeakerDiarizationResultItem,
  SpeakerIntervalItem,
  SpeakerTimelineKind,
  TelephonyConfigItem,
  TelephonyConfigUpdatePayload,
  UnifiedAiReportItem,
  UnifiedIntelligenceOverviewResponse,
  UnifiedReportExportFormat,
  ConstructionStatus,
  ConstructionUpdateCreatePayload,
  ConstructionUpdateItem,
  CustomerCreatePayload,
  CustomerItem,
  CustomerUpdatePayload,
  EmployeeCreatePayload,
  EmployeeCreateResponse,
  EmployeeItem,
  FloorItem,
  HealthResponse,
  LeadActivityItem,
  LeadCreatePayload,
  LeadDetailItem,
  LeadItem,
  LeadPriority,
  LeadStatus,
  MilestoneCreatePayload,
  MilestoneItem,
  MilestoneStatus,
  MonetaryStatementCorrectionPayload,
  PaginatedResponse,
  PriceFindingReviewUpdatePayload,
  PriceVerificationFindingItem,
  PriceVerificationResultItem,
  PriceVerificationStartPayload,
  ProjectAssignmentItem,
  ProjectCreatePayload,
  ProjectItem,
  ProjectStatus,
  ProjectUpdatePayload,
  PropertyMatchConfirmPayload,
  PropertyPriceHistoryItem,
  PropertyPriceUpdatePayload,
  PropertyPriceVerificationJobItem,
  PropertyUnitCreatePayload,
  PropertyUnitItem,
  PropertyUnitUpdatePayload,
  ReadinessResponse,
  RecordingPriceVerificationWorkspaceResponse,
  SalespersonStatsSummary,
  TokenResponse,
  TranscriptCorrectionCreatePayload,
  TranscriptCorrectionItem,
  TranscriptExportFormat,
  TranscriptionJobItem,
  TranscriptionOverviewResponse,
  TranscriptionResultItem,
  TranscriptionSegmentItem,
  WingItem,
} from '../types/api'

function resolveApiBaseUrl(): string {
  const configured = (
    import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
  )
    .trim()
    .replace(/\/+$/, '')

  if (import.meta.env.PROD) {
    const parsed = new URL(configured)
    if (parsed.protocol !== 'https:') {
      throw new Error(
        'Production web builds require an HTTPS API endpoint (VITE_API_BASE_URL).',
      )
    }
  }
  return configured
}

export const API_BASE_URL = resolveApiBaseUrl()

export class ApiError extends Error {
  status: number
  code?: string

  constructor(status: number, message: string, code?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

let inMemoryAccessToken: string | null = null
let refreshInFlight: Promise<TokenResponse | null> | null = null
let sessionExpiredHandler: ((reason?: string) => void) | null = null

export function registerSessionExpiredHandler(
  handler: ((reason?: string) => void) | null,
): void {
  sessionExpiredHandler = handler
}

export function clearInMemoryToken(): void {
  inMemoryAccessToken = null
}

function getCookie(name: string): string | null {
  const prefix = `${encodeURIComponent(name)}=`
  for (const part of document.cookie.split(';')) {
    const trimmed = part.trim()
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length))
    }
  }
  return null
}

async function parseErrorMessage(response: Response): Promise<string> {
  if (response.status >= 500) {
    return 'Something went wrong. Please try again.'
  }
  try {
    const data = (await response.json()) as { detail?: unknown }
    if (typeof data.detail === 'string' && data.detail.trim()) {
      const lower = data.detail.toLowerCase()
      if (lower.includes('cross-tenant') || lower.includes('tenant isolation')) {
        return 'You do not have permission to access this information.'
      }
      return data.detail
    }
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      const first = data.detail[0] as { msg?: string }
      if (first?.msg) return first.msg
    }
  } catch {
    // Non-JSON error body
  }
  if (response.status === 403) {
    return 'You do not have permission to access this information.'
  }
  if (response.status === 404) {
    return 'The requested record could not be found.'
  }
  return 'Unable to complete this request. Please try again.'
}

export async function refreshWebSession(): Promise<TokenResponse | null> {
  if (refreshInFlight) {
    return refreshInFlight
  }

  refreshInFlight = (async () => {
    const csrfToken = getCookie('bg_csrf_token')
    if (!csrfToken) {
      inMemoryAccessToken = null
      return null
    }

    const response = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRF-Token': csrfToken,
      },
      body: JSON.stringify({}),
    })

    if (!response.ok) {
      inMemoryAccessToken = null
      return null
    }

    const data = (await response.json()) as TokenResponse
    if (data.user.role !== 'ADMIN') {
      inMemoryAccessToken = null
      return null
    }
    inMemoryAccessToken = data.access_token
    return data
  })().finally(() => {
    refreshInFlight = null
  })

  return refreshInFlight
}

interface RequestOptions extends Omit<RequestInit, 'headers'> {
  headers?: Record<string, string>
  skipAuth?: boolean
  retryOnUnauthorized?: boolean
}

async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const {
    skipAuth = false,
    retryOnUnauthorized = true,
    headers = {},
    ...rest
  } = options

  const requestHeaders: Record<string, string> = {
    Accept: 'application/json',
    ...headers,
  }
  if (rest.body && !requestHeaders['Content-Type']) {
    requestHeaders['Content-Type'] = 'application/json'
  }
  if (!skipAuth && inMemoryAccessToken) {
    requestHeaders.Authorization = `Bearer ${inMemoryAccessToken}`
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    credentials: 'include',
    headers: requestHeaders,
  })

  if (response.status === 401 && !skipAuth && retryOnUnauthorized) {
    const refreshed = await refreshWebSession()
    if (refreshed) {
      return apiRequest<T>(path, {
        ...options,
        retryOnUnauthorized: false,
      })
    }
    inMemoryAccessToken = null
    sessionExpiredHandler?.('Your session has expired. Please sign in again.')
  }

  if (!response.ok) {
    const message = await parseErrorMessage(response)
    if (response.status === 403 && !skipAuth && message.toLowerCase().includes('disabled')) {
      inMemoryAccessToken = null
      sessionExpiredHandler?.('Your account has been disabled by an administrator.')
    }
    throw new ApiError(response.status, message)
  }

  if (response.status === 204) {
    return undefined as T
  }
  return (await response.json()) as T
}

export const authApi = {
  async login(email: string, password: string): Promise<TokenResponse> {
    const data = await apiRequest<TokenResponse>('/api/v1/auth/login', {
      method: 'POST',
      skipAuth: true,
      body: JSON.stringify({
        email: email.trim(),
        password,
        client_type: 'WEB_ADMIN',
      }),
    })
    if (data.user.role !== 'ADMIN') {
      inMemoryAccessToken = null
      throw new ApiError(
        403,
        'Web admin portal access is restricted to administrators.',
      )
    }
    inMemoryAccessToken = data.access_token
    return data
  },

  async me(): Promise<AuthenticatedUser> {
    return apiRequest<AuthenticatedUser>('/api/v1/auth/me', { method: 'GET' })
  },

  async logout(): Promise<void> {
    const csrfToken = getCookie('bg_csrf_token')
    try {
      await apiRequest<{ message: string }>('/api/v1/auth/logout', {
        method: 'POST',
        retryOnUnauthorized: false,
        headers: csrfToken ? { 'X-CSRF-Token': csrfToken } : {},
        body: JSON.stringify({ revoke_all: true }),
      })
    } catch {
      // Clear local session state even if token already expired
    } finally {
      inMemoryAccessToken = null
    }
  },

  async changePassword(
    currentPassword: string,
    newPassword: string,
  ): Promise<{ message: string }> {
    const res = await apiRequest<{ message: string }>(
      '/api/v1/auth/change-password',
      {
        method: 'POST',
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      },
    )
    inMemoryAccessToken = null
    return res
  },

  validateActivationToken(token: string): Promise<ActivationTokenValidateResponse> {
    const qs = buildQuery({ token })
    return apiRequest<ActivationTokenValidateResponse>(
      `/api/v1/auth/activate/validate${qs}`,
      { method: 'GET', skipAuth: true },
    )
  },

  activateAccount(token: string, password: string): Promise<ActivationResponse> {
    return apiRequest<ActivationResponse>('/api/v1/auth/activate', {
      method: 'POST',
      skipAuth: true,
      body: JSON.stringify({ token: token.trim(), password }),
    })
  },
}

export const employeesApi = {
  list(params?: {
    status?: string
    role?: string
  }): Promise<EmployeeItem[]> {
    const query = new URLSearchParams()
    if (params?.status) query.set('status', params.status)
    if (params?.role) query.set('role', params.role)
    const qs = query.toString()
    return apiRequest<EmployeeItem[]>(
      `/api/v1/employees${qs ? `?${qs}` : ''}`,
      { method: 'GET' },
    )
  },

  create(payload: EmployeeCreatePayload): Promise<EmployeeCreateResponse> {
    return apiRequest<EmployeeCreateResponse>('/api/v1/employees', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  updateStatus(
    employeeId: string,
    status: 'ACTIVE' | 'DISABLED',
  ): Promise<EmployeeItem> {
    return apiRequest<EmployeeItem>(
      `/api/v1/employees/${employeeId}/status`,
      {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      },
    )
  },

  regenerateActivationToken(
    employeeId: string,
  ): Promise<ActivationTokenIssueResponse> {
    return apiRequest<ActivationTokenIssueResponse>(
      `/api/v1/employees/${employeeId}/activation-token/regenerate`,
      { method: 'POST' },
    )
  },

  revokeActivationToken(employeeId: string): Promise<{ message: string }> {
    return apiRequest<{ message: string }>(
      `/api/v1/employees/${employeeId}/activation-token/revoke`,
      { method: 'POST' },
    )
  },

  updatePhone(employeeId: string, phone: string | null): Promise<EmployeeItem> {
    return apiRequest<EmployeeItem>(`/api/v1/employees/${employeeId}/phone`, {
      method: 'PATCH',
      body: JSON.stringify({ phone }),
    })
  },
}

export const systemApi = {
  health(signal?: AbortSignal): Promise<HealthResponse> {
    return fetch(`${API_BASE_URL}/api/v1/health`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal,
    }).then(async (res) => {
      if (!res.ok) throw new ApiError(res.status, 'Health check failed')
      return (await res.json()) as HealthResponse
    })
  },

  readiness(signal?: AbortSignal): Promise<ReadinessResponse> {
    return fetch(`${API_BASE_URL}/api/v1/health/ready`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal,
    }).then(async (res) => {
      if (!res.ok) throw new ApiError(res.status, 'Database unavailable')
      return (await res.json()) as ReadinessResponse
    })
  },
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') {
      query.set(key, String(value))
    }
  }
  const serialized = query.toString()
  return serialized ? `?${serialized}` : ''
}

async function fetchAuthorizedBlobUrl(
  path: string,
  retryOnUnauthorized = true,
): Promise<string> {
  const headers: Record<string, string> = {}
  if (inMemoryAccessToken) {
    headers.Authorization = `Bearer ${inMemoryAccessToken}`
  }
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'GET',
    credentials: 'include',
    headers,
  })
  if (response.status === 401 && retryOnUnauthorized) {
    const refreshed = await refreshWebSession()
    if (refreshed) {
      return fetchAuthorizedBlobUrl(path, false)
    }
    inMemoryAccessToken = null
    sessionExpiredHandler?.('Your session has expired. Please sign in again.')
  }
  if (!response.ok) {
    throw new ApiError(response.status, await parseErrorMessage(response))
  }
  const blob = await response.blob()
  return URL.createObjectURL(blob)
}

function uploadMultipartWithProgress<T>(
  path: string,
  file: File,
  onProgress?: (percent: number) => void,
  retryOnUnauthorized = true,
): Promise<T> {
  const buildFormData = () => {
    const fd = new FormData()
    fd.append('file', file)
    return fd
  }
  return uploadFormDataWithProgress<T>(
    path,
    buildFormData,
    onProgress,
    retryOnUnauthorized,
  )
}

function uploadFormDataWithProgress<T>(
  path: string,
  buildFormData: () => FormData,
  onProgress?: (percent: number) => void,
  retryOnUnauthorized = true,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_BASE_URL}${path}`)
    xhr.withCredentials = true
    if (inMemoryAccessToken) {
      xhr.setRequestHeader('Authorization', `Bearer ${inMemoryAccessToken}`)
    }
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100))
      }
    }
    xhr.onload = async () => {
      if (xhr.status === 401 && retryOnUnauthorized) {
        try {
          const refreshed = await refreshWebSession()
          if (refreshed) {
            const retried = await uploadFormDataWithProgress<T>(
              path,
              buildFormData,
              onProgress,
              false,
            )
            resolve(retried)
            return
          }
        } catch (err) {
          reject(err)
          return
        }
        inMemoryAccessToken = null
        sessionExpiredHandler?.('Your session has expired. Please sign in again.')
      }

      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as T)
        } catch {
          reject(new ApiError(500, 'Invalid JSON response from server upload.'))
        }
        return
      }

      let message = `Upload failed (${xhr.status})`
      try {
        const parsed = JSON.parse(xhr.responseText) as { detail?: unknown }
        if (typeof parsed.detail === 'string') {
          message = parsed.detail
        }
      } catch {
        // Use fallback message
      }
      reject(new ApiError(xhr.status, message))
    }
    xhr.onerror = () => reject(new ApiError(503, 'Network error during file upload.'))
    xhr.send(buildFormData())
  })
}

async function downloadAuthorizedFile(
  path: string,
  fallbackFilename: string,
  retryOnUnauthorized = true,
): Promise<void> {
  const headers: Record<string, string> = {}
  if (inMemoryAccessToken) {
    headers.Authorization = `Bearer ${inMemoryAccessToken}`
  }
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'GET',
    credentials: 'include',
    headers,
  })
  if (response.status === 401 && retryOnUnauthorized) {
    const refreshed = await refreshWebSession()
    if (refreshed) {
      return downloadAuthorizedFile(path, fallbackFilename, false)
    }
    inMemoryAccessToken = null
    sessionExpiredHandler?.('Your session has expired. Please sign in again.')
  }
  if (!response.ok) {
    throw new ApiError(response.status, await parseErrorMessage(response))
  }

  const disposition = response.headers.get('Content-Disposition') || ''
  const match = disposition.match(/filename="?([^";]+)"?/i)
  const resolvedName = match?.[1] || fallbackFilename

  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = resolvedName
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const projectsApi = {
  list(params?: {
    include_archived?: boolean
    assigned_only?: boolean
    status?: ProjectStatus
    project_type?: string
    city?: string
    search?: string
    page?: number
    page_size?: number
  }): Promise<PaginatedResponse<ProjectItem>> {
    const qs = buildQuery({
      include_archived: params?.include_archived,
      assigned_only: params?.assigned_only,
      status: params?.status,
      project_type: params?.project_type,
      city: params?.city,
      search: params?.search,
      page: params?.page ?? 1,
      page_size: params?.page_size ?? 20,
    })
    return apiRequest<PaginatedResponse<ProjectItem>>(`/api/v1/projects${qs}`, {
      method: 'GET',
    })
  },

  get(projectId: string): Promise<ProjectItem> {
    return apiRequest<ProjectItem>(`/api/v1/projects/${projectId}`, { method: 'GET' })
  },

  create(payload: ProjectCreatePayload): Promise<ProjectItem> {
    return apiRequest<ProjectItem>('/api/v1/projects', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  update(projectId: string, payload: ProjectUpdatePayload): Promise<ProjectItem> {
    return apiRequest<ProjectItem>(`/api/v1/projects/${projectId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },

  archive(projectId: string): Promise<ProjectItem> {
    return apiRequest<ProjectItem>(`/api/v1/projects/${projectId}/archive`, {
      method: 'POST',
    })
  },

  listWings(projectId: string): Promise<WingItem[]> {
    return apiRequest<WingItem[]>(`/api/v1/projects/${projectId}/wings`, {
      method: 'GET',
    })
  },

  createWing(
    projectId: string,
    payload: {
      name: string
      code: string
      total_floors: number
      construction_progress_percent?: number
    },
  ): Promise<WingItem> {
    return apiRequest<WingItem>(`/api/v1/projects/${projectId}/wings`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  listFloors(projectId: string, wingId: string): Promise<FloorItem[]> {
    return apiRequest<FloorItem[]>(
      `/api/v1/projects/${projectId}/wings/${wingId}/floors`,
      { method: 'GET' },
    )
  },

  createFloor(
    projectId: string,
    wingId: string,
    payload: { floor_number: number; label: string },
  ): Promise<FloorItem> {
    return apiRequest<FloorItem>(
      `/api/v1/projects/${projectId}/wings/${wingId}/floors`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
    )
  },

  listAssignments(projectId: string): Promise<ProjectAssignmentItem[]> {
    return apiRequest<ProjectAssignmentItem[]>(
      `/api/v1/projects/${projectId}/assignments`,
      { method: 'GET' },
    )
  },

  assignSalesperson(projectId: string, userId: string): Promise<ProjectAssignmentItem> {
    return apiRequest<ProjectAssignmentItem>(
      `/api/v1/projects/${projectId}/assignments`,
      {
        method: 'POST',
        body: JSON.stringify({ user_id: userId }),
      },
    )
  },

  removeAssignment(projectId: string, userId: string): Promise<void> {
    return apiRequest<void>(
      `/api/v1/projects/${projectId}/assignments/${userId}`,
      { method: 'DELETE' },
    )
  },
}

export const propertiesApi = {
  list(params?: {
    project_id?: string
    wing_id?: string
    floor_id?: string
    property_type?: string
    availability_status?: AvailabilityStatus
    construction_status?: ConstructionStatus
    min_price?: number
    max_price?: number
    search?: string
    sort_by?: 'newest' | 'price_asc' | 'price_desc' | 'unit_asc'
    page?: number
    page_size?: number
  }): Promise<PaginatedResponse<PropertyUnitItem>> {
    const qs = buildQuery({
      project_id: params?.project_id,
      wing_id: params?.wing_id,
      floor_id: params?.floor_id,
      property_type: params?.property_type,
      availability_status: params?.availability_status,
      construction_status: params?.construction_status,
      min_price: params?.min_price,
      max_price: params?.max_price,
      search: params?.search,
      sort_by: params?.sort_by,
      page: params?.page ?? 1,
      page_size: params?.page_size ?? 50,
    })
    return apiRequest<PaginatedResponse<PropertyUnitItem>>(`/api/v1/properties${qs}`, {
      method: 'GET',
    })
  },

  get(unitId: string): Promise<PropertyUnitItem> {
    return apiRequest<PropertyUnitItem>(`/api/v1/properties/${unitId}`, {
      method: 'GET',
    })
  },

  create(payload: PropertyUnitCreatePayload): Promise<PropertyUnitItem> {
    return apiRequest<PropertyUnitItem>('/api/v1/properties', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  update(unitId: string, payload: PropertyUnitUpdatePayload): Promise<PropertyUnitItem> {
    return apiRequest<PropertyUnitItem>(`/api/v1/properties/${unitId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },

  updatePrice(
    unitId: string,
    payload: PropertyPriceUpdatePayload,
  ): Promise<PropertyUnitItem> {
    return apiRequest<PropertyUnitItem>(`/api/v1/properties/${unitId}/price`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },

  priceHistory(unitId: string): Promise<PropertyPriceHistoryItem[]> {
    return apiRequest<PropertyPriceHistoryItem[]>(
      `/api/v1/properties/${unitId}/price-history`,
      { method: 'GET' },
    )
  },

  markSold(unitId: string): Promise<PropertyUnitItem> {
    return apiRequest<PropertyUnitItem>(`/api/v1/properties/${unitId}/mark-sold`, {
      method: 'PATCH',
    })
  },
}

export const customersApi = {
  list(params?: {
    source?: string
    assigned_to_user_id?: string
    search?: string
    page?: number
    page_size?: number
  }): Promise<PaginatedResponse<CustomerItem>> {
    const qs = buildQuery({
      source: params?.source,
      assigned_to_user_id: params?.assigned_to_user_id,
      search: params?.search,
      page: params?.page ?? 1,
      page_size: params?.page_size ?? 25,
    })
    return apiRequest<PaginatedResponse<CustomerItem>>(`/api/v1/customers${qs}`, {
      method: 'GET',
    })
  },

  get(customerId: string): Promise<CustomerItem> {
    return apiRequest<CustomerItem>(`/api/v1/customers/${customerId}`, {
      method: 'GET',
    })
  },

  create(payload: CustomerCreatePayload): Promise<CustomerItem> {
    return apiRequest<CustomerItem>('/api/v1/customers', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  update(
    customerId: string,
    payload: CustomerUpdatePayload,
  ): Promise<CustomerItem> {
    return apiRequest<CustomerItem>(`/api/v1/customers/${customerId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },

  assign(
    customerId: string,
    payload: {
      assigned_to_user_id: string
      reassign_open_leads?: boolean
      note?: string | null
    },
  ): Promise<CustomerItem> {
    return apiRequest<CustomerItem>(`/api/v1/customers/${customerId}/assign`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },
}

export const leadsApi = {
  list(params?: {
    status?: LeadStatus
    priority?: LeadPriority
    assigned_to_user_id?: string
    project_id?: string
    follow_up_before?: string
    follow_up_after?: string
    search?: string
    sort_by?: 'newest' | 'follow_up_asc' | 'priority_desc'
    page?: number
    page_size?: number
  }): Promise<PaginatedResponse<LeadItem>> {
    const qs = buildQuery({
      status: params?.status,
      priority: params?.priority,
      assigned_to_user_id: params?.assigned_to_user_id,
      project_id: params?.project_id,
      follow_up_before: params?.follow_up_before,
      follow_up_after: params?.follow_up_after,
      search: params?.search,
      sort_by: params?.sort_by,
      page: params?.page ?? 1,
      page_size: params?.page_size ?? 50,
    })
    return apiRequest<PaginatedResponse<LeadItem>>(`/api/v1/leads${qs}`, {
      method: 'GET',
    })
  },

  get(leadId: string): Promise<LeadDetailItem> {
    return apiRequest<LeadDetailItem>(`/api/v1/leads/${leadId}`, {
      method: 'GET',
    })
  },

  create(payload: LeadCreatePayload): Promise<LeadItem> {
    return apiRequest<LeadItem>('/api/v1/leads', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  assign(
    leadId: string,
    payload: { assigned_to_user_id: string; note?: string | null },
  ): Promise<LeadItem> {
    return apiRequest<LeadItem>(`/api/v1/leads/${leadId}/assign`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },

  update(
    leadId: string,
    payload: {
      status?: LeadStatus
      priority?: LeadPriority
      next_follow_up_at?: string | null
      notes?: string | null
    },
  ): Promise<LeadItem> {
    return apiRequest<LeadItem>(`/api/v1/leads/${leadId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },

  addActivity(
    leadId: string,
    payload: {
      activity_type: 'NOTE_ADDED' | 'FOLLOW_UP_SCHEDULED' | 'FOLLOW_UP_COMPLETED'
      note: string
      follow_up_at?: string | null
    },
  ): Promise<LeadActivityItem> {
    return apiRequest<LeadActivityItem>(`/api/v1/leads/${leadId}/activities`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },
}

export const constructionApi = {
  listMilestones(projectId: string, wingId?: string): Promise<MilestoneItem[]> {
    const qs = buildQuery({ project_id: projectId, wing_id: wingId })
    return apiRequest<MilestoneItem[]>(`/api/v1/construction/milestones${qs}`, {
      method: 'GET',
    })
  },

  createMilestone(payload: MilestoneCreatePayload): Promise<MilestoneItem> {
    return apiRequest<MilestoneItem>('/api/v1/construction/milestones', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  updateMilestone(
    milestoneId: string,
    payload: {
      name?: string
      description?: string | null
      target_date?: string | null
      completion_percent?: number
      status?: MilestoneStatus
      sort_order?: number
    },
  ): Promise<MilestoneItem> {
    return apiRequest<MilestoneItem>(
      `/api/v1/construction/milestones/${milestoneId}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      },
    )
  },

  listUpdates(params?: {
    project_id?: string
    wing_id?: string
    approval_status?: ApprovalStatus
  }): Promise<ConstructionUpdateItem[]> {
    const qs = buildQuery({
      project_id: params?.project_id,
      wing_id: params?.wing_id,
      approval_status: params?.approval_status,
    })
    return apiRequest<ConstructionUpdateItem[]>(
      `/api/v1/construction/updates${qs}`,
      { method: 'GET' },
    )
  },

  createUpdate(
    payload: ConstructionUpdateCreatePayload,
  ): Promise<ConstructionUpdateItem> {
    return apiRequest<ConstructionUpdateItem>('/api/v1/construction/updates', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  approveUpdate(
    updateId: string,
    payload: { publish: boolean; review_notes?: string | null },
  ): Promise<ConstructionUpdateItem> {
    return apiRequest<ConstructionUpdateItem>(
      `/api/v1/construction/updates/${updateId}/approve`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
    )
  },

  rejectUpdate(
    updateId: string,
    payload: { publish?: boolean; review_notes?: string | null },
  ): Promise<ConstructionUpdateItem> {
    return apiRequest<ConstructionUpdateItem>(
      `/api/v1/construction/updates/${updateId}/reject`,
      {
        method: 'POST',
        body: JSON.stringify({ publish: false, review_notes: payload.review_notes }),
      },
    )
  },

  uploadMedia(
    updateId: string,
    file: File,
    onProgress?: (percent: number) => void,
  ): Promise<ConstructionMediaItem> {
    return uploadMultipartWithProgress<ConstructionMediaItem>(
      `/api/v1/construction/updates/${updateId}/media`,
      file,
      onProgress,
    )
  },

  fetchMediaObjectUrl(mediaId: string): Promise<string> {
    return fetchAuthorizedBlobUrl(`/api/v1/construction/media/${mediaId}/download`)
  },
}

export const bookingsApi = {
  list(params?: {
    status?: BookingStatus
    property_unit_id?: string
    page?: number
    page_size?: number
  }): Promise<PaginatedResponse<BookingItem>> {
    const qs = buildQuery({
      status: params?.status,
      property_unit_id: params?.property_unit_id,
      page: params?.page ?? 1,
      page_size: params?.page_size ?? 25,
    })
    return apiRequest<PaginatedResponse<BookingItem>>(`/api/v1/bookings${qs}`, {
      method: 'GET',
    })
  },

  get(bookingId: string): Promise<BookingItem> {
    return apiRequest<BookingItem>(`/api/v1/bookings/${bookingId}`, {
      method: 'GET',
    })
  },

  create(payload: BookingCreatePayload): Promise<BookingItem> {
    return apiRequest<BookingItem>('/api/v1/bookings', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  approve(
    bookingId: string,
    payload: { authorize_price_exception: boolean; review_remarks?: string | null },
  ): Promise<BookingItem> {
    return apiRequest<BookingItem>(`/api/v1/bookings/${bookingId}/approve`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  reject(bookingId: string, reviewRemarks: string): Promise<BookingItem> {
    return apiRequest<BookingItem>(`/api/v1/bookings/${bookingId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ review_remarks: reviewRemarks }),
    })
  },

  cancel(bookingId: string, reason?: string | null): Promise<BookingItem> {
    return apiRequest<BookingItem>(`/api/v1/bookings/${bookingId}/cancel`, {
      method: 'POST',
      body: JSON.stringify({ reason: reason || null }),
    })
  },

  expireStale(): Promise<{ expired_count: number; expired_booking_ids: string[] }> {
    return apiRequest<{ expired_count: number; expired_booking_ids: string[] }>(
      '/api/v1/bookings/expire-stale',
      { method: 'POST' },
    )
  },
}

export const dashboardApi = {
  summary(): Promise<AdminDashboardSummary> {
    return apiRequest<AdminDashboardSummary>('/api/v1/dashboard/summary', {
      method: 'GET',
    })
  },

  salesperson(salespersonId?: string): Promise<SalespersonStatsSummary> {
    const qs = buildQuery({ salesperson_id: salespersonId })
    return apiRequest<SalespersonStatsSummary>(`/api/v1/dashboard/salesperson${qs}`, {
      method: 'GET',
    })
  },
}

export const auditLogsApi = {
  list(params?: {
    resource_type?: string
    action?: string
    page?: number
    page_size?: number
  }): Promise<PaginatedResponse<AuditLogItem>> {
    const qs = buildQuery({
      resource_type: params?.resource_type,
      action: params?.action,
      page: params?.page ?? 1,
      page_size: params?.page_size ?? 15,
    })
    return apiRequest<PaginatedResponse<AuditLogItem>>(`/api/v1/audit-logs${qs}`, {
      method: 'GET',
    })
  },
}

export const callingApi = {
  listNetworks(): Promise<OfficeNetworkListResponse> {
    return apiRequest<OfficeNetworkListResponse>('/api/v1/calling/networks', {
      method: 'GET',
    })
  },

  createNetwork(payload: {
    label: string
    cidr: string
    network_type: NetworkType
    notes?: string | null
    is_active?: boolean
  }): Promise<OfficeNetworkItem> {
    return apiRequest<OfficeNetworkItem>('/api/v1/calling/networks', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  updateNetwork(
    networkId: string,
    payload: {
      label?: string
      network_type?: NetworkType
      notes?: string | null
      is_active?: boolean
    },
  ): Promise<OfficeNetworkItem> {
    return apiRequest<OfficeNetworkItem>(`/api/v1/calling/networks/${networkId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },

  deleteNetwork(networkId: string): Promise<void> {
    return apiRequest<void>(`/api/v1/calling/networks/${networkId}`, {
      method: 'DELETE',
    })
  },

  getConfig(): Promise<TelephonyConfigItem> {
    return apiRequest<TelephonyConfigItem>('/api/v1/calling/config', {
      method: 'GET',
    })
  },

  updateConfig(
    payload: TelephonyConfigUpdatePayload,
  ): Promise<TelephonyConfigItem> {
    return apiRequest<TelephonyConfigItem>('/api/v1/calling/config', {
      method: 'PUT',
      body: JSON.stringify(payload),
    })
  },

  summary(params?: {
    employee_id?: string
    customer_id?: string
    status?: CallStatus | ''
    recording_status?: RecordingStatus | ''
    is_simulated?: boolean
    search?: string
    date_from?: string
    date_to?: string
  }): Promise<CallingSummaryResponse> {
    const qs = buildQuery({
      employee_id: params?.employee_id,
      customer_id: params?.customer_id,
      status: params?.status,
      recording_status: params?.recording_status,
      is_simulated: params?.is_simulated,
      search: params?.search,
      date_from: params?.date_from,
      date_to: params?.date_to,
    })
    return apiRequest<CallingSummaryResponse>(`/api/v1/calling/summary${qs}`, {
      method: 'GET',
    })
  },

  listCalls(params?: {
    employee_id?: string
    customer_id?: string
    status?: CallStatus | ''
    recording_status?: RecordingStatus | ''
    is_simulated?: boolean
    search?: string
    date_from?: string
    date_to?: string
    page?: number
    page_size?: number
  }): Promise<PaginatedResponse<BusinessCallItem>> {
    const qs = buildQuery({
      employee_id: params?.employee_id,
      customer_id: params?.customer_id,
      status: params?.status,
      recording_status: params?.recording_status,
      is_simulated: params?.is_simulated,
      search: params?.search,
      date_from: params?.date_from,
      date_to: params?.date_to,
      page: params?.page ?? 1,
      page_size: params?.page_size ?? 20,
    })
    return apiRequest<PaginatedResponse<BusinessCallItem>>(
      `/api/v1/calling/calls${qs}`,
      { method: 'GET' },
    )
  },

  getCall(callId: string): Promise<BusinessCallItem> {
    return apiRequest<BusinessCallItem>(`/api/v1/calling/calls/${callId}`, {
      method: 'GET',
    })
  },

  syncCall(callId: string): Promise<BusinessCallItem> {
    return apiRequest<BusinessCallItem>(`/api/v1/calling/calls/${callId}/sync`, {
      method: 'POST',
    })
  },

  getRecordingMetadata(callId: string): Promise<CallRecordingSummaryItem> {
    return apiRequest<CallRecordingSummaryItem>(
      `/api/v1/calling/calls/${callId}/recording`,
      { method: 'GET' },
    )
  },

  fetchRecordingAudioObjectUrl(callId: string): Promise<string> {
    return fetchAuthorizedBlobUrl(`/api/v1/calling/calls/${callId}/recording/stream`)
  },

  retryRecordingDownload(callId: string): Promise<CallRecordingSummaryItem> {
    return apiRequest<CallRecordingSummaryItem>(
      `/api/v1/calling/calls/${callId}/recording/retry-download`,
      { method: 'POST' },
    )
  },

  deleteRecording(
    callId: string,
    reason: string,
  ): Promise<CallRecordingSummaryItem> {
    return apiRequest<CallRecordingSummaryItem>(
      `/api/v1/calling/calls/${callId}/recording`,
      {
        method: 'DELETE',
        body: JSON.stringify({ reason }),
      },
    )
  },

  purgeExpiredRecordings(): Promise<{ purged_count: number; checked_before: string }> {
    return apiRequest<{ purged_count: number; checked_before: string }>(
      '/api/v1/calling/recordings/purge-expired',
      { method: 'POST' },
    )
  },
}

export const transcriptionApi = {
  getOverview(): Promise<TranscriptionOverviewResponse> {
    return apiRequest<TranscriptionOverviewResponse>('/api/v1/ai/transcription/overview', {
      method: 'GET',
    })
  },

  uploadRecording(
    payload: {
      file: File
      title: string
      consentConfirmed: boolean
      customerId?: string
      employeeId?: string
      recordedAt?: string
      notes?: string
      startTranscription?: boolean
      runCompletePipeline?: boolean
      requestedLanguage?: string
    },
    onProgress?: (percent: number) => void,
  ): Promise<AudioRecordingDetailItem> {
    const buildFormData = () => {
      const fd = new FormData()
      fd.append('file', payload.file)
      fd.append('title', payload.title.trim())
      fd.append('consent_confirmed', String(payload.consentConfirmed))
      if (payload.customerId) fd.append('customer_id', payload.customerId)
      if (payload.employeeId) fd.append('employee_id', payload.employeeId)
      if (payload.recordedAt) fd.append('recorded_at', payload.recordedAt)
      if (payload.notes?.trim()) fd.append('notes', payload.notes.trim())
      fd.append('start_transcription', String(payload.startTranscription ?? true))
      if (payload.runCompletePipeline !== undefined) {
        fd.append('run_complete_pipeline', String(payload.runCompletePipeline))
      }
      fd.append('requested_language', payload.requestedLanguage?.trim() || 'auto')
      return fd
    }
    return uploadFormDataWithProgress<AudioRecordingDetailItem>(
      '/api/v1/ai/transcription/recordings',
      buildFormData,
      onProgress,
    )
  },

  listRecordings(params?: {
    search?: string
    job_status?: string
    language?: string
    source_type?: string
    include_deleted?: boolean
    page?: number
    page_size?: number
  }): Promise<PaginatedResponse<AudioRecordingItem>> {
    const qs = buildQuery({
      search: params?.search,
      job_status: params?.job_status,
      language: params?.language,
      source_type: params?.source_type,
      include_deleted: params?.include_deleted,
      page: params?.page ?? 1,
      page_size: params?.page_size ?? 15,
    })
    return apiRequest<PaginatedResponse<AudioRecordingItem>>(
      `/api/v1/ai/transcription/recordings${qs}`,
      { method: 'GET' },
    )
  },

  getRecording(recordingId: string): Promise<AudioRecordingDetailItem> {
    return apiRequest<AudioRecordingDetailItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}`,
      { method: 'GET' },
    )
  },

  fetchAudioStreamObjectUrl(recordingId: string, normalized = false): Promise<string> {
    const qs = normalized ? '?normalized=true' : ''
    return fetchAuthorizedBlobUrl(`/api/v1/ai/transcription/recordings/${recordingId}/stream${qs}`)
  },

  deleteRecording(recordingId: string, reason?: string): Promise<AudioRecordingItem> {
    return apiRequest<AudioRecordingItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}`,
      {
        method: 'DELETE',
        body: JSON.stringify({
          reason: reason?.trim() || 'Administrator manual deletion',
        }),
      },
    )
  },

  startTranscriptionJob(
    recordingId: string,
    requestedLanguage = 'auto',
  ): Promise<TranscriptionJobItem> {
    return apiRequest<TranscriptionJobItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/jobs`,
      {
        method: 'POST',
        body: JSON.stringify({ requested_language: requestedLanguage }),
      },
    )
  },

  getJobStatus(jobId: string): Promise<TranscriptionJobItem> {
    return apiRequest<TranscriptionJobItem>(`/api/v1/ai/transcription/jobs/${jobId}`, {
      method: 'GET',
    })
  },

  retryJob(jobId: string): Promise<TranscriptionJobItem> {
    return apiRequest<TranscriptionJobItem>(`/api/v1/ai/transcription/jobs/${jobId}/retry`, {
      method: 'POST',
    })
  },

  getTranscript(recordingId: string, search?: string): Promise<TranscriptionResultItem> {
    const qs = buildQuery({ search: search?.trim() || undefined })
    return apiRequest<TranscriptionResultItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/transcript${qs}`,
      { method: 'GET' },
    )
  },

  getSegments(recordingId: string, search?: string): Promise<TranscriptionSegmentItem[]> {
    const qs = buildQuery({ search: search?.trim() || undefined })
    return apiRequest<TranscriptionSegmentItem[]>(
      `/api/v1/ai/transcription/recordings/${recordingId}/segments${qs}`,
      { method: 'GET' },
    )
  },

  downloadExport(
    recordingId: string,
    format: TranscriptExportFormat,
    fallbackFilename?: string,
  ): Promise<void> {
    return downloadAuthorizedFile(
      `/api/v1/ai/transcription/recordings/${recordingId}/export?format=${format}`,
      fallbackFilename || `transcript_${recordingId}.${format}`,
    )
  },

  startDiarization(
    recordingId: string,
    payload?: DiarizationStartPayload,
  ): Promise<SpeakerDiarizationJobItem> {
    return apiRequest<SpeakerDiarizationJobItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/diarization/jobs`,
      {
        method: 'POST',
        body: JSON.stringify(payload ?? { auto_speaker_count: true }),
      },
    )
  },

  getDiarizationWorkspace(
    recordingId: string,
  ): Promise<RecordingDiarizationWorkspaceResponse> {
    return apiRequest<RecordingDiarizationWorkspaceResponse>(
      `/api/v1/ai/transcription/recordings/${recordingId}/diarization`,
      { method: 'GET' },
    )
  },

  getDiarizationJobStatus(jobId: string): Promise<SpeakerDiarizationJobItem> {
    return apiRequest<SpeakerDiarizationJobItem>(
      `/api/v1/ai/transcription/diarization-jobs/${jobId}`,
      { method: 'GET' },
    )
  },

  retryDiarizationJob(jobId: string): Promise<SpeakerDiarizationJobItem> {
    return apiRequest<SpeakerDiarizationJobItem>(
      `/api/v1/ai/transcription/diarization-jobs/${jobId}/retry`,
      { method: 'POST' },
    )
  },

  listDetectedSpeakers(recordingId: string): Promise<DetectedSpeakerItem[]> {
    return apiRequest<DetectedSpeakerItem[]>(
      `/api/v1/ai/transcription/recordings/${recordingId}/speakers`,
      { method: 'GET' },
    )
  },

  listSpeakerIntervals(
    recordingId: string,
    timelineKind?: SpeakerTimelineKind,
  ): Promise<SpeakerIntervalItem[]> {
    const qs = buildQuery({ timeline_kind: timelineKind })
    return apiRequest<SpeakerIntervalItem[]>(
      `/api/v1/ai/transcription/recordings/${recordingId}/speakers/intervals${qs}`,
      { method: 'GET' },
    )
  },

  getSpeakerTranscript(
    recordingId: string,
    params?: { speaker_label?: string; search?: string },
  ): Promise<SpeakerDiarizationResultItem> {
    const qs = buildQuery({
      speaker_label: params?.speaker_label,
      search: params?.search?.trim() || undefined,
    })
    return apiRequest<SpeakerDiarizationResultItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/diarization/transcript${qs}`,
      { method: 'GET' },
    )
  },

  realignSpeakers(recordingId: string): Promise<SpeakerDiarizationResultItem> {
    return apiRequest<SpeakerDiarizationResultItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/diarization/realign`,
      { method: 'POST' },
    )
  },

  updateSpeakerAttribution(
    recordingId: string,
    speakerId: string,
    payload: SpeakerAttributionUpdatePayload,
  ): Promise<DetectedSpeakerItem> {
    return apiRequest<DetectedSpeakerItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/speakers/${speakerId}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      },
    )
  },

  downloadSpeakerExport(
    recordingId: string,
    format: TranscriptExportFormat,
    fallbackFilename?: string,
  ): Promise<void> {
    return downloadAuthorizedFile(
      `/api/v1/ai/transcription/recordings/${recordingId}/diarization/export?format=${format}`,
      fallbackFilename || `speaker_transcript_${recordingId}.${format}`,
    )
  },

  // Phase 6.3: Local Qwen3 Contextual Conversation Analysis & Human Review
  getAnalysisHealth(): Promise<OllamaHealthResponse> {
    return apiRequest<OllamaHealthResponse>(
      '/api/v1/ai/transcription/analysis/health',
      { method: 'GET' },
    )
  },

  getAnalysisWorkspace(
    recordingId: string,
  ): Promise<RecordingAnalysisWorkspaceResponse> {
    return apiRequest<RecordingAnalysisWorkspaceResponse>(
      `/api/v1/ai/transcription/recordings/${recordingId}/analysis`,
      { method: 'GET' },
    )
  },

  startAnalysisJob(recordingId: string): Promise<ConversationAnalysisJobItem> {
    return apiRequest<ConversationAnalysisJobItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/analysis/jobs`,
      { method: 'POST' },
    )
  },

  getAnalysisJobStatus(jobId: string): Promise<ConversationAnalysisJobItem> {
    return apiRequest<ConversationAnalysisJobItem>(
      `/api/v1/ai/transcription/analysis-jobs/${jobId}`,
      { method: 'GET' },
    )
  },

  retryAnalysisJob(jobId: string): Promise<ConversationAnalysisJobItem> {
    return apiRequest<ConversationAnalysisJobItem>(
      `/api/v1/ai/transcription/analysis-jobs/${jobId}/retry`,
      { method: 'POST' },
    )
  },

  reviewAnalysisFinding(
    recordingId: string,
    findingId: string,
    payload: FindingReviewUpdatePayload,
  ): Promise<ConversationAnalysisFindingItem> {
    return apiRequest<ConversationAnalysisFindingItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/analysis/findings/${findingId}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      },
    )
  },

  listTranscriptCorrections(
    recordingId: string,
  ): Promise<TranscriptCorrectionItem[]> {
    return apiRequest<TranscriptCorrectionItem[]>(
      `/api/v1/ai/transcription/recordings/${recordingId}/transcript/corrections`,
      { method: 'GET' },
    )
  },

  createTranscriptCorrection(
    recordingId: string,
    payload: TranscriptCorrectionCreatePayload,
  ): Promise<TranscriptCorrectionItem> {
    return apiRequest<TranscriptCorrectionItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/transcript/corrections`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
    )
  },

  // Phase 6.4: Database-Grounded Property Price Verification
  getPriceVerificationWorkspace(
    recordingId: string,
  ): Promise<RecordingPriceVerificationWorkspaceResponse> {
    return apiRequest<RecordingPriceVerificationWorkspaceResponse>(
      `/api/v1/ai/transcription/recordings/${recordingId}/price-verification`,
      { method: 'GET' },
    )
  },

  startPriceVerification(
    recordingId: string,
    payload?: PriceVerificationStartPayload,
  ): Promise<PropertyPriceVerificationJobItem> {
    return apiRequest<PropertyPriceVerificationJobItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/price-verification/jobs`,
      {
        method: 'POST',
        body: JSON.stringify(payload ?? { use_cached_analysis: true }),
      },
    )
  },

  confirmPropertyMatch(
    recordingId: string,
    payload: PropertyMatchConfirmPayload,
  ): Promise<PriceVerificationResultItem> {
    return apiRequest<PriceVerificationResultItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/price-verification/property-match`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
    )
  },

  correctMonetaryStatement(
    recordingId: string,
    statementId: string,
    payload: MonetaryStatementCorrectionPayload,
  ): Promise<PriceVerificationResultItem> {
    return apiRequest<PriceVerificationResultItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/price-verification/statements/${statementId}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      },
    )
  },

  reviewPriceFinding(
    recordingId: string,
    findingId: string,
    payload: PriceFindingReviewUpdatePayload,
  ): Promise<PriceVerificationFindingItem> {
    return apiRequest<PriceVerificationFindingItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/price-verification/findings/${findingId}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      },
    )
  },

  retryPriceVerificationJob(
    jobId: string,
  ): Promise<PropertyPriceVerificationJobItem> {
    return apiRequest<PropertyPriceVerificationJobItem>(
      `/api/v1/ai/transcription/price-verification-jobs/${jobId}/retry`,
      { method: 'POST' },
    )
  },

  // Phase 6.5: Unified Intelligence Center, Pipeline Orchestration, Notifications & Reports
  getIntelligenceOverview(params?: {
    date_from?: string
    date_to?: string
    employee_id?: string
    project_id?: string
  }): Promise<UnifiedIntelligenceOverviewResponse> {
    const qs = buildQuery({
      date_from: params?.date_from,
      date_to: params?.date_to,
      employee_id: params?.employee_id,
      project_id: params?.project_id,
    })
    return apiRequest<UnifiedIntelligenceOverviewResponse>(
      `/api/v1/ai/transcription/intelligence/overview${qs}`,
      { method: 'GET' },
    )
  },

  getCustomerInsights(params?: {
    date_from?: string
    date_to?: string
    employee_id?: string
    project_id?: string
  }): Promise<import('../types/api').CustomerInsightsResponse> {
    const qs = buildQuery({
      date_from: params?.date_from,
      date_to: params?.date_to,
      employee_id: params?.employee_id,
      project_id: params?.project_id,
    })
    return apiRequest<import('../types/api').CustomerInsightsResponse>(
      `/api/v1/ai/transcription/intelligence/customer-insights${qs}`,
      { method: 'GET' },
    )
  },

  getProcessingQueue(): Promise<ProcessingQueueResponse> {
    return apiRequest<ProcessingQueueResponse>(
      '/api/v1/ai/transcription/intelligence/queue',
      { method: 'GET' },
    )
  },

  listUnifiedFindings(params?: {
    source_kind?: string
    date_from?: string
    date_to?: string
    recording_id?: string
    customer_id?: string
    employee_id?: string
    project_id?: string
    category?: string
    priority?: string
    review_status?: string
    search?: string
    page?: number
    page_size?: number
  }): Promise<PaginatedUnifiedFindingsResponse> {
    const qs = buildQuery(params ?? {})
    return apiRequest<PaginatedUnifiedFindingsResponse>(
      `/api/v1/ai/transcription/intelligence/findings${qs}`,
      { method: 'GET' },
    )
  },

  listNotifications(params?: {
    unread_only?: boolean
    limit?: number
  }): Promise<PaginatedNotificationsResponse> {
    const qs = buildQuery(params ?? {})
    return apiRequest<PaginatedNotificationsResponse>(
      `/api/v1/ai/transcription/intelligence/notifications${qs}`,
      { method: 'GET' },
    )
  },

  markNotificationRead(notificationId: string): Promise<AdminNotificationItem> {
    return apiRequest<AdminNotificationItem>(
      `/api/v1/ai/transcription/intelligence/notifications/${notificationId}/read`,
      { method: 'POST' },
    )
  },

  markAllNotificationsRead(): Promise<{ marked_read: number }> {
    return apiRequest<{ marked_read: number }>(
      '/api/v1/ai/transcription/intelligence/notifications/read-all',
      { method: 'POST' },
    )
  },

  getSystemStatus(): Promise<AiSystemStatusResponse> {
    return apiRequest<AiSystemStatusResponse>(
      '/api/v1/ai/transcription/intelligence/system-status',
      { method: 'GET' },
    )
  },

  getPreferences(): Promise<CompanyAiPreferencesItem> {
    return apiRequest<CompanyAiPreferencesItem>(
      '/api/v1/ai/transcription/intelligence/preferences',
      { method: 'GET' },
    )
  },

  updatePreferences(
    payload: Partial<
      Pick<
        CompanyAiPreferencesItem,
        | 'auto_run_pipeline_on_manual_upload'
        | 'auto_run_pipeline_on_authorized_ingestion'
        | 'auto_generate_unified_report'
        | 'auto_notify_on_completion'
        | 'notify_only_high_priority_findings'
        | 'max_active_pipelines_per_company'
      >
    >,
  ): Promise<CompanyAiPreferencesItem> {
    return apiRequest<CompanyAiPreferencesItem>(
      '/api/v1/ai/transcription/intelligence/preferences',
      {
        method: 'PUT',
        body: JSON.stringify(payload),
      },
    )
  },

  runCompletePipeline(
    recordingId: string,
    payload?: { requested_language?: string; force_recompute?: boolean },
  ): Promise<AiPipelineRunItem> {
    return apiRequest<AiPipelineRunItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/pipeline/run`,
      {
        method: 'POST',
        body: JSON.stringify(payload ?? { requested_language: 'auto', force_recompute: false }),
      },
    )
  },

  getPipelineStatus(recordingId: string): Promise<AiPipelineRunItem | null> {
    return apiRequest<AiPipelineRunItem | null>(
      `/api/v1/ai/transcription/recordings/${recordingId}/pipeline`,
      { method: 'GET' },
    )
  },

  retryPipelineStage(
    runId: string,
    stageName?: PipelineStageName,
  ): Promise<AiPipelineRunItem> {
    return apiRequest<AiPipelineRunItem>(
      `/api/v1/ai/transcription/pipeline-runs/${runId}/retry`,
      {
        method: 'POST',
        body: JSON.stringify(stageName ? { stage_name: stageName } : {}),
      },
    )
  },

  cancelPipelineRun(runId: string): Promise<AiPipelineRunItem> {
    return apiRequest<AiPipelineRunItem>(
      `/api/v1/ai/transcription/pipeline-runs/${runId}/cancel`,
      { method: 'POST' },
    )
  },

  getUnifiedReport(recordingId: string): Promise<UnifiedAiReportItem> {
    return apiRequest<UnifiedAiReportItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/report`,
      { method: 'GET' },
    )
  },

  regenerateUnifiedReport(recordingId: string): Promise<UnifiedAiReportItem> {
    return apiRequest<UnifiedAiReportItem>(
      `/api/v1/ai/transcription/recordings/${recordingId}/report/generate`,
      { method: 'POST' },
    )
  },

  downloadUnifiedReport(
    recordingId: string,
    format: UnifiedReportExportFormat,
    fallbackFilename?: string,
  ): Promise<void> {
    return downloadAuthorizedFile(
      `/api/v1/ai/transcription/recordings/${recordingId}/report/export?format=${format}`,
      fallbackFilename || `buildguard_ai_report_${recordingId}.${format}`,
    )
  },
}
