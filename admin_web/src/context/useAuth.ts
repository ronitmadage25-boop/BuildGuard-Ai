import { createContext, useContext } from 'react'

import type { AuthenticatedUser } from '../types/api'

export type AuthStatus = 'loading' | 'authenticated' | 'unauthenticated'

export interface AuthContextValue {
  user: AuthenticatedUser | null
  status: AuthStatus
  sessionNotice: string | null
  clearSessionNotice: () => void
  login: (email: string, password: string) => Promise<AuthenticatedUser>
  logout: () => Promise<void>
  refreshProfile: () => Promise<void>
  clearSessionWithNotice: (notice?: string) => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return ctx
}
