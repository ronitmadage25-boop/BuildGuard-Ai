import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Plus,
  RefreshCw,
  XCircle,
} from 'lucide-react'

import { Button } from '../components/ui/Button'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import { Select, Textarea } from '../components/ui/FormControls'
import { Input } from '../components/ui/Input'
import { Modal } from '../components/ui/Modal'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import {
  ApiError,
  bookingsApi,
  customersApi,
  employeesApi,
  propertiesApi,
} from '../lib/api'
import {
  BOOKING_STATUS_META,
  formatDateTime,
  formatINR,
  formatINRCompact,
  formatReservationCountdown,
  toNumber,
} from '../lib/format'
import type {
  BookingItem,
  BookingStatus,
  CustomerItem,
  EmployeeItem,
  PropertyUnitItem,
} from '../types/api'

export function BookingsPage() {
  const [bookings, setBookings] = useState<BookingItem[]>([])
  const [total, setTotal] = useState(0)
  const [statusFilter, setStatusFilter] = useState<BookingStatus | ''>('')
  const [customers, setCustomers] = useState<CustomerItem[]>([])
  const [units, setUnits] = useState<PropertyUnitItem[]>([])
  const [employees, setEmployees] = useState<EmployeeItem[]>([])

  const [loading, setLoading] = useState(true)
  const [expiring, setExpiring] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const [approveTarget, setApproveTarget] = useState<BookingItem | null>(null)
  const [rejectTarget, setRejectTarget] = useState<BookingItem | null>(null)
  const [cancelTarget, setCancelTarget] = useState<BookingItem | null>(null)
  const [cancelling, setCancelling] = useState(false)
  const [createOpen, setCreateOpen] = useState(false)
  const [nowMs, setNowMs] = useState(() => Date.now())

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 60000)
    return () => window.clearInterval(id)
  }, [])

  const loadBookings = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [bookingRes, custRes, propRes, empRows] = await Promise.all([
        bookingsApi.list({
          status: statusFilter || undefined,
          page: 1,
          page_size: 50,
        }),
        customersApi.list({ page: 1, page_size: 100 }),
        propertiesApi.list({ page: 1, page_size: 100 }),
        employeesApi.list(),
      ])
      setBookings(bookingRes.items)
      setTotal(bookingRes.total)
      setCustomers(custRes.items)
      setUnits(propRes.items)
      setEmployees(empRows)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load bookings.')
    } finally {
      setLoading(false)
    }
  }, [statusFilter])

  useEffect(() => {
    let active = true
    Promise.all([
      bookingsApi.list({
        status: statusFilter || undefined,
        page: 1,
        page_size: 50,
      }),
      customersApi.list({ page: 1, page_size: 100 }),
      propertiesApi.list({ page: 1, page_size: 100 }),
      employeesApi.list(),
    ])
      .then(([bookingRes, custRes, propRes, empRows]) => {
        if (!active) return
        setBookings(bookingRes.items)
        setTotal(bookingRes.total)
        setCustomers(custRes.items)
        setUnits(propRes.items)
        setEmployees(empRows)
        setError(null)
      })
      .catch((err) => {
        if (!active) return
        setError(err instanceof ApiError ? err.message : 'Unable to load bookings.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [statusFilter])

  const customerMap = useMemo(
    () => new Map(customers.map((c) => [c.id, c])),
    [customers],
  )
  const unitMap = useMemo(
    () => new Map(units.map((u) => [u.id, u])),
    [units],
  )
  const employeeMap = useMemo(
    () => new Map(employees.map((e) => [e.id, e])),
    [employees],
  )

  const pendingCount = bookings.filter((b) => b.status === 'PENDING_APPROVAL').length
  const exceptionCount = bookings.filter(
    (b) => b.status === 'PENDING_APPROVAL' && b.has_price_exception,
  ).length

  async function handleExpireStale() {
    setExpiring(true)
    setError(null)
    try {
      const res = await bookingsApi.expireStale()
      setFeedback(
        res.expired_count > 0
          ? `${res.expired_count} expired reservation(s) released back to AVAILABLE.`
          : 'No stale pending reservations found.',
      )
      await loadBookings()
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to run expiry sweep.',
      )
    } finally {
      setExpiring(false)
    }
  }

  async function handleConfirmCancel() {
    if (!cancelTarget) return
    setCancelling(true)
    try {
      await bookingsApi.cancel(cancelTarget.id, 'Cancelled by administrator')
      setCancelTarget(null)
      setFeedback('Booking cancelled and property unit availability updated.')
      await loadBookings()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Cancellation failed.')
    } finally {
      setCancelling(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-[#0F172A]">
            Booking Approvals & Price Discrepancy Control
          </h2>
          <p className="text-xs text-[#64748B]">
            Server-side comparison of proposed quotes against official approved
            flat prices prevents unauthorized over-quoting.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            onClick={() => void handleExpireStale()}
            isLoading={expiring}
          >
            Expire Stale Holds
          </Button>
          <Button
            size="sm"
            leftIcon={<Plus className="h-4 w-4" />}
            onClick={() => setCreateOpen(true)}
          >
            New Booking Request
          </Button>
        </div>
      </div>

      {exceptionCount > 0 && (
        <AlertBanner tone="warning" title="Price Variance Attention Required">
          {exceptionCount} pending booking request(s) show a proposed price
          mismatch against the builder-approved price snapshot. Explicit admin
          authorization is required to approve.
        </AlertBanner>
      )}

      {feedback && <AlertBanner tone="success">{feedback}</AlertBanner>}
      {error && (
        <AlertBanner
          tone="error"
          action={
            <Button size="sm" variant="outline" onClick={() => void loadBookings()}>
              Retry
            </Button>
          }
        >
          {error}
        </AlertBanner>
      )}

      {/* Filter Tabs */}
      <Card className="p-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              { value: '', label: `All (${total})` },
              {
                value: 'PENDING_APPROVAL',
                label: `Pending Approval${pendingCount > 0 ? ` (${pendingCount})` : ''}`,
              },
              { value: 'APPROVED', label: 'Approved' },
              { value: 'REJECTED', label: 'Rejected' },
              { value: 'CANCELLED', label: 'Cancelled' },
              { value: 'EXPIRED', label: 'Expired' },
            ] as const
          ).map((tab) => (
            <button
              key={tab.label}
              type="button"
              onClick={() => setStatusFilter(tab.value)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                statusFilter === tab.value
                  ? 'bg-[#0F172A] text-white'
                  : 'text-[#64748B] hover:bg-slate-100 hover:text-[#0F172A]'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </Card>

      {loading ? (
        <Card className="p-6 space-y-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full" />
          ))}
        </Card>
      ) : bookings.length === 0 ? (
        <EmptyState
          icon={<ClipboardCheck className="h-5 w-5" />}
          title="No booking requests found"
          description="Booking requests submitted by salespersons or administrators appear here with full approved-price variance verification."
        />
      ) : (
        <div className="space-y-4">
          {bookings.map((bk) => {
            const cust = customerMap.get(bk.customer_id)
            const unit = unitMap.get(bk.property_unit_id)
            const sp = employeeMap.get(bk.salesperson_id)
            const meta = BOOKING_STATUS_META[bk.status]
            const countdown = formatReservationCountdown(bk.reservation_expires_at, nowMs)
            const variance = toNumber(bk.price_variance_amount)

            return (
              <Card
                key={bk.id}
                className={`p-5 ${
                  bk.status === 'PENDING_APPROVAL' && bk.has_price_exception
                    ? 'border-amber-300 bg-amber-50/20'
                    : ''
                }`}
              >
                <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-bold text-[#0F172A]">
                        {bk.booking_reference}
                      </span>
                      <Badge tone={meta.tone}>{meta.label}</Badge>
                      {bk.has_price_exception ? (
                        <Badge tone="warning">
                          <AlertTriangle className="h-3 w-3" />
                          Price Exception ({variance >= 0 ? '+' : ''}
                          {formatINR(variance)})
                        </Badge>
                      ) : (
                        <Badge tone="success">Price Matches Approved Rate</Badge>
                      )}
                    </div>

                    <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-[#64748B]">
                      <span>
                        Unit:{' '}
                        <strong className="text-[#0F172A]">
                          {unit ? `${unit.unit_number} (${unit.property_type})` : bk.property_unit_id.slice(0, 8)}
                        </strong>
                      </span>
                      <span>
                        Buyer:{' '}
                        <strong className="text-[#0F172A]">
                          {cust ? `${cust.full_name} (${cust.primary_phone})` : bk.customer_id.slice(0, 8)}
                        </strong>
                      </span>
                      <span>
                        Salesperson:{' '}
                        <strong className="text-[#0F172A]">
                          {sp?.full_name || bk.salesperson_id.slice(0, 8)}
                        </strong>
                      </span>
                    </div>

                    <div className="grid grid-cols-1 gap-2 pt-1 sm:grid-cols-3 text-xs">
                      <div className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2">
                        <p className="text-[#64748B]">
                          Official Snapshot (v{bk.pricing_version_snapshot})
                        </p>
                        <p className="font-semibold tabular-nums text-[#0F172A]">
                          {formatINR(bk.approved_total_price_snapshot)}
                        </p>
                      </div>
                      <div className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2">
                        <p className="text-[#64748B]">Quoted / Proposed Price</p>
                        <p
                          className={`font-semibold tabular-nums ${
                            bk.has_price_exception ? 'text-[#B45309]' : 'text-[#0F172A]'
                          }`}
                        >
                          {formatINR(bk.proposed_price)} (
                          {formatINRCompact(bk.proposed_price)})
                        </p>
                      </div>
                      <div className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2">
                        <p className="text-[#64748B]">Booking Token & Expiry</p>
                        <p className="font-semibold text-[#0F172A]">
                          {bk.booking_amount
                            ? formatINR(bk.booking_amount)
                            : 'No token recorded'}
                        </p>
                      </div>
                    </div>

                    {bk.status === 'PENDING_APPROVAL' && (
                      <p
                        className={`inline-flex items-center gap-1.5 text-xs font-medium ${
                          countdown.isExpired
                            ? 'text-[#EF4444]'
                            : countdown.isUrgent
                              ? 'text-[#B45309]'
                              : 'text-[#64748B]'
                        }`}
                      >
                        <Clock className="h-3.5 w-3.5" />
                        Reservation Hold: {countdown.label} (expires{' '}
                        {formatDateTime(bk.reservation_expires_at)})
                      </p>
                    )}

                    {bk.review_remarks && (
                      <p className="text-xs text-[#64748B]">
                        Review Remarks: {bk.review_remarks}
                      </p>
                    )}
                  </div>

                  {/* Admin Actions */}
                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    {bk.status === 'PENDING_APPROVAL' && (
                      <>
                        <Button
                          size="sm"
                          variant="outline"
                          leftIcon={<XCircle className="h-3.5 w-3.5 text-[#EF4444]" />}
                          onClick={() => setRejectTarget(bk)}
                        >
                          Reject
                        </Button>
                        <Button
                          size="sm"
                          leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
                          onClick={() => setApproveTarget(bk)}
                        >
                          Approve
                        </Button>
                      </>
                    )}
                    {(bk.status === 'PENDING_APPROVAL' ||
                      bk.status === 'APPROVED') && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setCancelTarget(bk)}
                      >
                        Cancel
                      </Button>
                    )}
                  </div>
                </div>
              </Card>
            )
          })}
        </div>
      )}

      {/* Modals */}
      {approveTarget && (
        <ApproveBookingModal
          booking={approveTarget}
          onClose={() => setApproveTarget(null)}
          onApproved={async () => {
            setApproveTarget(null)
            setFeedback('Booking approved and unit marked BOOKED.')
            await loadBookings()
          }}
        />
      )}

      {rejectTarget && (
        <RejectBookingModal
          booking={rejectTarget}
          onClose={() => setRejectTarget(null)}
          onRejected={async () => {
            setRejectTarget(null)
            setFeedback('Booking rejected and unit released to AVAILABLE.')
            await loadBookings()
          }}
        />
      )}

      <ConfirmDialog
        open={Boolean(cancelTarget)}
        onClose={() => setCancelTarget(null)}
        onConfirm={handleConfirmCancel}
        title="Cancel Booking?"
        description={
          cancelTarget
            ? `Cancelling ${cancelTarget.booking_reference} returns the linked property unit back to AVAILABLE status.`
            : undefined
        }
        confirmLabel="Cancel Booking"
        tone="danger"
        isLoading={cancelling}
      />

      {createOpen && (
        <CreateBookingModal
          open={createOpen}
          customers={customers}
          units={units.filter((u) => u.availability_status === 'AVAILABLE')}
          onClose={() => setCreateOpen(false)}
          onCreated={async (created) => {
            setCreateOpen(false)
            setFeedback(`Booking request ${created.booking_reference} submitted.`)
            await loadBookings()
          }}
        />
      )}
    </div>
  )
}

function ApproveBookingModal({
  booking,
  onClose,
  onApproved,
}: {
  booking: BookingItem
  onClose: () => void
  onApproved: () => void
}) {
  const [authorizeException, setAuthorizeException] = useState(false)
  const [remarks, setRemarks] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (booking.has_price_exception && !authorizeException) {
      setError('You must check authorization to approve a price exception.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      await bookingsApi.approve(booking.id, {
        authorize_price_exception: booking.has_price_exception
          ? authorizeException
          : false,
        review_remarks: remarks.trim() || null,
      })
      onApproved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Approval failed.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={`Approve Booking — ${booking.booking_reference}`}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 text-xs space-y-1.5">
          <div className="flex justify-between">
            <span className="text-[#64748B]">Official Approved Snapshot</span>
            <span className="font-semibold text-[#0F172A]">
              {formatINR(booking.approved_total_price_snapshot)}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-[#64748B]">Proposed Quote</span>
            <span className="font-semibold text-[#0F172A]">
              {formatINR(booking.proposed_price)}
            </span>
          </div>
          {booking.has_price_exception && (
            <div className="flex justify-between border-t border-[#E2E8F0] pt-1.5 font-semibold text-[#B45309]">
              <span>Price Discrepancy</span>
              <span>
                {toNumber(booking.price_variance_amount) >= 0 ? '+' : ''}
                {formatINR(booking.price_variance_amount)}
              </span>
            </div>
          )}
        </div>

        {booking.has_price_exception && (
          <label className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-xs text-amber-950">
            <input
              type="checkbox"
              checked={authorizeException}
              onChange={(e) => setAuthorizeException(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-amber-400 text-[#2563EB]"
            />
            <span>
              <strong>Explicit Price Exception Authorization:</strong> I confirm
              approving this quote variance (
              {formatINR(booking.price_variance_amount)}) above/below the official
              flat price.
            </span>
          </label>
        )}

        <Textarea
          id="app-remarks"
          label="Approval Remarks (Optional)"
          value={remarks}
          onChange={(e) => setRemarks(e.target.value)}
        />

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saving}>
            Approve Booking
          </Button>
        </div>
      </form>
    </Modal>
  )
}

function RejectBookingModal({
  booking,
  onClose,
  onRejected,
}: {
  booking: BookingItem
  onClose: () => void
  onRejected: () => void
}) {
  const [remarks, setRemarks] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      await bookingsApi.reject(booking.id, remarks.trim())
      onRejected()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Rejection failed.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={`Reject Booking — ${booking.booking_reference}`}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}
        <Textarea
          id="rej-remarks"
          label="Rejection Reason (Required)"
          required
          minLength={3}
          value={remarks}
          onChange={(e) => setRemarks(e.target.value)}
          placeholder="e.g., Proposed price exceeds approved flat rate sheet."
        />
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="danger" isLoading={saving}>
            Reject Request
          </Button>
        </div>
      </form>
    </Modal>
  )
}

function CreateBookingModal({
  open,
  customers,
  units,
  onClose,
  onCreated,
}: {
  open: boolean
  customers: CustomerItem[]
  units: PropertyUnitItem[]
  onClose: () => void
  onCreated: (booking: BookingItem) => void
}) {
  const [customerId, setCustomerId] = useState(customers[0]?.id || '')
  const [unitId, setUnitId] = useState(units[0]?.id || '')
  const [proposedPrice, setProposedPrice] = useState(
    units[0] ? String(toNumber(units[0].approved_total_price)) : '',
  )
  const [bookingAmount, setBookingAmount] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const selectedUnit = units.find((u) => u.id === unitId)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!customerId || !unitId) {
      setError('Select a customer and an available property unit.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      const created = await bookingsApi.create({
        customer_id: customerId,
        property_unit_id: unitId,
        proposed_price: proposedPrice ? Number(proposedPrice) : null,
        booking_amount: bookingAmount ? Number(bookingAmount) : null,
      })
      onCreated(created)
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to submit booking.',
      )
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Submit Booking Request">
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        <Select
          id="bk-cust"
          label="Customer"
          required
          value={customerId}
          onChange={(e) => setCustomerId(e.target.value)}
        >
          <option value="">Select Customer</option>
          {customers.map((c) => (
            <option key={c.id} value={c.id}>
              {c.full_name} ({c.primary_phone})
            </option>
          ))}
        </Select>

        <Select
          id="bk-unit"
          label="Available Property Unit"
          required
          value={unitId}
          onChange={(e) => {
            const nextId = e.target.value
            setUnitId(nextId)
            const matched = units.find((u) => u.id === nextId)
            if (matched) {
              setProposedPrice(String(toNumber(matched.approved_total_price)))
            }
          }}
        >
          <option value="">Select Available Unit</option>
          {units.map((u) => (
            <option key={u.id} value={u.id}>
              {u.unit_number} · {u.property_type} — {formatINR(u.approved_total_price)}
            </option>
          ))}
        </Select>

        {selectedUnit && (
          <p className="text-xs text-[#64748B]">
            Builder Approved Total:{' '}
            <strong className="text-[#0F172A]">
              {formatINR(selectedUnit.approved_total_price)}
            </strong>
          </p>
        )}

        <div className="grid grid-cols-2 gap-3">
          <Input
            id="bk-price"
            label="Quoted Total Price (₹)"
            type="number"
            min={1}
            value={proposedPrice}
            onChange={(e) => setProposedPrice(e.target.value)}
          />
          <Input
            id="bk-amount"
            label="Booking Token Amount (₹)"
            type="number"
            min={0}
            value={bookingAmount}
            onChange={(e) => setBookingAmount(e.target.value)}
            placeholder="100000"
          />
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saving} disabled={!customerId || !unitId}>
            Submit Booking Hold
          </Button>
        </div>
      </form>
    </Modal>
  )
}
