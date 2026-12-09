import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  Check,
  Copy,
  ExternalLink,
  KeyRound,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  UserCheck,
  UserX,
  Users,
} from 'lucide-react'

import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { Button } from '../components/ui/Button'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import { Input } from '../components/ui/Input'
import { Modal } from '../components/ui/Modal'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import { useAuth } from '../context/useAuth'
import { ApiError, employeesApi } from '../lib/api'
import type {
  AccountStatus,
  EmployeeItem,
  UserRole,
} from '../types/api'

function statusBadge(status: AccountStatus) {
  switch (status) {
    case 'ACTIVE':
      return <Badge tone="success">Active</Badge>
    case 'PENDING_ACTIVATION':
      return <Badge tone="warning">Pending Activation</Badge>
    case 'DISABLED':
      return <Badge tone="error">Disabled</Badge>
  }
}

export function EmployeesPage() {
  const { user: currentUser } = useAuth()
  const [employees, setEmployees] = useState<EmployeeItem[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)

  const [searchQuery, setSearchQuery] = useState('')
  const [roleFilter, setRoleFilter] = useState<'ALL' | UserRole>('ALL')
  const [statusFilter, setStatusFilter] = useState<'ALL' | AccountStatus>('ALL')

  const [isCreateOpen, setIsCreateOpen] = useState(false)
  const [formState, setFormState] = useState({
    full_name: '',
    email: '',
    phone: '',
    employee_code: '',
    designation: '',
    role: 'SALESPERSON' as UserRole,
  })
  const [formError, setFormError] = useState<string | null>(null)
  const [isCreating, setIsCreating] = useState(false)

  const [activationLinkInfo, setActivationLinkInfo] = useState<{
    fullName: string
    email: string
    role: UserRole
    status: AccountStatus
    activationToken: string | null
    expiresAt: string
    isRegenerated?: boolean
  } | null>(null)
  const [copiedMode, setCopiedMode] = useState<'link' | 'token' | null>(null)
  const [revokeTarget, setRevokeTarget] = useState<EmployeeItem | null>(null)
  const [isRevokingToken, setIsRevokingToken] = useState(false)
  const [regeneratingId, setRegeneratingId] = useState<string | null>(null)

  const [statusTarget, setStatusTarget] = useState<{
    employee: EmployeeItem
    nextStatus: 'ACTIVE' | 'DISABLED'
  } | null>(null)
  const [isUpdatingStatus, setIsUpdatingStatus] = useState(false)
  const [actionFeedback, setActionFeedback] = useState<{
    tone: 'success' | 'error'
    message: string
  } | null>(null)

  const fetchEmployees = useCallback(async () => {
    setIsLoading(true)
    setLoadError(null)
    try {
      const data = await employeesApi.list()
      setEmployees(data)
    } catch (err) {
      setLoadError(
        err instanceof ApiError ? err.message : 'Unable to load employees.',
      )
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    employeesApi
      .list()
      .then((data) => {
        if (!active) return
        setEmployees(data)
        setLoadError(null)
        setIsLoading(false)
      })
      .catch((err) => {
        if (!active) return
        setLoadError(
          err instanceof ApiError ? err.message : 'Unable to load employees.',
        )
        setIsLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const activeAdminCount = useMemo(
    () =>
      employees.filter(
        (emp) => emp.role === 'ADMIN' && emp.status === 'ACTIVE' && emp.is_active,
      ).length,
    [employees],
  )

  const filteredEmployees = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    return employees.filter((emp) => {
      if (roleFilter !== 'ALL' && emp.role !== roleFilter) return false
      if (statusFilter !== 'ALL' && emp.status !== statusFilter) return false
      if (!query) return true
      return (
        emp.full_name.toLowerCase().includes(query) ||
        emp.email.toLowerCase().includes(query) ||
        (emp.employee_code?.toLowerCase().includes(query) ?? false) ||
        (emp.designation?.toLowerCase().includes(query) ?? false)
      )
    })
  }, [employees, searchQuery, roleFilter, statusFilter])

  async function handleCreateEmployee(event: FormEvent) {
    event.preventDefault()
    setFormError(null)

    if (formState.full_name.trim().length < 2) {
      setFormError('Full name must be at least 2 characters.')
      return
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(formState.email.trim())) {
      setFormError('Enter a valid corporate email address.')
      return
    }

    setIsCreating(true)
    try {
      const created = await employeesApi.create({
        full_name: formState.full_name.trim(),
        email: formState.email.trim(),
        phone: formState.phone.trim() || null,
        employee_code: formState.employee_code.trim() || null,
        designation: formState.designation.trim() || null,
        role: formState.role,
      })
      setEmployees((prev) => [created, ...prev])
      setIsCreateOpen(false)
      setFormState({
        full_name: '',
        email: '',
        phone: '',
        employee_code: '',
        designation: '',
        role: 'SALESPERSON',
      })
      setActivationLinkInfo({
        fullName: created.full_name,
        email: created.email,
        role: created.role,
        status: created.status,
        activationToken: created.activation_token,
        expiresAt: created.activation_expires_at,
      })
      setCopiedMode(null)
      setActionFeedback({
        tone: 'success',
        message: `Employee account created for ${created.email} (${created.status}).`,
      })
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : 'Unable to create employee account.',
      )
    } finally {
      setIsCreating(false)
    }
  }

  async function handleConfirmStatusChange() {
    if (!statusTarget) return
    setIsUpdatingStatus(true)
    setActionFeedback(null)
    try {
      const updated = await employeesApi.updateStatus(
        statusTarget.employee.id,
        statusTarget.nextStatus,
      )
      setEmployees((prev) =>
        prev.map((emp) => (emp.id === updated.id ? updated : emp)),
      )
      setActionFeedback({
        tone: 'success',
        message: `${updated.full_name} is now ${updated.status}.`,
      })
      setStatusTarget(null)
    } catch (err) {
      setActionFeedback({
        tone: 'error',
        message:
          err instanceof ApiError ? err.message : 'Failed to update employee status.',
      })
      setStatusTarget(null)
    } finally {
      setIsUpdatingStatus(false)
    }
  }

  async function handleCopyText(text: string, mode: 'link' | 'token') {
    await navigator.clipboard.writeText(text)
    setCopiedMode(mode)
  }

  async function handleRegenerateToken(emp: EmployeeItem) {
    setRegeneratingId(emp.id)
    setActionFeedback(null)
    try {
      const res = await employeesApi.regenerateActivationToken(emp.id)
      setActivationLinkInfo({
        fullName: emp.full_name,
        email: res.email,
        role: emp.role,
        status: res.status,
        activationToken: res.activation_token,
        expiresAt: res.activation_expires_at,
        isRegenerated: true,
      })
      setCopiedMode(null)
      setActionFeedback({
        tone: 'success',
        message: `Generated a new activation link for ${emp.full_name}. Prior links were revoked.`,
      })
    } catch (err) {
      setActionFeedback({
        tone: 'error',
        message:
          err instanceof ApiError
            ? err.message
            : 'Unable to regenerate activation link.',
      })
    } finally {
      setRegeneratingId(null)
    }
  }

  async function handleConfirmRevokeToken() {
    if (!revokeTarget) return
    setIsRevokingToken(true)
    setActionFeedback(null)
    try {
      await employeesApi.revokeActivationToken(revokeTarget.id)
      setActionFeedback({
        tone: 'success',
        message: `Pending activation link(s) revoked for ${revokeTarget.full_name}. Issue a new link whenever ready.`,
      })
      setRevokeTarget(null)
    } catch (err) {
      setActionFeedback({
        tone: 'error',
        message:
          err instanceof ApiError
            ? err.message
            : 'Failed to revoke pending activation link.',
      })
      setRevokeTarget(null)
    } finally {
      setIsRevokingToken(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Header Bar */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-[#0F172A]">
            Employee Directory & Access Control
          </h2>
          <p className="text-sm text-[#64748B]">
            Provision staff accounts and manage active access strictly within{' '}
            {currentUser?.company.name}.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <Button
            variant="outline"
            size="md"
            onClick={() => void fetchEmployees()}
            leftIcon={<RefreshCw className="h-4 w-4" />}
          >
            Refresh
          </Button>
          <Button
            variant="primary"
            size="md"
            onClick={() => {
              setFormError(null)
              setIsCreateOpen(true)
            }}
            leftIcon={<Plus className="h-4 w-4" />}
          >
            Add Employee
          </Button>
        </div>
      </div>

      {actionFeedback && (
        <AlertBanner tone={actionFeedback.tone}>
          {actionFeedback.message}
        </AlertBanner>
      )}

      {loadError && (
        <AlertBanner
          tone="error"
          title="Unable to load employees"
          action={
            <Button size="sm" variant="outline" onClick={() => void fetchEmployees()}>
              Retry
            </Button>
          }
        >
          {loadError}
        </AlertBanner>
      )}

      {/* Search & Filters */}
      <Card className="p-4">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div className="relative flex-1 max-w-md">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]" />
            <input
              type="search"
              aria-label="Search employees"
              placeholder="Search by name, email, or employee code..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="block w-full rounded-lg border border-[#E2E8F0] bg-white py-2 pl-9 pr-3 text-sm text-[#0F172A] placeholder:text-slate-400 focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <select
              aria-label="Filter by role"
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value as 'ALL' | UserRole)}
              className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
            >
              <option value="ALL">All Roles</option>
              <option value="ADMIN">Admin</option>
              <option value="SALESPERSON">Salesperson</option>
            </select>

            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) =>
                setStatusFilter(e.target.value as 'ALL' | AccountStatus)
              }
              className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-xs font-medium text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
            >
              <option value="ALL">All Statuses</option>
              <option value="ACTIVE">Active</option>
              <option value="PENDING_ACTIVATION">Pending Activation</option>
              <option value="DISABLED">Disabled</option>
            </select>
          </div>
        </div>
      </Card>

      {/* Employees Table */}
      {isLoading ? (
        <Card className="p-6 space-y-4">
          <Skeleton className="h-6 w-48" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </Card>
      ) : filteredEmployees.length === 0 ? (
        <EmptyState
          icon={<Users className="h-5 w-5" />}
          title="No employees match the current filters"
          description="Create an employee account to issue secure onboarding credentials, or adjust your search and filter criteria."
          action={
            <Button
              variant="primary"
              onClick={() => setIsCreateOpen(true)}
              leftIcon={<Plus className="h-4 w-4" />}
            >
              Add Employee
            </Button>
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-sm">
              <thead className="bg-[#F8FAFC] text-xs font-semibold uppercase tracking-wider text-[#64748B]">
                <tr>
                  <th scope="col" className="px-5 py-3.5">
                    Employee
                  </th>
                  <th scope="col" className="px-5 py-3.5">
                    Role
                  </th>
                  <th scope="col" className="px-5 py-3.5">
                    Status
                  </th>
                  <th scope="col" className="px-5 py-3.5">
                    Code / Designation
                  </th>
                  <th scope="col" className="px-5 py-3.5 text-right">
                    Access Control
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] bg-white">
                {filteredEmployees.map((emp) => {
                  const isSelf = emp.id === currentUser?.id
                  const isDisabled = emp.status === 'DISABLED'
                  const isPending = emp.status === 'PENDING_ACTIVATION'
                  const isLastActiveAdmin =
                    emp.role === 'ADMIN' &&
                    emp.status === 'ACTIVE' &&
                    activeAdminCount <= 1

                  return (
                    <tr key={emp.id} className="hover:bg-[#F8FAFC]/70 transition-colors">
                      <td className="px-5 py-4">
                        <div className="font-medium text-[#0F172A]">
                          {emp.full_name}
                        </div>
                        <div className="text-xs text-[#64748B]">{emp.email}</div>
                        {emp.phone && (
                          <div className="text-xs text-[#64748B]">{emp.phone}</div>
                        )}
                      </td>
                      <td className="px-5 py-4">
                        <Badge tone={emp.role === 'ADMIN' ? 'navy' : 'primary'}>
                          {emp.role}
                        </Badge>
                      </td>
                      <td className="px-5 py-4">{statusBadge(emp.status)}</td>
                      <td className="px-5 py-4 text-xs text-[#64748B]">
                        <div className="font-medium text-[#0F172A]">
                          {emp.designation || '—'}
                        </div>
                        <div>{emp.employee_code || 'No code'}</div>
                      </td>
                      <td className="px-5 py-4 text-right">
                        {isSelf ? (
                          <span className="inline-flex items-center gap-1 text-xs font-medium text-[#64748B]">
                            <ShieldAlert className="h-3.5 w-3.5" />
                            Current Session
                          </span>
                        ) : isLastActiveAdmin ? (
                          <span className="inline-flex items-center gap-1 text-xs font-medium text-[#64748B]">
                            <ShieldAlert className="h-3.5 w-3.5 text-[#2563EB]" />
                            Protected (Last Admin)
                          </span>
                        ) : isPending ? (
                          <div className="inline-flex flex-wrap justify-end gap-1.5">
                            <Button
                              size="sm"
                              variant="outline"
                              isLoading={regeneratingId === emp.id}
                              onClick={() => void handleRegenerateToken(emp)}
                              leftIcon={<KeyRound className="h-3.5 w-3.5 text-[#2563EB]" />}
                            >
                              Regenerate Link
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => setRevokeTarget(emp)}
                            >
                              Revoke Link
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() =>
                                setStatusTarget({
                                  employee: emp,
                                  nextStatus: 'DISABLED',
                                })
                              }
                            >
                              Disable
                            </Button>
                          </div>
                        ) : isDisabled ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() =>
                              setStatusTarget({
                                employee: emp,
                                nextStatus: 'ACTIVE',
                              })
                            }
                            leftIcon={<UserCheck className="h-3.5 w-3.5 text-[#10B981]" />}
                          >
                            Activate
                          </Button>
                        ) : (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() =>
                              setStatusTarget({
                                employee: emp,
                                nextStatus: 'DISABLED',
                              })
                            }
                            leftIcon={<UserX className="h-3.5 w-3.5 text-[#EF4444]" />}
                          >
                            Disable
                          </Button>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Create Employee Modal */}
      <Modal
        open={isCreateOpen}
        onClose={() => !isCreating && setIsCreateOpen(false)}
        title="Create Employee Account"
        description="Accounts begin in PENDING_ACTIVATION and require single-use token activation."
      >
        <form onSubmit={handleCreateEmployee} className="space-y-4">
          {formError && <AlertBanner tone="error">{formError}</AlertBanner>}

          <Input
            id="emp-full-name"
            label="Full Name"
            placeholder="Priya Kulkarni"
            value={formState.full_name}
            onChange={(e) =>
              setFormState((prev) => ({ ...prev, full_name: e.target.value }))
            }
            required
          />

          <Input
            id="emp-email"
            label="Work Email"
            type="email"
            placeholder="priya@company.in"
            value={formState.email}
            onChange={(e) =>
              setFormState((prev) => ({ ...prev, email: e.target.value }))
            }
            required
          />

          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              id="emp-phone"
              label="Phone (Optional)"
              placeholder="+919820012345"
              value={formState.phone}
              onChange={(e) =>
                setFormState((prev) => ({ ...prev, phone: e.target.value }))
              }
            />
            <Input
              id="emp-code"
              label="Employee Code (Optional)"
              placeholder="EMP-101"
              value={formState.employee_code}
              onChange={(e) =>
                setFormState((prev) => ({ ...prev, employee_code: e.target.value }))
              }
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              id="emp-designation"
              label="Designation (Optional)"
              placeholder="Senior Sales Executive"
              value={formState.designation}
              onChange={(e) =>
                setFormState((prev) => ({ ...prev, designation: e.target.value }))
              }
            />

            <div className="space-y-1.5">
              <label
                htmlFor="emp-role"
                className="block text-sm font-medium text-[#0F172A]"
              >
                Role
              </label>
              <select
                id="emp-role"
                value={formState.role}
                onChange={(e) =>
                  setFormState((prev) => ({
                    ...prev,
                    role: e.target.value as UserRole,
                  }))
                }
                className="block w-full rounded-lg border border-[#E2E8F0] bg-white px-3.5 py-2.5 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
              >
                <option value="SALESPERSON">SALESPERSON (Mobile Only)</option>
                <option value="ADMIN">ADMIN (Web & Mobile)</option>
              </select>
            </div>
          </div>

          <div className="flex justify-end gap-2.5 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsCreateOpen(false)}
              disabled={isCreating}
            >
              Cancel
            </Button>
            <Button type="submit" isLoading={isCreating}>
              Create Employee
            </Button>
          </div>
        </form>
      </Modal>

      {/* Secure Activation Link & Dev Token Handoff Modal */}
      <Modal
        open={Boolean(activationLinkInfo)}
        onClose={() => setActivationLinkInfo(null)}
        title={
          activationLinkInfo?.isRegenerated
            ? 'New Activation Link Issued'
            : 'Employee Account Provisioned'
        }
        description="Share this single-use activation link securely with the employee. Email delivery is not configured in local development."
      >
        {activationLinkInfo && (() => {
          const linkUrl = activationLinkInfo.activationToken
            ? `${window.location.origin}/activate?token=${encodeURIComponent(activationLinkInfo.activationToken)}`
            : null
          return (
            <div className="space-y-4">
              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs space-y-1.5">
                <p>
                  <span className="font-semibold text-[#0F172A]">Employee:</span>{' '}
                  {activationLinkInfo.fullName} ({activationLinkInfo.email})
                </p>
                <p>
                  <span className="font-semibold text-[#0F172A]">Role:</span>{' '}
                  {activationLinkInfo.role}
                </p>
                <p>
                  <span className="font-semibold text-[#0F172A]">Expires:</span>{' '}
                  {new Date(activationLinkInfo.expiresAt).toLocaleString()}
                </p>
              </div>

              {linkUrl && activationLinkInfo.activationToken ? (
                <div className="space-y-3">
                  <div className="space-y-1.5">
                    <p className="text-xs font-medium text-[#0F172A]">
                      Secure Activation Link (Single-Use)
                    </p>
                    <div className="flex items-center gap-2 rounded-lg border border-blue-200 bg-blue-50/70 p-3">
                      <code className="flex-1 break-all text-xs font-mono text-[#0F172A]">
                        {linkUrl}
                      </code>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => void handleCopyText(linkUrl, 'link')}
                        leftIcon={
                          copiedMode === 'link' ? (
                            <Check className="h-3.5 w-3.5 text-[#10B981]" />
                          ) : (
                            <Copy className="h-3.5 w-3.5" />
                          )
                        }
                      >
                        {copiedMode === 'link' ? 'Copied' : 'Copy Link'}
                      </Button>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <button
                      type="button"
                      onClick={() =>
                        void handleCopyText(
                          activationLinkInfo.activationToken!,
                          'token',
                        )
                      }
                      className="font-medium text-[#2563EB] hover:underline"
                    >
                      {copiedMode === 'token'
                        ? 'Copied raw token for Mobile App'
                        : 'Copy raw token for Mobile App'}
                    </button>
                    <a
                      href={linkUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-[#0F172A] hover:text-[#2563EB]"
                    >
                      Open Activation Page <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>

                  <p className="text-[11px] text-[#64748B]">
                    Single-use encrypted activation link. Share manually via a
                    secure channel; automated email delivery requires a configured
                    mail provider.
                  </p>
                </div>
              ) : (
                <AlertBanner tone="info">
                  Activation tokens are withheld in production API responses.
                  Use your configured invitation transport.
                </AlertBanner>
              )}

              <div className="flex justify-end pt-2">
                <Button onClick={() => setActivationLinkInfo(null)}>Done</Button>
              </div>
            </div>
          )
        })()}
      </Modal>

      <ConfirmDialog
        open={Boolean(revokeTarget)}
        onClose={() => !isRevokingToken && setRevokeTarget(null)}
        onConfirm={handleConfirmRevokeToken}
        title="Revoke Pending Activation Link?"
        description={
          revokeTarget
            ? `Revoking active links for ${revokeTarget.full_name} prevents activation until you regenerate a new link.`
            : undefined
        }
        confirmLabel="Revoke Activation Links"
        tone="danger"
        isLoading={isRevokingToken}
      />

      {/* Confirm Status Change Modal */}
      <Modal
        open={Boolean(statusTarget)}
        onClose={() => !isUpdatingStatus && setStatusTarget(null)}
        title={
          statusTarget?.nextStatus === 'DISABLED'
            ? 'Disable Employee Account'
            : 'Activate Employee Account'
        }
        description={
          statusTarget?.nextStatus === 'DISABLED'
            ? 'All active JWT and refresh tokens for this employee will be revoked immediately.'
            : 'The employee will regain sign-in access using their active credentials.'
        }
      >
        {statusTarget && (
          <div className="space-y-5">
            <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-sm">
              <p className="font-semibold text-[#0F172A]">
                {statusTarget.employee.full_name}
              </p>
              <p className="text-xs text-[#64748B]">{statusTarget.employee.email}</p>
            </div>

            <div className="flex justify-end gap-2.5">
              <Button
                variant="outline"
                onClick={() => setStatusTarget(null)}
                disabled={isUpdatingStatus}
              >
                Cancel
              </Button>
              <Button
                variant={
                  statusTarget.nextStatus === 'DISABLED' ? 'danger' : 'primary'
                }
                isLoading={isUpdatingStatus}
                onClick={() => void handleConfirmStatusChange()}
              >
                {statusTarget.nextStatus === 'DISABLED'
                  ? 'Confirm Disable'
                  : 'Confirm Activate'}
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
