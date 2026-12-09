import { useEffect, useState, type FormEvent } from 'react'
import {
  Building2,
  CheckCircle2,
  Eye,
  EyeOff,
  Lock,
  ShieldCheck,
} from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'

import { heroResidenceImg } from '../assets'
import { BrandMark } from '../components/BrandMark'
import { BRAND_CONFIG } from '../config/branding'
import { Button } from '../components/ui/Button'
import { AlertBanner } from '../components/ui/Feedback'
import { PageTransition, StaggerCard, StaggerSection } from '../components/ui/MotionPrimitives'
import { useAuth } from '../context/useAuth'
import { ApiError, systemApi } from '../lib/api'

const PLATFORM_HIGHLIGHTS = [
  'Sales & Lead Pipeline Governance',
  'Builder-Approved Pricing & Inventory',
  'Mandatory Office-Gated Business Calling',
  'Site Progress Media & Booking Audit Trail',
]

export function LoginPage() {
  const { login, sessionNotice, clearSessionNotice } = useAuth()
  const navigate = useNavigate()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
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
      {/* Left Architectural Hero Panel */}
      <section className="relative lg:col-span-6 overflow-hidden bg-[#0B1F3A] text-white flex flex-col justify-between p-8 sm:p-12 lg:p-14">
        <img
          src={heroResidenceImg}
          alt=""
          aria-hidden="true"
          className="absolute inset-0 h-full w-full object-cover opacity-25 mix-blend-luminosity"
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-br from-[#0B1F3A]/95 via-[#0F172A]/88 to-[#1D4ED8]/45"
        />

        <div className="relative z-10 flex items-center justify-between gap-3">
          <BrandMark dark variant="stacked" imgClassName="h-24 sm:h-28 w-auto" />
          <span className="inline-flex items-center gap-1.5 self-start rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-medium text-blue-100 backdrop-blur-xs">
            <Lock className="h-3.5 w-3.5 text-[#60A5FA]" strokeWidth={1.8} />
            Admin Web Portal
          </span>
        </div>

        <StaggerSection className="relative z-10 my-10 space-y-7 max-w-lg">
          <StaggerCard className="space-y-3">
            <p className="text-xs font-semibold uppercase tracking-widest text-[#60A5FA]">
              Real Estate Builder Command Center
            </p>
            <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl leading-tight">
              Centralized control over inventory, pricing, and sales integrity.
            </h1>
            <p className="text-sm leading-relaxed text-slate-300">
              Oversee multi-project apartment availability, enforce approved flat pricing, and audit authorized customer communications from one secure workspace.
            </p>
          </StaggerCard>

          <StaggerCard className="grid gap-2.5 sm:grid-cols-2">
            {PLATFORM_HIGHLIGHTS.map((item) => (
              <div
                key={item}
                className="flex items-center gap-2.5 rounded-xl border border-white/10 bg-white/5 px-3.5 py-2.5 text-xs font-medium text-slate-100 backdrop-blur-xs"
              >
                <CheckCircle2 className="h-4 w-4 shrink-0 text-[#3B82F6]" />
                <span>{item}</span>
              </div>
            ))}
          </StaggerCard>

          <StaggerCard className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-white/10 bg-[#0F172A]/75 p-4 backdrop-blur-xs">
              <div className="flex items-center gap-2 text-xs font-semibold text-white">
                <ShieldCheck className="h-4 w-4 text-[#3B82F6]" strokeWidth={1.8} />
                Server-Verified Access
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
                Role-verified access controls with encrypted rotating administrator sessions.
              </p>
            </div>
            <div className="rounded-xl border border-white/10 bg-[#0F172A]/75 p-4 backdrop-blur-xs">
              <div className="flex items-center gap-2 text-xs font-semibold text-white">
                <Building2 className="h-4 w-4 text-[#3B82F6]" strokeWidth={1.8} />
                Tenant Data Isolation
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
                Every employee account and customer record stays isolated to your company.
              </p>
            </div>
          </StaggerCard>
        </StaggerSection>

        <p className="relative z-10 text-xs text-slate-400">
          {BRAND_CONFIG.productName} — {BRAND_CONFIG.tagline}
        </p>
      </section>

      {/* Right Authentication Form Panel */}
      <section className="lg:col-span-6 flex items-center justify-center bg-[#F8FAFC] p-6 sm:p-12">
        <PageTransition className="w-full max-w-md rounded-2xl border border-[#E2E8F0] bg-white p-7 sm:p-8 shadow-elevated space-y-6">
          <div className="flex justify-center pb-1 lg:hidden">
            <BrandMark variant="stacked" imgClassName="h-24 w-auto" />
          </div>
          <div className="space-y-1.5">
            <h2 className="text-2xl font-bold tracking-tight text-[#0F172A]">
              Welcome back
            </h2>
            <p className="text-sm text-[#64748B]">
              Sign in with your administrator work email to open the BuildGuard AI dashboard.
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
            <div className="space-y-1.5">
              <label htmlFor="login-email" className="block text-sm font-medium text-[#0F172A]">
                Work email <span className="text-[#EF4444]">*</span>
              </label>
              <input
                id="login-email"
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
                disabled={isSubmitting}
                required
                className={`block w-full rounded-xl border bg-white px-3.5 py-2.5 text-sm text-[#0F172A] placeholder:text-slate-400 shadow-2xs transition-colors focus:outline-none focus:ring-2 ${
                  fieldErrors.email
                    ? 'border-[#EF4444] focus:border-[#EF4444] focus:ring-red-100'
                    : 'border-[#E2E8F0] focus:border-[#2563EB] focus:ring-blue-100'
                }`}
              />
              {fieldErrors.email && (
                <p className="text-xs text-[#EF4444]">{fieldErrors.email}</p>
              )}
            </div>

            <div className="space-y-1.5">
              <label htmlFor="login-password" className="block text-sm font-medium text-[#0F172A]">
                Password <span className="text-[#EF4444]">*</span>
              </label>
              <div className="relative">
                <input
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value)
                    if (fieldErrors.password) {
                      setFieldErrors((prev) => ({ ...prev, password: undefined }))
                    }
                  }}
                  disabled={isSubmitting}
                  required
                  className={`block w-full rounded-xl border bg-white px-3.5 py-2.5 pr-10 text-sm text-[#0F172A] placeholder:text-slate-400 shadow-2xs transition-colors focus:outline-none focus:ring-2 ${
                    fieldErrors.password
                      ? 'border-[#EF4444] focus:border-[#EF4444] focus:ring-red-100'
                      : 'border-[#E2E8F0] focus:border-[#2563EB] focus:ring-blue-100'
                  }`}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute inset-y-0 right-2.5 flex items-center text-slate-400 hover:text-[#0F172A]"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {fieldErrors.password && (
                <p className="text-xs text-[#EF4444]">{fieldErrors.password}</p>
              )}
            </div>

            <Button
              type="submit"
              size="lg"
              className="w-full rounded-xl"
              isLoading={isSubmitting}
            >
              {isSubmitting ? 'Signing in...' : 'Sign in'}
            </Button>
          </form>

          <div className="text-center">
            <Link
              to="/activate"
              className="text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8] hover:underline"
            >
              Have an employee invitation link or token? Activate account
            </Link>
          </div>

          <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 flex items-center justify-between gap-3">
            <div className="space-y-0.5">
              <p className="text-xs font-semibold text-[#0F172A]">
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
        </PageTransition>
      </section>
    </div>
  )
}
