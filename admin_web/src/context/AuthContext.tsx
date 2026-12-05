import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

import {
  authApi,
  clearInMemoryToken,
  refreshWebSession,
  registerSessionExpiredHandler,
} from '../lib/api'
import type { AuthenticatedUser } from '../types/api'
import { AuthContext, type AuthContextValue, type AuthStatus } from './useAuth'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthenticatedUser | null>(null)
  const [status, setStatus] = useState<AuthStatus>('loading')
  const [sessionNotice, setSessionNotice] = useState<string | null>(null)

  const clearSessionWithNotice = useCallback((notice?: string) => {
    clearInMemoryToken()
    setUser(null)
    setStatus('unauthenticated')
    if (notice) {
      setSessionNotice(notice)
    }
  }, [])

  useEffect(() => {
    registerSessionExpiredHandler((reason) => {
      clearSessionWithNotice(reason)
    })
    return () => registerSessionExpiredHandler(null)
  }, [clearSessionWithNotice])

  useEffect(() => {
    let active = true
    ;(async () => {
      try {
        const restored = await refreshWebSession()
        if (!active) return
        if (restored && restored.user.role === 'ADMIN') {
          setUser(restored.user)
          setStatus('authenticated')
        } else {
          clearInMemoryToken()
          setUser(null)
          setStatus('unauthenticated')
        }
      } catch {
        if (!active) return
        clearInMemoryToken()
        setUser(null)
        setStatus('unauthenticated')
      }
    })()
    return () => {
      active = false
    }
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    setSessionNotice(null)
    const result = await authApi.login(email, password)
    const verifiedUser = await authApi.me()
    if (verifiedUser.role !== 'ADMIN') {
      await authApi.logout()
      throw new Error('Web admin portal access is restricted to administrators.')
    }
    setUser(verifiedUser)
    setStatus('authenticated')
    return result.user
  }, [])

  const logout = useCallback(async () => {
    await authApi.logout()
    setUser(null)
    setSessionNotice(null)
    setStatus('unauthenticated')
  }, [])

  const refreshProfile = useCallback(async () => {
    const verifiedUser = await authApi.me()
    if (verifiedUser.role !== 'ADMIN') {
      await authApi.logout()
      clearSessionWithNotice('Administrator access required.')
      return
    }
    setUser(verifiedUser)
  }, [clearSessionWithNotice])

  const clearSessionNotice = useCallback(() => {
    setSessionNotice(null)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      status,
      sessionNotice,
      clearSessionNotice,
      login,
      logout,
      refreshProfile,
      clearSessionWithNotice,
    }),
    [
      user,
      status,
      sessionNotice,
      clearSessionNotice,
      login,
      logout,
      refreshProfile,
      clearSessionWithNotice,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
