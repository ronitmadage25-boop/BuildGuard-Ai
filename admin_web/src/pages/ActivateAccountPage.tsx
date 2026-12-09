import { useEffect, useState, type FormEvent } from 'react'
import {
  ArrowLeft,
  CheckCircle2,
  KeyRound,
  ShieldCheck,
  Smartphone,
} from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'

import { ArchitecturalIllustration } from '../components/ArchitecturalIllustration'
import { BrandMark } from '../components/BrandMark'
import { BRAND_CONFIG } from '../config/branding'
import { Button } from '../components/ui/Button'
import { AlertBanner } from '../components/ui/Feedback'
import { Input } from '../components/ui/Input'
import { Badge, Skeleton } from '../components/ui/Primitives'
import { ApiError, authApi } from '../lib/api'
import { formatDateTime } from '../lib/format'
import type {
  ActivationResponse,
  ActivationTokenValidateResponse,
} from '../types/api'

function validateStrongPassword(password: string): string | null {
  if (password.length < 10) {
    return 'Password must be at least 10 characters long.'
  }
  if (!/[A-Z]/.test(password) || !/[a-z]/.test(password) || !/\d/.test(password)) {
    return 'Password must include uppercase, lowercase, and at least one number.'
  }
  return null
}

export function ActivateAccountPage() {
  const [searchParams] = useSearchParams()
  const initialUrlToken = (searchParams.get('token') || '').trim()

  const [tokenInput, setTokenInput] = useState(initialUrlToken)
  const [verifiedInfo, setVerifiedInfo] =
    useState<ActivationTokenValidateResponse | null>(null)
  const [checkingToken, setCheckingToken] = useState(Boolean(initialUrlToken))
  const [tokenError, setTokenError] = useState<string | null>(null)

  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [activated, setActivated] = useState<ActivationResponse | null>(null)

  useEffect(() => {
    if (!initialUrlToken) return
    let active = true
    authApi
      .validateActivationToken(initialUrlToken)
      .then((info) => {
        if (!active) return
        setVerifiedInfo(info)
        setTokenError(null)
      })
      .catch((err) => {
        if (!active) return
        setVerifiedInfo(null)
        setTokenError(
          err instanceof ApiError
            ? err.message
            : 'Unable to verify activation link.',
        )
      })
      .finally(() => {
        if (active) setCheckingToken(false)
      })
    return () => {
      active = false
    }
  }, [initialUrlToken])

  async function handleVerifyManualToken(event: FormEvent) {
    event.preventDefault()
    const trimmed = tokenInput.trim()
    if (trimmed.length < 16) {
      setTokenError('Enter the full activation token provided by your administrator.')
      return
    }
    setCheckingToken(true)
    setTokenError(null)
    try {
      const info = await authApi.validateActivationToken(trimmed)
      setVerifiedInfo(info)
    } catch (err) {
      setVerifiedInfo(null)
      setTokenError(
        err instanceof ApiError
          ? err.message
          : 'This activation token is invalid, revoked, or expired.',
      )
    } finally {
      setCheckingToken(false)
    }
  }

  async function handleActivateSubmit(event: FormEvent) {
    event.preventDefault()
    setFormError(null)

    const strengthError = validateStrongPassword(password)
    if (strengthError) {
      setFormError(strengthError)
      return
    }
    if (password !== confirmPassword) {
      setFormError('Passwords do not match.')
      return
    }

    setSubmitting(true)
    try {
      const result = await authApi.activateAccount(tokenInput.trim(), password)
      setActivated(result)
      setPassword('')
      setConfirmPassword('')
    } catch (err) {
      setFormError(
        err instanceof ApiError
          ? err.message
          : 'Unable to activate account. Request a fresh activation link.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-12 bg-[#F8FAFC]">
      {/* Left Architectural Panel */}
      <section className="hidden lg:flex lg:col-span-6 xl:col-span-7 flex-col justify-between bg-[#0F172A] p-12 text-white">
        <div className="flex items-center justify-between">
          <BrandMark dark variant="horizontal" imgClassName="h-10 w-auto max-w-[220px]" />
          <div className="inline-flex items-center gap-2 rounded-full border border-slate-700 bg-slate-900/70 px-3.5 py-1.5 text-xs font-medium text-slate-300">
            <KeyRound className="h-3.5 w-3.5 text-[#2563EB]" />
            <span>Single-Use Onboarding</span>
          </div>
        </div>

        <div className="my-auto max-w-xl space-y-8">
          <div className="space-y-4">
            <p className="text-xs font-semibold uppercase tracking-widest text-blue-400">
              Employee Onboarding Security
            </p>
            <h1 className="text-3xl xl:text-4xl font-semibold tracking-tight leading-tight text-white">
              Activate your BuildGuard AI company workspace.
            </h1>
            <p className="text-sm leading-relaxed text-slate-300">
              Set a private Argon2id-protected password using your single-use
              organization invitation link. Activation tokens expire automatically
              and cannot be reused.
            </p>
          </div>

          <ArchitecturalIllustration />

          <div className="grid grid-cols-2 gap-4 pt-2">
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <div className="flex items-center gap-2 text-xs font-semibold text-white">
                <ShieldCheck className="h-4 w-4 text-[#2563EB]" />
                <span>SHA-256 Token Verification</span>
              </div>
              <p className="mt-1.5 text-xs text-slate-400 leading-relaxed">
                Tokens are stored exclusively as cryptographic hashes and revoked
                immediately upon completion.
              </p>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
              <div className="flex items-center gap-2 text-xs font-semibold text-white">
                <Smartphone className="h-4 w-4 text-[#2563EB]" />
                <span>Role-Enforced Access</span>
              </div>
              <p className="mt-1.5 text-xs text-slate-400 leading-relaxed">
                Administrators access Web and Mobile; Salespersons authenticate
                on the Android/iOS mobile app.
              </p>
            </div>
          </div>
        </div>

        <p className="text-xs text-slate-400">
          {BRAND_CONFIG.productName} — {BRAND_CONFIG.tagline}
        </p>
      </section>

      {/* Right Activation Form Panel */}
      <section className="lg:col-span-6 xl:col-span-5 flex flex-col justify-center px-6 py-12 sm:px-12 bg-white">
        <div className="mx-auto w-full max-w-md space-y-6">
          <div className="flex justify-center lg:hidden pb-2">
            <BrandMark variant="stacked" imgClassName="h-20 w-auto" />
          </div>

          <Link
            to="/login"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-[#64748B] hover:text-[#0F172A]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Sign In
          </Link>

          {activated ? (
            <div className="space-y-5">
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-emerald-50 text-[#10B981]">
                <CheckCircle2 className="h-6 w-6" />
              </div>
              <div className="space-y-1.5">
                <h2 className="text-2xl font-semibold text-[#0F172A]">
                  Account Activated
                </h2>
                <p className="text-sm text-[#64748B]">
                  {activated.message} Your credentials for{' '}
                  <strong className="text-[#0F172A]">{activated.email}</strong> are
                  ready.
                </p>
              </div>

              <AlertBanner tone="success" title={`Verified Role: ${activated.role}`}>
                {activated.role === 'ADMIN'
                  ? 'You can sign in to the Admin Web Portal and the BuildGuard AI Mobile App.'
                  : 'Salesperson accounts sign in directly using the BuildGuard AI Mobile App.'}
              </AlertBanner>

              <Link to="/login" className="block">
                <Button size="lg" className="w-full">
                  {activated.role === 'ADMIN'
                    ? 'Continue to Admin Sign In'
                    : 'Return to Portal Login'}
                </Button>
              </Link>
            </div>
          ) : checkingToken ? (
            <div className="space-y-4">
              <Skeleton className="h-7 w-48" />
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : (
            <>
              <div className="space-y-1.5">
                <h2 className="text-2xl font-semibold tracking-tight text-[#0F172A]">
                  Activate Employee Account
                </h2>
                <p className="text-sm text-[#64748B]">
                  Verify your organization link and choose a strong password.
                </p>
              </div>

              {tokenError && (
                <AlertBanner tone="error" title="Activation Link Invalid">
                  {tokenError}
                </AlertBanner>
              )}

              {!verifiedInfo ? (
                <form onSubmit={handleVerifyManualToken} className="space-y-4">
                  <Input
                    id="manual-activation-token"
                    label="Activation Token"
                    required
                    value={tokenInput}
                    onChange={(e) => setTokenInput(e.target.value)}
                    placeholder="Paste the single-use token from your invite link"
                    hint="You can open an /activate?token=... link directly or paste the token here."
                  />
                  <Button type="submit" size="lg" className="w-full" isLoading={checkingToken}>
                    Verify Activation Token
                  </Button>
                </form>
              ) : (
                <div className="space-y-5">
                  <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-2 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[#0F172A]">
                        {verifiedInfo.full_name}
                      </span>
                      <Badge
                        tone={
                          verifiedInfo.role === 'ADMIN' ? 'navy' : 'primary'
                        }
                      >
                        {verifiedInfo.role}
                      </Badge>
                    </div>
                    <p className="text-[#64748B]">
                      {verifiedInfo.email} · {verifiedInfo.company_name}
                    </p>
                    <p className="text-[11px] text-[#64748B]">
                      Expires: {formatDateTime(verifiedInfo.expires_at)}
                    </p>
                  </div>

                  {formError && (
                    <AlertBanner tone="error" title="Could Not Activate">
                      {formError}
                    </AlertBanner>
                  )}

                  <form onSubmit={handleActivateSubmit} className="space-y-4">
                    <Input
                      id="activate-password"
                      label="Set Password"
                      type="password"
                      autoComplete="new-password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Minimum 10 characters"
                      hint="Use at least 10 characters with uppercase, lowercase, and a number."
                      disabled={submitting}
                    />
                    <Input
                      id="activate-confirm-password"
                      label="Confirm Password"
                      type="password"
                      autoComplete="new-password"
                      required
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="Re-enter your password"
                      disabled={submitting}
                    />
                    <Button
                      type="submit"
                      size="lg"
                      className="w-full"
                      isLoading={submitting}
                    >
                      Activate Account
                    </Button>
                  </form>
                </div>
              )}
            </>
          )}
        </div>
      </section>
    </div>
  )
}
