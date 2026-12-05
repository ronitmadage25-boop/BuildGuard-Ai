import type {
  AuthenticatedUser,
  EmployeeCreatePayload,
  EmployeeCreateResponse,
  EmployeeItem,
  HealthResponse,
  ReadinessResponse,
  TokenResponse,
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
  try {
    const data = (await response.json()) as { detail?: unknown }
    if (typeof data.detail === 'string') {
      return data.detail
    }
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      const first = data.detail[0] as { msg?: string }
      if (first?.msg) return first.msg
    }
  } catch {
    // Non-JSON error body
  }
  return response.statusText || `Request failed (${response.status})`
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
