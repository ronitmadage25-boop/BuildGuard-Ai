import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  Archive,
  ArrowLeft,
  Building2,
  Layers,
  Plus,
  Trash2,
  UserPlus,
  Users,
} from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { Button } from '../components/ui/Button'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import { Select, Textarea } from '../components/ui/FormControls'
import { Input } from '../components/ui/Input'
import { Modal } from '../components/ui/Modal'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import {
  ApiError,
  employeesApi,
  projectsApi,
  propertiesApi,
} from '../lib/api'
import {
  AVAILABILITY_STATUS_META,
  formatDate,
  formatINR,
  formatStatusLabel,
  PROJECT_STATUS_META,
  toNumber,
} from '../lib/format'
import type {
  EmployeeItem,
  FloorItem,
  ProjectAssignmentItem,
  ProjectItem,
  ProjectStatus,
  PropertyUnitItem,
  WingItem,
} from '../types/api'

export function ProjectDetailPage() {
  const { projectId } = useParams<{ projectId: string }>()
  const navigate = useNavigate()

  const [project, setProject] = useState<ProjectItem | null>(null)
  const [wings, setWings] = useState<WingItem[]>([])
  const [selectedWingId, setSelectedWingId] = useState<string>('')
  const [floors, setFloors] = useState<FloorItem[]>([])
  const [units, setUnits] = useState<PropertyUnitItem[]>([])
  const [assignments, setAssignments] = useState<ProjectAssignmentItem[]>([])
  const [employees, setEmployees] = useState<EmployeeItem[]>([])

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const [editOpen, setEditOpen] = useState(false)
  const [archiveOpen, setArchiveOpen] = useState(false)
  const [archiving, setArchiving] = useState(false)
  const [wingModalOpen, setWingModalOpen] = useState(false)
  const [floorModalOpen, setFloorModalOpen] = useState(false)
  const [assignModalOpen, setAssignModalOpen] = useState(false)

  const loadFloorsForWing = useCallback(
    async (wingId: string) => {
      if (!projectId || !wingId) {
        setFloors([])
        return
      }
      try {
        const floorRows = await projectsApi.listFloors(projectId, wingId)
        setFloors(floorRows)
      } catch {
        setFloors([])
      }
    },
    [projectId],
  )

  const loadAll = useCallback(async () => {
    if (!projectId) return
    setLoading(true)
    setError(null)
    try {
      const [projRes, wingRows, assignRows, empRows, propRes] =
        await Promise.all([
          projectsApi.get(projectId),
          projectsApi.listWings(projectId),
          projectsApi.listAssignments(projectId),
          employeesApi.list(),
          propertiesApi.list({ project_id: projectId, page: 1, page_size: 100 }),
        ])
      setProject(projRes)
      setWings(wingRows)
      setAssignments(assignRows)
      setEmployees(empRows)
      setUnits(propRes.items)

      const activeWingId =
        wingRows.find((w) => w.id === selectedWingId)?.id ?? wingRows[0]?.id ?? ''
      setSelectedWingId(activeWingId)
      if (activeWingId) {
        const floorRows = await projectsApi.listFloors(projectId, activeWingId)
        setFloors(floorRows)
      } else {
        setFloors([])
      }
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Failed to load project details.',
      )
    } finally {
      setLoading(false)
    }
  }, [projectId, selectedWingId])

  useEffect(() => {
    if (!projectId) return
    let active = true
    Promise.all([
      projectsApi.get(projectId),
      projectsApi.listWings(projectId),
      projectsApi.listAssignments(projectId),
      employeesApi.list(),
      propertiesApi.list({ project_id: projectId, page: 1, page_size: 100 }),
    ])
      .then(async ([projRes, wingRows, assignRows, empRows, propRes]) => {
        if (!active) return
        setProject(projRes)
        setWings(wingRows)
        setAssignments(assignRows)
        setEmployees(empRows)
        setUnits(propRes.items)
        setError(null)

        const activeWingId = wingRows[0]?.id ?? ''
        setSelectedWingId(activeWingId)
        if (activeWingId) {
          const floorRows = await projectsApi.listFloors(projectId, activeWingId)
          if (active) setFloors(floorRows)
        } else {
          setFloors([])
        }
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiError ? err.message : 'Failed to load project details.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [projectId])

  async function handleSelectWing(wingId: string) {
    setSelectedWingId(wingId)
    await loadFloorsForWing(wingId)
  }

  async function handleArchive() {
    if (!project) return
    setArchiving(true)
    try {
      await projectsApi.archive(project.id)
      setArchiveOpen(false)
      navigate('/projects', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to archive project.')
    } finally {
      setArchiving(false)
    }
  }

  async function handleUnassign(userId: string) {
    if (!project) return
    try {
      await projectsApi.removeAssignment(project.id, userId)
      setFeedback('Salesperson unassigned from project.')
      const updated = await projectsApi.listAssignments(project.id)
      setAssignments(updated)
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Could not remove assignment.',
      )
    }
  }

  if (loading && !project) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-36 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }

  if (!project) {
    return (
      <div className="space-y-4">
        <AlertBanner tone="error" title="Project Unavailable">
          {error || 'Requested project could not be loaded.'}
        </AlertBanner>
        <Link to="/projects">
          <Button variant="outline" leftIcon={<ArrowLeft className="h-4 w-4" />}>
            Back to Projects
          </Button>
        </Link>
      </div>
    )
  }

  const statusMeta = PROJECT_STATUS_META[project.status] ?? {
    label: formatStatusLabel(project.status),
    tone: 'neutral',
  }
  const progress = Math.min(
    100,
    Math.max(0, toNumber(project.construction_progress_percent)),
  )
  const employeeMap = new Map(employees.map((e) => [e.id, e]))
  const assignedIds = new Set(assignments.map((a) => a.user_id))
  const assignableSalespersons = employees.filter(
    (e) => e.role === 'SALESPERSON' && e.status === 'ACTIVE' && !assignedIds.has(e.id),
  )

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/projects"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-[#64748B] hover:text-[#0F172A]"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Projects
        </Link>
        <div className="flex flex-wrap items-center gap-2.5">
          <Button variant="outline" size="sm" onClick={() => setEditOpen(true)}>
            Edit Project
          </Button>
          {!project.is_archived && (
            <Button
              variant="danger"
              size="sm"
              leftIcon={<Archive className="h-3.5 w-3.5" />}
              onClick={() => setArchiveOpen(true)}
            >
              Archive
            </Button>
          )}
        </div>
      </div>

      {feedback && <AlertBanner tone="success">{feedback}</AlertBanner>}
      {error && <AlertBanner tone="error">{error}</AlertBanner>}

      {/* Project Summary Header */}
      <Card className="p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="primary">{project.code}</Badge>
              <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
              <Badge tone={project.is_published ? 'success' : 'neutral'}>
                {project.is_published ? 'Published' : 'Draft'}
              </Badge>
              {project.is_archived && <Badge tone="error">Archived</Badge>}
            </div>
            <h2 className="text-xl font-bold text-[#0F172A]">{project.name}</h2>
            <p className="text-sm text-[#64748B]">
              {project.address}, {project.city}, {project.state} {project.pin_code}
              {project.rera_number ? ` · RERA: ${project.rera_number}` : ''}
            </p>
            {project.description && (
              <p className="max-w-3xl text-xs leading-relaxed text-[#64748B]">
                {project.description}
              </p>
            )}
          </div>

          <div className="min-w-60 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-[#64748B]">Overall Completion</span>
              <span className="font-bold text-[#0F172A]">
                {progress.toFixed(0)}%
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full rounded-full bg-[#2563EB]"
                style={{ width: `${progress}%` }}
              />
            </div>
            <div className="flex justify-between pt-1 text-[11px] text-[#64748B]">
              <span>Start: {formatDate(project.start_date)}</span>
              <span>Target: {formatDate(project.expected_completion_date)}</span>
            </div>
          </div>
        </div>
      </Card>

      {/* Wings, Floors & Assignments */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        {/* Wings & Floors */}
        <Card className="p-6 xl:col-span-2 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold text-[#0F172A]">
                Buildings / Wings & Floor Structure
              </h3>
              <p className="text-xs text-[#64748B]">
                Project → Wing → Floor → Property Units hierarchy
              </p>
            </div>
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="outline"
                leftIcon={<Plus className="h-3.5 w-3.5" />}
                onClick={() => setWingModalOpen(true)}
              >
                Add Wing
              </Button>
              <Button
                size="sm"
                disabled={!selectedWingId}
                leftIcon={<Layers className="h-3.5 w-3.5" />}
                onClick={() => setFloorModalOpen(true)}
              >
                Add Floor
              </Button>
            </div>
          </div>

          {wings.length === 0 ? (
            <EmptyState
              icon={<Building2 className="h-5 w-5" />}
              title="No wings configured"
              description="Add the first tower or wing before registering floors and apartment units."
              action={
                <Button size="sm" onClick={() => setWingModalOpen(true)}>
                  Add Wing
                </Button>
              }
            />
          ) : (
            <>
              <div className="flex flex-wrap gap-2">
                {wings.map((wing) => {
                  const selected = wing.id === selectedWingId
                  return (
                    <button
                      key={wing.id}
                      type="button"
                      onClick={() => void handleSelectWing(wing.id)}
                      className={`rounded-xl border px-4 py-2.5 text-left transition-colors ${
                        selected
                          ? 'border-[#2563EB] bg-blue-50/70 text-[#0F172A]'
                          : 'border-[#E2E8F0] bg-white text-[#64748B] hover:border-slate-300'
                      }`}
                    >
                      <p className="text-xs font-semibold text-[#0F172A]">
                        {wing.name} ({wing.code})
                      </p>
                      <p className="text-[11px] text-[#64748B]">
                        {wing.total_floors} planned floors ·{' '}
                        {toNumber(wing.construction_progress_percent).toFixed(0)}%
                      </p>
                    </button>
                  )
                })}
              </div>

              <div className="space-y-3 pt-2">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-[#64748B]">
                    Configured Floors ({floors.length})
                  </h4>
                  <Link
                    to={`/inventory?project=${project.id}`}
                    className="text-xs font-semibold text-[#2563EB] hover:underline"
                  >
                    Open Full Inventory Grid
                  </Link>
                </div>

                {floors.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] p-6 text-center text-xs text-[#64748B]">
                    No floors registered in this wing yet. Add floors to list
                    apartments.
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {floors.map((floor) => {
                      const floorUnits = units.filter(
                        (u) => u.floor_id === floor.id,
                      )
                      return (
                        <div
                          key={floor.id}
                          className="rounded-xl border border-[#E2E8F0] p-4"
                        >
                          <div className="flex items-center justify-between">
                            <div>
                              <span className="text-sm font-semibold text-[#0F172A]">
                                {floor.label}
                              </span>
                              <span className="ml-2 text-xs text-[#64748B]">
                                Floor #{floor.floor_number}
                              </span>
                            </div>
                            <Badge tone="neutral">
                              {floorUnits.length}{' '}
                              {floorUnits.length === 1 ? 'Unit' : 'Units'}
                            </Badge>
                          </div>

                          {floorUnits.length > 0 && (
                            <div className="mt-3 flex flex-wrap gap-2">
                              {floorUnits.map((unit) => {
                                const avail =
                                  AVAILABILITY_STATUS_META[
                                    unit.availability_status
                                  ]
                                return (
                                  <Link
                                    key={unit.id}
                                    to={`/inventory?project=${project.id}&unit=${unit.id}`}
                                    className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${avail.tileClass}`}
                                  >
                                    <span className="font-semibold">
                                      {unit.unit_number}
                                    </span>{' '}
                                    · {formatINR(unit.approved_total_price)}
                                  </Link>
                                )
                              })}
                            </div>
                          )}
                        </div>
                      )
                    })}
                  </div>
                )}
              </div>
            </>
          )}
        </Card>

        {/* Salesperson Project Assignments */}
        <Card className="p-6 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold text-[#0F172A]">
                Assigned Sales Team
              </h3>
              <p className="text-xs text-[#64748B]">
                Authorized to submit site updates & view internal project data
              </p>
            </div>
            <Button
              size="sm"
              variant="outline"
              leftIcon={<UserPlus className="h-3.5 w-3.5" />}
              onClick={() => setAssignModalOpen(true)}
            >
              Assign
            </Button>
          </div>

          {assignments.length === 0 ? (
            <EmptyState
              icon={<Users className="h-5 w-5" />}
              title="No team members assigned"
              description="Assign active salespersons to grant project site-update submission access."
            />
          ) : (
            <ul className="divide-y divide-[#E2E8F0]">
              {assignments.map((a) => {
                const emp = employeeMap.get(a.user_id)
                return (
                  <li
                    key={a.id}
                    className="flex items-center justify-between gap-3 py-3 first:pt-0 last:pb-0"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-[#0F172A]">
                        {emp?.full_name || a.user_id}
                      </p>
                      <p className="truncate text-xs text-[#64748B]">
                        {emp?.email || 'Assigned User'}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleUnassign(a.user_id)}
                      aria-label={`Remove ${emp?.full_name || 'salesperson'} from project`}
                      className="rounded-lg p-1.5 text-[#64748B] hover:bg-red-50 hover:text-[#EF4444]"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
        </Card>
      </div>

      {/* Modals */}
      <EditProjectModal
        open={editOpen}
        project={project}
        onClose={() => setEditOpen(false)}
        onUpdated={(updated) => {
          setProject(updated)
          setEditOpen(false)
          setFeedback('Project details updated.')
        }}
      />

      <ConfirmDialog
        open={archiveOpen}
        onClose={() => setArchiveOpen(false)}
        onConfirm={handleArchive}
        title="Archive Project?"
        description={`Archiving "${project.name}" hides it from active catalogs while keeping historical inventory, bookings, and audit logs intact.`}
        confirmLabel="Archive Project"
        tone="danger"
        isLoading={archiving}
      />

      <AddWingModal
        open={wingModalOpen}
        projectId={project.id}
        onClose={() => setWingModalOpen(false)}
        onCreated={async (wing) => {
          setWingModalOpen(false)
          setFeedback(`Wing "${wing.name}" added.`)
          setSelectedWingId(wing.id)
          await loadAll()
        }}
      />

      <AddFloorModal
        open={floorModalOpen}
        projectId={project.id}
        wingId={selectedWingId}
        onClose={() => setFloorModalOpen(false)}
        onCreated={async (floor) => {
          setFloorModalOpen(false)
          setFeedback(`Floor "${floor.label}" added.`)
          await loadFloorsForWing(selectedWingId)
        }}
      />

      {assignModalOpen && (
        <AssignSalespersonModal
          open={assignModalOpen}
          projectId={project.id}
          candidates={assignableSalespersons}
          onClose={() => setAssignModalOpen(false)}
          onAssigned={async () => {
            setAssignModalOpen(false)
            setFeedback('Salesperson assigned to project.')
            await loadAll()
          }}
        />
      )}
    </div>
  )
}

function EditProjectModal({
  open,
  project,
  onClose,
  onUpdated,
}: {
  open: boolean
  project: ProjectItem
  onClose: () => void
  onUpdated: (project: ProjectItem) => void
}) {
  const [name, setName] = useState(project.name)
  const [status, setStatus] = useState<ProjectStatus>(project.status)
  const [progress, setProgress] = useState(
    String(toNumber(project.construction_progress_percent)),
  )
  const [reraNumber, setReraNumber] = useState(project.rera_number || '')
  const [description, setDescription] = useState(project.description || '')
  const [isPublished, setIsPublished] = useState(project.is_published)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      const updated = await projectsApi.update(project.id, {
        name: name.trim(),
        status,
        construction_progress_percent: Number(progress) || 0,
        rera_number: reraNumber.trim() || null,
        description: description.trim() || null,
        is_published: isPublished,
      })
      onUpdated(updated)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Update failed.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Edit Project Settings">
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}
        <Input
          id="edit-proj-name"
          label="Project Name"
          required
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <div className="grid grid-cols-2 gap-3">
          <Select
            id="edit-proj-status"
            label="Status"
            value={status}
            onChange={(e) => setStatus(e.target.value as ProjectStatus)}
          >
            <option value="PLANNED">Planned</option>
            <option value="UNDER_CONSTRUCTION">Under Construction</option>
            <option value="COMPLETED">Completed</option>
            <option value="ON_HOLD">On Hold</option>
          </Select>
          <Input
            id="edit-proj-prog"
            label="Progress (%)"
            type="number"
            min={0}
            max={100}
            step="0.5"
            value={progress}
            onChange={(e) => setProgress(e.target.value)}
          />
        </div>
        <Input
          id="edit-proj-rera"
          label="RERA Number"
          value={reraNumber}
          onChange={(e) => setReraNumber(e.target.value)}
        />
        <Textarea
          id="edit-proj-desc"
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
          Published for field salespersons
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

function AddWingModal({
  open,
  projectId,
  onClose,
  onCreated,
}: {
  open: boolean
  projectId: string
  onClose: () => void
  onCreated: (wing: WingItem) => void
}) {
  const [name, setName] = useState('')
  const [code, setCode] = useState('')
  const [totalFloors, setTotalFloors] = useState('12')
  const [progress, setProgress] = useState('0')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      const wing = await projectsApi.createWing(projectId, {
        name: name.trim(),
        code: code.trim().toUpperCase(),
        total_floors: Number(totalFloors) || 1,
        construction_progress_percent: Number(progress) || 0,
      })
      setName('')
      setCode('')
      onCreated(wing)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to add wing.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Add Building / Wing">
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}
        <div className="grid grid-cols-2 gap-3">
          <Input
            id="wing-name"
            label="Wing Name"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Tower A"
          />
          <Input
            id="wing-code"
            label="Wing Code"
            required
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="A"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Input
            id="wing-floors"
            label="Planned Floors"
            type="number"
            min={1}
            max={200}
            required
            value={totalFloors}
            onChange={(e) => setTotalFloors(e.target.value)}
          />
          <Input
            id="wing-prog"
            label="Progress (%)"
            type="number"
            min={0}
            max={100}
            value={progress}
            onChange={(e) => setProgress(e.target.value)}
          />
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saving}>
            Add Wing
          </Button>
        </div>
      </form>
    </Modal>
  )
}

function AddFloorModal({
  open,
  projectId,
  wingId,
  onClose,
  onCreated,
}: {
  open: boolean
  projectId: string
  wingId: string
  onClose: () => void
  onCreated: (floor: FloorItem) => void
}) {
  const [floorNumber, setFloorNumber] = useState('1')
  const [label, setLabel] = useState('1st Floor')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      const floor = await projectsApi.createFloor(projectId, wingId, {
        floor_number: Number(floorNumber),
        label: label.trim(),
      })
      onCreated(floor)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to add floor.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Add Floor to Wing">
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}
        <div className="grid grid-cols-2 gap-3">
          <Input
            id="floor-num"
            label="Floor Number"
            type="number"
            min={-10}
            max={200}
            required
            value={floorNumber}
            onChange={(e) => setFloorNumber(e.target.value)}
          />
          <Input
            id="floor-label"
            label="Display Label"
            required
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="1st Floor"
          />
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saving}>
            Create Floor
          </Button>
        </div>
      </form>
    </Modal>
  )
}

function AssignSalespersonModal({
  open,
  projectId,
  candidates,
  onClose,
  onAssigned,
}: {
  open: boolean
  projectId: string
  candidates: EmployeeItem[]
  onClose: () => void
  onAssigned: () => void
}) {
  const [userId, setUserId] = useState(candidates[0]?.id || '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!userId) return
    setSaving(true)
    setError(null)
    try {
      await projectsApi.assignSalesperson(projectId, userId)
      setUserId('')
      onAssigned()
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Failed to assign salesperson.',
      )
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Assign Salesperson to Project">
      {candidates.length === 0 ? (
        <div className="space-y-4">
          <p className="text-xs text-[#64748B]">
            All active salespersons are already assigned, or no active
            salesperson accounts exist yet.
          </p>
          <div className="flex justify-end">
            <Button variant="outline" onClick={onClose}>
              Close
            </Button>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          {error && <AlertBanner tone="error">{error}</AlertBanner>}
          <Select
            id="assign-sp-select"
            label="Active Salesperson"
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
          >
            {candidates.map((emp) => (
              <option key={emp.id} value={emp.id}>
                {emp.full_name} ({emp.email})
              </option>
            ))}
          </Select>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" isLoading={saving}>
              Assign Team Member
            </Button>
          </div>
        </form>
      )}
    </Modal>
  )
}
