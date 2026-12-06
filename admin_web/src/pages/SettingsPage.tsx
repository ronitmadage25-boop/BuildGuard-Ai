import { useState, type FormEvent } from 'react'
import { KeyRound, PhoneCall, ShieldCheck } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'

import { Button } from '../components/ui/Button'
import { AlertBanner } from '../components/ui/Feedback'
import { Input } from '../components/ui/Input'
import { Badge, Card } from '../components/ui/Primitives'
import { useAuth } from '../context/useAuth'
import { ApiError, authApi } from '../lib/api'

export function SettingsPage() {
  const { user, clearSessionWithNotice } = useAuth()
  const navigate = useNavigate()

  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [isSaving, setIsSaving] = useState(false)

  async function handleChangePassword(event: FormEvent) {
    event.preventDefault()
    setError(null)

    if (!currentPassword || !newPassword) {
      setError('Enter both your current and new password.')
      return
    }
    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.')
      return
    }

    setIsSaving(true)
    try {
      await authApi.changePassword(currentPassword, newPassword)
      clearSessionWithNotice(
        'Password updated successfully. All sessions were revoked — please sign in again.',
      )
      navigate('/login', { replace: true })
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to update password.',
      )
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <Card className="lg:col-span-6 p-6 space-y-5">
        <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-4">
          <div>
            <h2 className="text-base font-semibold text-[#0F172A]">
              Administrator Profile
            </h2>
            <p className="text-xs text-[#64748B]">
              Verified identity and tenant details from PostgreSQL.
            </p>
          </div>
          <ShieldCheck className="h-5 w-5 text-[#2563EB]" strokeWidth={1.8} />
        </div>

        <dl className="space-y-3 text-sm">
          <div className="flex justify-between gap-4">
            <dt className="text-[#64748B]">Full Name</dt>
            <dd className="font-medium text-[#0F172A]">
              {user?.profile?.full_name || '—'}
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-[#64748B]">Work Email</dt>
            <dd className="font-medium text-[#0F172A]">{user?.email}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-[#64748B]">Verified Role</dt>
            <dd>
              <Badge tone="navy">{user?.role}</Badge>
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-[#64748B]">Company</dt>
            <dd className="font-medium text-[#0F172A]">{user?.company.name}</dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-[#64748B]">Account Status</dt>
            <dd>
              <Badge tone="success">{user?.status}</Badge>
            </dd>
          </div>
          <div className="flex justify-between gap-4">
            <dt className="text-[#64748B]">Last Login</dt>
            <dd className="text-xs text-[#64748B]">
              {user?.last_login_at
                ? new Date(user.last_login_at).toLocaleString()
                : 'Current session'}
            </dd>
          </div>
        </dl>
      </Card>

      <Card className="lg:col-span-6 p-6 space-y-5">
        <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-4">
          <div>
            <h2 className="text-base font-semibold text-[#0F172A]">
              Change Password
            </h2>
            <p className="text-xs text-[#64748B]">
              Changing your password revokes all active web and mobile tokens.
            </p>
          </div>
          <KeyRound className="h-5 w-5 text-[#2563EB]" strokeWidth={1.8} />
        </div>

        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        <form onSubmit={handleChangePassword} className="space-y-4">
          <Input
            id="current-password"
            label="Current Password"
            type="password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            required
          />
          <Input
            id="new-password"
            label="New Password"
            type="password"
            hint="Minimum 10 characters with uppercase, lowercase, and a digit."
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            required
          />
          <Input
            id="confirm-password"
            label="Confirm New Password"
            type="password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            required
          />
          <Button type="submit" isLoading={isSaving}>
            Update Password
          </Button>
        </form>
      </Card>

      <Card className="lg:col-span-12 flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="flex items-center gap-3">
          <PhoneCall className="h-5 w-5 text-[#2563EB]" />
          <div>
            <h3 className="text-sm font-semibold text-[#0F172A]">
              Business Calling &amp; Office Network Settings
            </h3>
            <p className="text-xs text-[#64748B]">
              Manage office public IP/CIDR rules, Exotel readiness, recording consent disclosure, and employee cellular numbers.
            </p>
          </div>
        </div>
        <Link to="/calling-settings">
          <Button variant="outline">Open Calling Settings</Button>
        </Link>
      </Card>
    </div>
  )
}
