import { useEffect, useState, type FormEvent } from 'react'
import { Lock, ShieldCheck, Building2, CheckCircle2 } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'

import { ArchitecturalIllustration } from '../components/ArchitecturalIllustration'
import { BrandMark } from '../components/BrandMark'
import { Button } from '../components/ui/Button'
import { AlertBanner } from '../components/ui/Feedback'
import { Input } from '../components/ui/Input'
import { useAuth } from '../context/useAuth'
import { ApiError, systemApi } from '../lib/api'

export function LoginPage() {
  const { login, sessionNotice, clearSessionNotice } = useAuth()
  const navigate = useNavigate()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fieldErrors, setFieldErrors] = useState<{
    email?: string
    password?: string
  }>({})
  const [authError, setAuthError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [backendStatus, setBackendStatus] = useState<'checking' | 'online' | 'offline'>('checking')

  useEffect(() => {
    const controller = new AbortController()
    systemApi
      .health(controller.signal)
      .then(() => {
        if (!controller.signal.aborted) setBackendStatus('online')
      })
      .catch(() => {
        if (!controller.signal.aborted) setBackendStatus('offline')
      })
    return () => controller.abort()
  }, [])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    clearSessionNotice()
    setAuthError(null)

    const nextErrors: { email?: string; password?: string } = {}
    const trimmedEmail = email.trim()

    if (!trimmedEmail) {
      nextErrors.email = 'Work email is required.'
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      nextErrors.email = 'Enter a valid work email address.'
    }

    if (!password) {
      nextErrors.password = 'Password is required.'
    }

    setFieldErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) {
      return
    }

    setIsSubmitting(true)
    try {
      await login(trimmedEmail, password)
      navigate('/overview', { replace: true })
    } catch (err) {
      if (err instanceof ApiError) {
        setAuthError(err.message)
      } else if (err instanceof Error) {
        setAuthError(err.message)
      } else {
        setAuthError('Unable to sign in. Please verify your credentials.')
      }
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-12 bg-[#F8FAFC]">
      {/* Left Architectural Brand Panel */}
      <section className="lg:col-span-6 bg-[#0F172A] text-white flex flex-col justify-between p-8 sm:p-12 lg:p-14">
        <div className="flex items-center justify-between">
          <BrandMark dark />
          <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-800/80 px-3 py-1 text-xs font-medium text-slate-300">
            <Lock className="h-3.5 w-3.5 text-[#2563EB]" strokeWidth={1.8} />
            Admin Web Portal
          </span>
        </div>

        <div className="my-10 space-y-8 max-w-lg">
          <div className="space-y-3">
            <p className="text-xs font-semibold uppercase tracking-widest text-[#60A5FA]">
              Real Estate Governance Platform
            </p>
            <h1 className="text-3xl font-semibold tracking-tight text-white sm:text-4xl leading-tight">
              Centralized control over inventory, pricing, and sales integrity.
            </h1>
            <p className="text-sm leading-relaxed text-slate-400">
              Manage builder teams, govern approved flat pricing, and monitor
              authorized customer communications from a single role-verified
              command center.
            </p>
          </div>

          <ArchitecturalIllustration />

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <div className="flex items-center gap-2 text-xs font-semibold text-white">
                <ShieldCheck className="h-4 w-4 text-[#2563EB]" strokeWidth={1.8} />
                Server-Verified Access
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
                Restricted strictly to active company administrators with
                HttpOnly rotating sessions.
              </p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <div className="flex items-center gap-2 text-xs font-semibold text-white">
                <Building2 className="h-4 w-4 text-[#2563EB]" strokeWidth={1.8} />
                Tenant Data Isolation
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
                Every employee account and operational record is scoped strictly
                to your company.
              </p>
            </div>
          </div>
        </div>

        <p className="text-xs text-slate-500">
          BuildGuard AI — Built for Indian Real Estate Developers
        </p>
      </section>

      {/* Right Authentication Form Panel */}
      <section className="lg:col-span-6 flex items-center justify-center bg-white p-6 sm:p-12">
        <div className="w-full max-w-md space-y-7">
          <div className="space-y-2">
            <h2 className="text-2xl font-semibold tracking-tight text-[#0F172A]">
              Welcome back
            </h2>
            <p className="text-sm text-[#64748B]">
              Sign in with your administrator work email to access the BuildGuard
              AI management dashboard.
            </p>
          </div>

          {sessionNotice && (
            <AlertBanner tone="warning" title="Session Notice">
              {sessionNotice}
            </AlertBanner>
          )}

          {authError && (
            <AlertBanner tone="error" title="Authentication Failed">
              {authError}
            </AlertBanner>
          )}

          <form onSubmit={handleSubmit} noValidate className="space-y-5">
            <Input
              id="login-email"
              label="Work email"
              type="email"
              autoComplete="email"
              placeholder="admin@company.in"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value)
                if (fieldErrors.email) {
                  setFieldErrors((prev) => ({ ...prev, email: undefined }))
                }
              }}
              error={fieldErrors.email}
              disabled={isSubmitting}
              required
            />

            <Input
              id="login-password"
              label="Password"
              type="password"
              autoComplete="current-password"
              placeholder="Enter your password"
              value={password}
              onChange={(e) => {
                setPassword(e.target.value)
                if (fieldErrors.password) {
                  setFieldErrors((prev) => ({ ...prev, password: undefined }))
                }
              }}
              error={fieldErrors.password}
              disabled={isSubmitting}
              required
            />

            <Button
              type="submit"
              size="lg"
              className="w-full"
              isLoading={isSubmitting}
            >
              {isSubmitting ? 'Signing in...' : 'Sign in'}
            </Button>
          </form>

          <div className="text-center">
            <Link
              to="/activate"
              className="text-xs font-medium text-[#2563EB] hover:text-[#1D4ED8] hover:underline"
            >
              Have an employee invitation link or token? Activate account
            </Link>
          </div>

          <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 flex items-center justify-between gap-3">
            <div className="space-y-0.5">
              <p className="text-xs font-medium text-[#0F172A]">
                Administrator Access Only
              </p>
              <p className="text-[11px] text-[#64748B]">
                Salespersons sign in using the BuildGuard AI mobile application.
              </p>
            </div>
            <div className="shrink-0 flex items-center gap-1.5 text-xs font-medium">
              {backendStatus === 'online' && (
                <>
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" />
                  <span className="text-emerald-700">API Online</span>
                </>
              )}
              {backendStatus === 'offline' && (
                <span className="text-[#EF4444]">API Unreachable</span>
              )}
              {backendStatus === 'checking' && (
                <span className="text-[#64748B]">Checking API...</span>
              )}
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}
