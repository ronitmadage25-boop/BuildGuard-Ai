import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  History,
  IndianRupee,
  LayoutGrid,
  List,
  Plus,
  Search,
} from 'lucide-react'
import { useSearchParams } from 'react-router-dom'

import { Button } from '../components/ui/Button'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { Drawer } from '../components/ui/Drawer'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import { Select, Textarea } from '../components/ui/FormControls'
import { Input } from '../components/ui/Input'
import { Modal } from '../components/ui/Modal'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import { ApiError, projectsApi, propertiesApi } from '../lib/api'
import {
  AVAILABILITY_STATUS_META,
  CONSTRUCTION_STATUS_META,
  formatDateTime,
  formatINR,
  formatINRCompact,
  toNumber,
} from '../lib/format'
import type {
  AvailabilityStatus,
  ConstructionStatus,
  FloorItem,
  ProjectItem,
  PropertyPriceHistoryItem,
  PropertyUnitItem,
  WingItem,
} from '../types/api'

const PROPERTY_TYPES = ['1 BHK', '2 BHK', '3 BHK', '4 BHK', 'PENTHOUSE', 'SHOP', 'OFFICE']

export function InventoryPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const initialProject = searchParams.get('project') || ''
  const initialUnit = searchParams.get('unit') || ''

  const [projects, setProjects] = useState<ProjectItem[]>([])
  const [wings, setWings] = useState<WingItem[]>([])
  const [floors, setFloors] = useState<FloorItem[]>([])

  const [units, setUnits] = useState<PropertyUnitItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const pageSize = 40

  const [projectId, setProjectId] = useState(initialProject)
  const [wingId, setWingId] = useState('')
  const [availability, setAvailability] = useState<AvailabilityStatus | ''>('')
  const [construction, setConstruction] = useState<ConstructionStatus | ''>('')
  const [propertyType, setPropertyType] = useState('')
  const [search, setSearch] = useState('')
  const [sortBy, setSortBy] = useState<'newest' | 'price_asc' | 'price_desc' | 'unit_asc'>('unit_asc')
  const [viewMode, setViewMode] = useState<'table' | 'grid'>('table')

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const [selectedUnit, setSelectedUnit] = useState<PropertyUnitItem | null>(null)
  const [priceHistory, setPriceHistory] = useState<PropertyPriceHistoryItem[]>([])
  const [loadingHistory, setLoadingHistory] = useState(false)

  const [createOpen, setCreateOpen] = useState(false)
  const [priceModalUnit, setPriceModalUnit] = useState<PropertyUnitItem | null>(null)
  const [editModalUnit, setEditModalUnit] = useState<PropertyUnitItem | null>(null)
  const [markSoldUnit, setMarkSoldUnit] = useState<PropertyUnitItem | null>(null)
  const [markingSold, setMarkingSold] = useState(false)

  const loadUnits = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [projRes, propRes] = await Promise.all([
        projectsApi.list({ page: 1, page_size: 100 }),
        propertiesApi.list({
          project_id: projectId || undefined,
          wing_id: wingId || undefined,
          availability_status: availability || undefined,
          construction_status: construction || undefined,
          property_type: propertyType || undefined,
          search: search.trim() || undefined,
          sort_by: sortBy,
          page,
          page_size: pageSize,
        }),
      ])
      setProjects(projRes.items)
      setUnits(propRes.items)
      setTotal(propRes.total)

      if (initialUnit && propRes.items.length > 0) {
        const target = propRes.items.find((u) => u.id === initialUnit)
        if (target) setSelectedUnit(target)
      }
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to load property inventory.',
      )
    } finally {
      setLoading(false)
    }
  }, [
    projectId,
    wingId,
    availability,
    construction,
    propertyType,
    search,
    sortBy,
    page,
    initialUnit,
  ])

  useEffect(() => {
    let active = true
    Promise.all([
      projectsApi.list({ page: 1, page_size: 100 }),
      propertiesApi.list({
        project_id: projectId || undefined,
        wing_id: wingId || undefined,
        availability_status: availability || undefined,
        construction_status: construction || undefined,
        property_type: propertyType || undefined,
        search: search.trim() || undefined,
        sort_by: sortBy,
        page,
        page_size: pageSize,
      }),
    ])
      .then(([projRes, propRes]) => {
        if (!active) return
        setProjects(projRes.items)
        setUnits(propRes.items)
        setTotal(propRes.total)
        setError(null)
        if (initialUnit && propRes.items.length > 0) {
          const target = propRes.items.find((u) => u.id === initialUnit)
          if (target) setSelectedUnit(target)
        }
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiError ? err.message : 'Unable to load property inventory.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [
    projectId,
    wingId,
    availability,
    construction,
    propertyType,
    search,
    sortBy,
    page,
    initialUnit,
  ])

  useEffect(() => {
    if (!projectId) return
    let active = true
    projectsApi
      .listWings(projectId)
      .then((rows) => {
        if (active) setWings(rows)
      })
      .catch(() => {
        if (active) setWings([])
      })
    return () => {
      active = false
    }
  }, [projectId])

  useEffect(() => {
    if (!projectId || !wingId) return
    let active = true
    projectsApi
      .listFloors(projectId, wingId)
      .then((rows) => {
        if (active) setFloors(rows)
      })
      .catch(() => {
        if (active) setFloors([])
      })
    return () => {
      active = false
    }
  }, [projectId, wingId])

  useEffect(() => {
    if (!selectedUnit) return
    let active = true
    propertiesApi
      .priceHistory(selectedUnit.id)
      .then((rows) => {
        if (active) setPriceHistory(rows)
      })
      .catch(() => {
        if (active) setPriceHistory([])
      })
      .finally(() => {
        if (active) setLoadingHistory(false)
      })
    return () => {
      active = false
    }
  }, [selectedUnit])

  const projectMap = useMemo(
    () => new Map(projects.map((p) => [p.id, p])),
    [projects],
  )
  const floorMap = useMemo(
    () => new Map(floors.map((f) => [f.id, f])),
    [floors],
  )

  const unitsGroupedByFloor = useMemo(() => {
    const groups = new Map<string, PropertyUnitItem[]>()
    for (const unit of units) {
      const key = unit.floor_id
      const arr = groups.get(key) || []
      arr.push(unit)
      groups.set(key, arr)
    }
    return Array.from(groups.entries())
  }, [units])

  async function handleConfirmMarkSold() {
    if (!markSoldUnit) return
    setMarkingSold(true)
    try {
      const updated = await propertiesApi.markSold(markSoldUnit.id)
      setMarkSoldUnit(null)
      setSelectedUnit(updated)
      setFeedback(`Unit ${updated.unit_number} marked as SOLD.`)
      await loadUnits()
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to mark property sold.',
      )
    } finally {
      setMarkingSold(false)
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / pageSize))

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-[#0F172A]">
            Property Inventory & Approved Pricing Ledger
          </h2>
          <p className="text-xs text-[#64748B]">
            Builder-approved flat prices, floor availability grids, and immutable
            pricing version history.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex rounded-lg border border-[#E2E8F0] bg-white p-0.5">
            <button
              type="button"
              onClick={() => setViewMode('table')}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium ${
                viewMode === 'table'
                  ? 'bg-[#0F172A] text-white'
                  : 'text-[#64748B] hover:text-[#0F172A]'
              }`}
            >
              <List className="h-3.5 w-3.5" />
              Table
            </button>
            <button
              type="button"
              onClick={() => setViewMode('grid')}
              className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium ${
                viewMode === 'grid'
                  ? 'bg-[#0F172A] text-white'
                  : 'text-[#64748B] hover:text-[#0F172A]'
              }`}
            >
              <LayoutGrid className="h-3.5 w-3.5" />
              Floor Grid
            </button>
          </div>
          <Button
            leftIcon={<Plus className="h-4 w-4" />}
            onClick={() => setCreateOpen(true)}
          >
            Add Property Unit
          </Button>
        </div>
      </div>

      {feedback && <AlertBanner tone="success">{feedback}</AlertBanner>}
      {error && (
        <AlertBanner
          tone="error"
          action={
            <Button size="sm" variant="outline" onClick={() => void loadUnits()}>
              Retry
            </Button>
          }
        >
          {error}
        </AlertBanner>
      )}

      {/* Filter Bar */}
      <Card className="p-4 space-y-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]" />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
              placeholder="Search unit no. or facing..."
              className="w-full rounded-lg border border-[#E2E8F0] bg-white py-2.5 pl-9 pr-3 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter by project"
            value={projectId}
            onChange={(e) => {
              const next = e.target.value
              setProjectId(next)
              setWingId('')
              setWings([])
              setFloors([])
              setPage(1)
              if (next) setSearchParams({ project: next })
              else setSearchParams({})
            }}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2.5 text-sm text-[#0F172A]"
          >
            <option value="">All Projects</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by wing"
            value={wingId}
            disabled={!projectId}
            onChange={(e) => {
              setWingId(e.target.value)
              setPage(1)
            }}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2.5 text-sm text-[#0F172A] disabled:bg-slate-50"
          >
            <option value="">All Wings</option>
            {wings.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by availability"
            value={availability}
            onChange={(e) => {
              setAvailability(e.target.value as AvailabilityStatus | '')
              setPage(1)
            }}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2.5 text-sm text-[#0F172A]"
          >
            <option value="">All Availability</option>
            <option value="AVAILABLE">Available</option>
            <option value="ON_HOLD">On Hold</option>
            <option value="RESERVED">Reserved</option>
            <option value="BOOKED">Booked</option>
            <option value="SOLD">Sold</option>
          </select>

          <select
            aria-label="Sort properties"
            value={sortBy}
            onChange={(e) =>
              setSortBy(
                e.target.value as 'newest' | 'price_asc' | 'price_desc' | 'unit_asc',
              )
            }
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2.5 text-sm text-[#0F172A]"
          >
            <option value="unit_asc">Unit No (A-Z)</option>
            <option value="newest">Newest Added</option>
            <option value="price_asc">Price: Low to High</option>
            <option value="price_desc">Price: High to Low</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#E2E8F0] pt-3 text-xs text-[#64748B]">
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filter by unit type"
              value={propertyType}
              onChange={(e) => {
                setPropertyType(e.target.value)
                setPage(1)
              }}
              className="rounded-md border border-[#E2E8F0] bg-white px-2.5 py-1 text-xs text-[#0F172A]"
            >
              <option value="">All Unit Types</option>
              {PROPERTY_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter by construction status"
              value={construction}
              onChange={(e) => {
                setConstruction(e.target.value as ConstructionStatus | '')
                setPage(1)
              }}
              className="rounded-md border border-[#E2E8F0] bg-white px-2.5 py-1 text-xs text-[#0F172A]"
            >
              <option value="">All Construction Stages</option>
              <option value="PLANNED">Planned</option>
              <option value="IN_PROGRESS">In Progress</option>
              <option value="FINISHING">Finishing</option>
              <option value="READY_FOR_POSSESSION">Ready for Possession</option>
            </select>
          </div>
          <span>
            Showing <strong className="text-[#0F172A]">{units.length}</strong> of{' '}
            <strong className="text-[#0F172A]">{total}</strong> units
          </span>
        </div>
      </Card>

      {/* Inventory Display */}
      {loading ? (
        <Card className="p-6 space-y-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </Card>
      ) : units.length === 0 ? (
        <EmptyState
          icon={<Building2 className="h-5 w-5" />}
          title="No property units found"
          description="Create residential flats or commercial units inside your project wings and floors to establish approved pricing."
          action={
            <Button size="sm" onClick={() => setCreateOpen(true)}>
              Add Property Unit
            </Button>
          }
        />
      ) : viewMode === 'table' ? (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-[#E2E8F0] text-left text-sm">
              <thead className="bg-[#F8FAFC] text-xs font-semibold uppercase tracking-wider text-[#64748B]">
                <tr>
                  <th className="px-4 py-3">Unit</th>
                  <th className="px-4 py-3">Project</th>
                  <th className="px-4 py-3">Type / Area</th>
                  <th className="px-4 py-3">Approved Price</th>
                  <th className="px-4 py-3">Availability</th>
                  <th className="px-4 py-3">Construction</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0] bg-white">
                {units.map((unit) => {
                  const availMeta = AVAILABILITY_STATUS_META[unit.availability_status]
                  const constMeta = CONSTRUCTION_STATUS_META[unit.construction_status]
                  const proj = projectMap.get(unit.project_id)
                  return (
                    <tr
                      key={unit.id}
                      onClick={() => setSelectedUnit(unit)}
                      className="cursor-pointer transition-colors hover:bg-[#F8FAFC]"
                    >
                      <td className="px-4 py-3.5">
                        <p className="font-semibold text-[#0F172A]">
                          {unit.unit_number}
                        </p>
                        <p className="text-xs text-[#64748B]">
                          v{unit.pricing_version} ·{' '}
                          {unit.is_published ? 'Published' : 'Hidden'}
                        </p>
                      </td>
                      <td className="px-4 py-3.5 text-xs text-[#0F172A]">
                        {proj ? `${proj.name} (${proj.code})` : unit.project_id.slice(0, 8)}
                      </td>
                      <td className="px-4 py-3.5">
                        <p className="text-xs font-medium text-[#0F172A]">
                          {unit.property_type}
                        </p>
                        <p className="text-xs text-[#64748B]">
                          {toNumber(unit.carpet_area_sqft)} sq.ft carpet
                          {unit.facing ? ` · ${unit.facing}` : ''}
                        </p>
                      </td>
                      <td className="px-4 py-3.5">
                        <p className="font-semibold tabular-nums text-[#0F172A]">
                          {formatINR(unit.approved_total_price)}
                        </p>
                        <p className="text-[11px] text-[#64748B]">
                          {formatINRCompact(unit.approved_total_price)}
                        </p>
                      </td>
                      <td className="px-4 py-3.5">
                        <Badge tone={availMeta.tone}>{availMeta.label}</Badge>
                      </td>
                      <td className="px-4 py-3.5">
                        <Badge tone={constMeta.tone}>{constMeta.label}</Badge>
                      </td>
                      <td
                        className="px-4 py-3.5 text-right"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <div className="inline-flex items-center gap-1.5">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setPriceModalUnit(unit)}
                          >
                            Update Price
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setSelectedUnit(unit)}
                          >
                            Details
                          </Button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Card>
      ) : (
        <div className="space-y-4">
          {unitsGroupedByFloor.map(([fId, floorUnits]) => {
            const floor = floorMap.get(fId)
            return (
              <Card key={fId} className="p-5 space-y-3">
                <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-2">
                  <h3 className="text-sm font-semibold text-[#0F172A]">
                    {floor ? `${floor.label} (Floor ${floor.floor_number})` : `Floor Group (${floorUnits.length} units)`}
                  </h3>
                  <Badge tone="neutral">{floorUnits.length} flats</Badge>
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {floorUnits.map((unit) => {
                    const meta = AVAILABILITY_STATUS_META[unit.availability_status]
                    return (
                      <button
                        key={unit.id}
                        type="button"
                        onClick={() => setSelectedUnit(unit)}
                        className={`rounded-xl border p-4 text-left transition-all ${meta.tileClass}`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-bold">{unit.unit_number}</span>
                          <Badge tone={meta.tone}>{meta.label}</Badge>
                        </div>
                        <p className="mt-1 text-xs opacity-85">
                          {unit.property_type} · {toNumber(unit.carpet_area_sqft)} sq.ft
                        </p>
                        <p className="mt-2 text-sm font-semibold tabular-nums">
                          {formatINR(unit.approved_total_price)}
                        </p>
                      </button>
                    )
                  })}
                </div>
              </Card>
            )
          })}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-between border-t border-[#E2E8F0] pt-4 text-xs text-[#64748B]">
          <span>
            Page {page} of {totalPages}
          </span>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Previous
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}

      {/* Property Detail Drawer */}
      <Drawer
        open={Boolean(selectedUnit)}
        onClose={() => setSelectedUnit(null)}
        title={selectedUnit ? `Unit ${selectedUnit.unit_number}` : ''}
        subtitle={
          selectedUnit
            ? `${projectMap.get(selectedUnit.project_id)?.name || 'Project'} · Pricing Version v${selectedUnit.pricing_version}`
            : undefined
        }
      >
        {selectedUnit && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={AVAILABILITY_STATUS_META[selectedUnit.availability_status].tone}>
                {AVAILABILITY_STATUS_META[selectedUnit.availability_status].label}
              </Badge>
              <Badge tone={CONSTRUCTION_STATUS_META[selectedUnit.construction_status].tone}>
                {CONSTRUCTION_STATUS_META[selectedUnit.construction_status].label}
              </Badge>
              <Badge tone={selectedUnit.is_published ? 'success' : 'neutral'}>
                {selectedUnit.is_published ? 'Published to Sales' : 'Draft Only'}
              </Badge>
            </div>

            {/* Official Price Breakdown */}
            <Card className="p-4 bg-[#F8FAFC] space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wider text-[#64748B]">
                  Builder-Approved Price Ledger
                </span>
                <Badge tone="primary">v{selectedUnit.pricing_version}</Badge>
              </div>
              <div className="space-y-1.5 text-sm">
                <div className="flex justify-between">
                  <span className="text-[#64748B]">Approved Base Price</span>
                  <span className="font-medium tabular-nums">
                    {formatINR(selectedUnit.approved_base_price)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#64748B]">Additional Charges</span>
                  <span className="font-medium tabular-nums">
                    {formatINR(selectedUnit.additional_charges)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[#64748B]">Applicable Taxes</span>
                  <span className="font-medium tabular-nums">
                    {formatINR(selectedUnit.applicable_taxes)}
                  </span>
                </div>
                <div className="flex justify-between border-t border-[#E2E8F0] pt-2 text-base font-bold text-[#0F172A]">
                  <span>Total Approved Price</span>
                  <span className="tabular-nums">
                    {formatINR(selectedUnit.approved_total_price)}
                  </span>
                </div>
                <p className="text-right text-xs text-[#64748B]">
                  ({formatINRCompact(selectedUnit.approved_total_price)})
                </p>
              </div>
            </Card>

            {/* Specifications */}
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-lg border border-[#E2E8F0] p-3">
                <p className="text-[#64748B]">Configuration</p>
                <p className="mt-1 font-semibold text-[#0F172A]">
                  {selectedUnit.property_type}
                </p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] p-3">
                <p className="text-[#64748B]">Carpet / Built-up Area</p>
                <p className="mt-1 font-semibold text-[#0F172A]">
                  {toNumber(selectedUnit.carpet_area_sqft)} sq.ft
                  {selectedUnit.built_up_area_sqft
                    ? ` / ${toNumber(selectedUnit.built_up_area_sqft)} sq.ft`
                    : ''}
                </p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] p-3">
                <p className="text-[#64748B]">Facing</p>
                <p className="mt-1 font-semibold text-[#0F172A]">
                  {selectedUnit.facing || '—'}
                </p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] p-3">
                <p className="text-[#64748B]">Last Updated</p>
                <p className="mt-1 font-semibold text-[#0F172A]">
                  {formatDateTime(selectedUnit.updated_at)}
                </p>
              </div>
            </div>

            {selectedUnit.description && (
              <div className="text-xs text-[#64748B]">
                <p className="font-semibold text-[#0F172A]">Notes</p>
                <p className="mt-1 leading-relaxed">{selectedUnit.description}</p>
              </div>
            )}

            {/* Admin Actions */}
            <div className="flex flex-wrap gap-2 border-y border-[#E2E8F0] py-4">
              <Button
                size="sm"
                leftIcon={<IndianRupee className="h-3.5 w-3.5" />}
                onClick={() => setPriceModalUnit(selectedUnit)}
              >
                Update Official Price
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setEditModalUnit(selectedUnit)}
              >
                Edit Unit Details
              </Button>
              {selectedUnit.availability_status === 'BOOKED' && (
                <Button
                  size="sm"
                  variant="secondary"
                  leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
                  onClick={() => setMarkSoldUnit(selectedUnit)}
                >
                  Mark as SOLD
                </Button>
              )}
            </div>

            {/* Immutable Price History */}
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <History className="h-4 w-4 text-[#2563EB]" />
                <h4 className="text-sm font-semibold text-[#0F172A]">
                  Immutable Pricing History
                </h4>
              </div>

              {loadingHistory ? (
                <Skeleton className="h-24 w-full" />
              ) : priceHistory.length === 0 ? (
                <p className="text-xs text-[#64748B]">
                  No price revisions logged yet.
                </p>
              ) : (
                <ul className="space-y-2.5">
                  {priceHistory.map((item) => (
                    <li
                      key={item.id}
                      className="rounded-xl border border-[#E2E8F0] p-3 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between">
                        <Badge tone="navy">Version v{item.pricing_version}</Badge>
                        <span className="text-[#64748B]">
                          {formatDateTime(item.created_at)}
                        </span>
                      </div>
                      <p className="font-semibold text-[#0F172A]">
                        {item.old_total_price
                          ? `${formatINR(item.old_total_price)} → ${formatINR(item.new_total_price)}`
                          : `Initial Price: ${formatINR(item.new_total_price)}`}
                      </p>
                      <p className="text-[#64748B]">Reason: {item.change_reason}</p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </Drawer>

      {/* Modals */}
      {createOpen && (
        <CreateUnitModal
          open={createOpen}
          projects={projects}
          initialProjectId={projectId}
          onClose={() => setCreateOpen(false)}
          onCreated={async (created) => {
            setCreateOpen(false)
            setFeedback(`Property unit ${created.unit_number} added.`)
            await loadUnits()
          }}
        />
      )}

      {priceModalUnit && (
        <UpdatePriceModal
          unit={priceModalUnit}
          onClose={() => setPriceModalUnit(null)}
          onUpdated={async (updated) => {
            setPriceModalUnit(null)
            setSelectedUnit(updated)
            setFeedback(
              `Approved price for ${updated.unit_number} updated to ${formatINR(updated.approved_total_price)} (v${updated.pricing_version}).`,
            )
            await loadUnits()
          }}
        />
      )}

      {editModalUnit && (
        <EditUnitModal
          unit={editModalUnit}
          onClose={() => setEditModalUnit(null)}
          onUpdated={async (updated) => {
            setEditModalUnit(null)
            setSelectedUnit(updated)
            setFeedback(`Unit ${updated.unit_number} updated.`)
            await loadUnits()
          }}
        />
      )}

      <ConfirmDialog
        open={Boolean(markSoldUnit)}
        onClose={() => setMarkSoldUnit(null)}
        onConfirm={handleConfirmMarkSold}
        title="Finalize Sale (Mark SOLD)?"
        description={
          markSoldUnit
            ? `Confirm marking unit ${markSoldUnit.unit_number} as SOLD. This permanently closes inventory availability after completed booking formalities.`
            : undefined
        }
        confirmLabel="Mark Property SOLD"
        isLoading={markingSold}
      />
    </div>
  )
}

function CreateUnitModal({
  open,
  projects,
  initialProjectId,
  onClose,
  onCreated,
}: {
  open: boolean
  projects: ProjectItem[]
  initialProjectId: string
  onClose: () => void
  onCreated: (unit: PropertyUnitItem) => void
}) {
  const [projectId, setProjectId] = useState(
    initialProjectId || projects[0]?.id || '',
  )
  const [wingId, setWingId] = useState('')
  const [floorId, setFloorId] = useState('')
  const [wings, setWings] = useState<WingItem[]>([])
  const [floors, setFloors] = useState<FloorItem[]>([])

  const [unitNumber, setUnitNumber] = useState('')
  const [propertyType, setPropertyType] = useState('2 BHK')
  const [carpetArea, setCarpetArea] = useState('850')
  const [builtUpArea, setBuiltUpArea] = useState('1080')
  const [facing, setFacing] = useState('East')
  const [basePrice, setBasePrice] = useState('5000000')
  const [additionalCharges, setAdditionalCharges] = useState('250000')
  const [taxes, setTaxes] = useState('250000')
  const [constructionStatus, setConstructionStatus] =
    useState<ConstructionStatus>('IN_PROGRESS')
  const [priceReason, setPriceReason] = useState('Initial builder-approved rate sheet')
  const [description, setDescription] = useState('')
  const [isPublished, setIsPublished] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!projectId) return
    let active = true
    projectsApi
      .listWings(projectId)
      .then((rows) => {
        if (!active) return
        setWings(rows)
        setWingId(rows[0]?.id ?? '')
      })
      .catch(() => {
        if (active) setWings([])
      })
    return () => {
      active = false
    }
  }, [projectId])

  useEffect(() => {
    if (!projectId || !wingId) return
    let active = true
    projectsApi
      .listFloors(projectId, wingId)
      .then((rows) => {
        if (!active) return
        setFloors(rows)
        setFloorId(rows[0]?.id ?? '')
      })
      .catch(() => {
        if (active) setFloors([])
      })
    return () => {
      active = false
    }
  }, [projectId, wingId])

  const computedTotal =
    (Number(basePrice) || 0) +
    (Number(additionalCharges) || 0) +
    (Number(taxes) || 0)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!projectId || !wingId || !floorId) {
      setError('Select a project, wing, and floor first.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      const created = await propertiesApi.create({
        project_id: projectId,
        wing_id: wingId,
        floor_id: floorId,
        unit_number: unitNumber.trim(),
        property_type: propertyType,
        carpet_area_sqft: Number(carpetArea),
        built_up_area_sqft: builtUpArea ? Number(builtUpArea) : null,
        facing: facing.trim() || null,
        description: description.trim() || null,
        approved_base_price: Number(basePrice),
        additional_charges: Number(additionalCharges) || 0,
        applicable_taxes: Number(taxes) || 0,
        construction_status: constructionStatus,
        is_published: isPublished,
        price_reason: priceReason.trim(),
      })
      setUnitNumber('')
      onCreated(created)
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to create property unit.',
      )
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Add Property Unit & Approved Pricing"
    >
      <form onSubmit={handleSubmit} className="space-y-4 max-h-[75vh] overflow-y-auto pr-1">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        <Select
          id="unit-proj"
          label="Project"
          value={projectId}
          onChange={(e) => setProjectId(e.target.value)}
        >
          <option value="">Select Project</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} ({p.code})
            </option>
          ))}
        </Select>

        <div className="grid grid-cols-2 gap-3">
          <Select
            id="unit-wing"
            label="Building / Wing"
            value={wingId}
            onChange={(e) => setWingId(e.target.value)}
          >
            <option value="">Select Wing</option>
            {wings.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
          </Select>

          <Select
            id="unit-floor"
            label="Floor"
            value={floorId}
            onChange={(e) => setFloorId(e.target.value)}
          >
            <option value="">Select Floor</option>
            {floors.map((f) => (
              <option key={f.id} value={f.id}>
                {f.label}
              </option>
            ))}
          </Select>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <Input
            id="unit-num"
            label="Unit / Flat No."
            required
            value={unitNumber}
            onChange={(e) => setUnitNumber(e.target.value)}
            placeholder="A-301"
          />
          <Select
            id="unit-type"
            label="Property Type"
            value={propertyType}
            onChange={(e) => setPropertyType(e.target.value)}
          >
            {PROPERTY_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </Select>
        </div>

        <div className="grid grid-cols-3 gap-3">
          <Input
            id="unit-carpet"
            label="Carpet (sq.ft)"
            type="number"
            min={50}
            required
            value={carpetArea}
            onChange={(e) => setCarpetArea(e.target.value)}
          />
          <Input
            id="unit-builtup"
            label="Built-up (sq.ft)"
            type="number"
            min={50}
            value={builtUpArea}
            onChange={(e) => setBuiltUpArea(e.target.value)}
          />
          <Input
            id="unit-facing"
            label="Facing"
            value={facing}
            onChange={(e) => setFacing(e.target.value)}
            placeholder="East"
          />
        </div>

        <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-3">
          <p className="text-xs font-semibold uppercase tracking-wider text-[#64748B]">
            Builder-Approved Pricing (INR)
          </p>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Input
              id="unit-base"
              label="Base Price (₹)"
              type="number"
              min={1}
              required
              value={basePrice}
              onChange={(e) => setBasePrice(e.target.value)}
            />
            <Input
              id="unit-charges"
              label="Extra Charges (₹)"
              type="number"
              min={0}
              value={additionalCharges}
              onChange={(e) => setAdditionalCharges(e.target.value)}
            />
            <Input
              id="unit-taxes"
              label="Taxes / GST (₹)"
              type="number"
              min={0}
              value={taxes}
              onChange={(e) => setTaxes(e.target.value)}
            />
          </div>
          <div className="flex items-center justify-between border-t border-[#E2E8F0] pt-2 text-xs">
            <span className="font-medium text-[#64748B]">
              Total Approved Price:
            </span>
            <span className="text-sm font-bold text-[#0F172A]">
              {formatINR(computedTotal)} ({formatINRCompact(computedTotal)})
            </span>
          </div>
        </div>

        <Input
          id="unit-reason"
          label="Pricing Authorization Reason"
          required
          value={priceReason}
          onChange={(e) => setPriceReason(e.target.value)}
        />

        <Select
          id="unit-const"
          label="Construction Status"
          value={constructionStatus}
          onChange={(e) =>
            setConstructionStatus(e.target.value as ConstructionStatus)
          }
        >
          <option value="PLANNED">Planned</option>
          <option value="IN_PROGRESS">In Progress</option>
          <option value="FINISHING">Finishing</option>
          <option value="READY_FOR_POSSESSION">Ready for Possession</option>
        </Select>

        <Textarea
          id="unit-desc"
          label="Description"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />

        <label className="flex items-center gap-2 text-xs font-medium text-[#0F172A]">
          <input
            type="checkbox"
            checked={isPublished}
            onChange={(e) => setIsPublished(e.target.checked)}
            className="h-4 w-4 rounded border-[#E2E8F0] text-[#2563EB]"
          />
          Publish unit in sales inventory
        </label>

        <div className="flex justify-end gap-2 border-t border-[#E2E8F0] pt-3">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saving}>
            Create Unit
          </Button>
        </div>
      </form>
    </Modal>
  )
}

function UpdatePriceModal({
  unit,
  onClose,
  onUpdated,
}: {
  unit: PropertyUnitItem
  onClose: () => void
  onUpdated: (unit: PropertyUnitItem) => void
}) {
  const [basePrice, setBasePrice] = useState(String(toNumber(unit.approved_base_price)))
  const [charges, setCharges] = useState(String(toNumber(unit.additional_charges)))
  const [taxes, setTaxes] = useState(String(toNumber(unit.applicable_taxes)))
  const [reason, setReason] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const newTotal =
    (Number(basePrice) || 0) + (Number(charges) || 0) + (Number(taxes) || 0)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!confirmed) {
      setError('Please confirm authorization of the new official price.')
      return
    }
    setSaving(true)
    setError(null)
    try {
      const updated = await propertiesApi.updatePrice(unit.id, {
        approved_base_price: Number(basePrice),
        additional_charges: Number(charges) || 0,
        applicable_taxes: Number(taxes) || 0,
        reason: reason.trim(),
      })
      onUpdated(updated)
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to update approved price.',
      )
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={`Update Approved Price — ${unit.unit_number}`}
      description="All price revisions are permanently recorded in the immutable pricing ledger."
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        <AlertBanner tone="warning" title="Admin Price Integrity Notice">
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              Current Approved Total:{' '}
              <strong>{formatINR(unit.approved_total_price)}</strong> (v
              {unit.pricing_version}). Future salesperson quotes differing from
              the updated total will raise a booking price exception alert.
            </span>
          </div>
        </AlertBanner>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Input
            id="price-base"
            label="Base Price (₹)"
            type="number"
            min={1}
            required
            value={basePrice}
            onChange={(e) => setBasePrice(e.target.value)}
          />
          <Input
            id="price-charges"
            label="Charges (₹)"
            type="number"
            min={0}
            value={charges}
            onChange={(e) => setCharges(e.target.value)}
          />
          <Input
            id="price-taxes"
            label="Taxes (₹)"
            type="number"
            min={0}
            value={taxes}
            onChange={(e) => setTaxes(e.target.value)}
          />
        </div>

        <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 flex items-center justify-between text-xs">
          <span className="font-medium text-[#64748B]">New Approved Total:</span>
          <span className="text-sm font-bold text-[#0F172A]">
            {formatINR(newTotal)} ({formatINRCompact(newTotal)})
          </span>
        </div>

        <Textarea
          id="price-reason"
          label="Mandatory Revision Reason"
          required
          minLength={3}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          placeholder="e.g., Floor-rise revision effective Q4"
        />

        <label className="flex items-start gap-2.5 rounded-lg border border-[#E2E8F0] p-3 text-xs text-[#0F172A]">
          <input
            type="checkbox"
            checked={confirmed}
            onChange={(e) => setConfirmed(e.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-[#E2E8F0] text-[#2563EB]"
          />
          <span>
            I confirm this official price revision ({formatINR(newTotal)}) for
            unit <strong>{unit.unit_number}</strong>.
          </span>
        </label>

        <div className="flex justify-end gap-2 border-t border-[#E2E8F0] pt-3">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saving}>
            Commit New Price
          </Button>
        </div>
      </form>
    </Modal>
  )
}

function EditUnitModal({
  unit,
  onClose,
  onUpdated,
}: {
  unit: PropertyUnitItem
  onClose: () => void
  onUpdated: (unit: PropertyUnitItem) => void
}) {
  const [constructionStatus, setConstructionStatus] = useState<ConstructionStatus>(
    unit.construction_status,
  )
  const [availabilityStatus, setAvailabilityStatus] = useState<'AVAILABLE' | 'ON_HOLD'>(
    unit.availability_status === 'ON_HOLD' ? 'ON_HOLD' : 'AVAILABLE',
  )
  const [facing, setFacing] = useState(unit.facing || '')
  const [isPublished, setIsPublished] = useState(unit.is_published)
  const [description, setDescription] = useState(unit.description || '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const canToggleHold =
    unit.availability_status === 'AVAILABLE' || unit.availability_status === 'ON_HOLD'

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      const updated = await propertiesApi.update(unit.id, {
        construction_status: constructionStatus,
        availability_status: canToggleHold ? availabilityStatus : undefined,
        facing: facing.trim() || null,
        is_published: isPublished,
        description: description.trim() || null,
      })
      onUpdated(updated)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to update unit.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open onClose={onClose} title={`Edit Unit ${unit.unit_number}`}>
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        <Select
          id="edit-unit-const"
          label="Construction Status"
          value={constructionStatus}
          onChange={(e) =>
            setConstructionStatus(e.target.value as ConstructionStatus)
          }
        >
          <option value="PLANNED">Planned</option>
          <option value="IN_PROGRESS">In Progress</option>
          <option value="FINISHING">Finishing</option>
          <option value="READY_FOR_POSSESSION">Ready for Possession</option>
        </Select>

        {canToggleHold && (
          <Select
            id="edit-unit-avail"
            label="Availability"
            value={availabilityStatus}
            onChange={(e) =>
              setAvailabilityStatus(e.target.value as 'AVAILABLE' | 'ON_HOLD')
            }
          >
            <option value="AVAILABLE">Available</option>
            <option value="ON_HOLD">On Hold</option>
          </Select>
        )}

        <Input
          id="edit-unit-facing"
          label="Facing"
          value={facing}
          onChange={(e) => setFacing(e.target.value)}
        />

        <Textarea
          id="edit-unit-desc"
          label="Notes"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />

        <label className="flex items-center gap-2 text-xs font-medium text-[#0F172A]">
          <input
            type="checkbox"
            checked={isPublished}
            onChange={(e) => setIsPublished(e.target.checked)}
            className="h-4 w-4 rounded border-[#E2E8F0] text-[#2563EB]"
          />
          Visible to sales team (Published)
        </label>

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saving}>
            Save Changes
          </Button>
        </div>
      </form>
    </Modal>
  )
}
