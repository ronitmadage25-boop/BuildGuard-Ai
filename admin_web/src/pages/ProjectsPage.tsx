import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  ArrowRight,
  Calendar,
  FolderKanban,
  MapPin,
  Plus,
  Search,
  ShieldCheck,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import { getProjectShowcaseImage } from '../assets'
import { ProtectedImage } from '../components/ProtectedImage'
import { Button } from '../components/ui/Button'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import { Select, Textarea } from '../components/ui/FormControls'
import { Input } from '../components/ui/Input'
import { Modal } from '../components/ui/Modal'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import { ApiError, constructionApi, projectsApi } from '../lib/api'
import {
  formatDate,
  formatStatusLabel,
  PROJECT_STATUS_META,
  toNumber,
} from '../lib/format'
import type {
  ConstructionMediaItem,
  ProjectCreatePayload,
  ProjectItem,
  ProjectStatus,
} from '../types/api'

const PROJECT_TYPES = ['RESIDENTIAL', 'COMMERCIAL', 'MIXED_USE', 'PLOTTED']

export function ProjectsPage() {
  const [projects, setProjects] = useState<ProjectItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const pageSize = 12
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<ProjectStatus | ''>('')
  const [typeFilter, setTypeFilter] = useState('')
  const [includeArchived, setIncludeArchived] = useState(false)

  const [coverMediaByProject, setCoverMediaByProject] = useState<
    Record<string, ConstructionMediaItem>
  >({})
  const [createOpen, setCreateOpen] = useState(false)

  const runFetchProjects = useCallback(async () => {
    try {
      const [res, updates] = await Promise.all([
        projectsApi.list({
          include_archived: includeArchived,
          status: statusFilter || undefined,
          project_type: typeFilter || undefined,
          search: search.trim() || undefined,
          page,
          page_size: pageSize,
        }),
        constructionApi.listUpdates().catch(() => []),
      ])
      setProjects(res.items)
      setTotal(res.total)
      setError(null)

      const mediaMap: Record<string, ConstructionMediaItem> = {}
      for (const upd of updates) {
        if (!mediaMap[upd.project_id] && upd.media_items.length > 0) {
          mediaMap[upd.project_id] = upd.media_items[0]
        }
      }
      setCoverMediaByProject(mediaMap)
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to load projects.',
      )
    } finally {
      setLoading(false)
    }
  }, [includeArchived, statusFilter, typeFilter, search, page])

  const loadProjects = useCallback(async () => {
    setLoading(true)
    await runFetchProjects()
  }, [runFetchProjects])

  useEffect(() => {
    let active = true
    Promise.all([
      projectsApi.list({
        include_archived: includeArchived,
        status: statusFilter || undefined,
        project_type: typeFilter || undefined,
        search: search.trim() || undefined,
        page,
        page_size: pageSize,
      }),
      constructionApi.listUpdates().catch(() => []),
    ])
      .then(([res, updates]) => {
        if (!active) return
        setProjects(res.items)
        setTotal(res.total)
        setError(null)

        const mediaMap: Record<string, ConstructionMediaItem> = {}
        for (const upd of updates) {
          if (!mediaMap[upd.project_id] && upd.media_items.length > 0) {
            mediaMap[upd.project_id] = upd.media_items[0]
          }
        }
        setCoverMediaByProject(mediaMap)
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiError ? err.message : 'Unable to load projects.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [includeArchived, statusFilter, typeFilter, search, page])

  const totalPages = Math.max(1, Math.ceil(total / pageSize))

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-[#0F172A]">
            Project Portfolio
          </h2>
          <p className="text-xs text-[#64748B]">
            Manage RERA-registered developments, wings, floors, and site
            assignments.
          </p>
        </div>
        <Button
          leftIcon={<Plus className="h-4 w-4" />}
          onClick={() => setCreateOpen(true)}
        >
          New Project
        </Button>
      </div>

      {feedback && (
        <AlertBanner tone="success" title="Project Created">
          {feedback}
        </AlertBanner>
      )}

      {error && (
        <AlertBanner
          tone="error"
          title="Could not load projects"
          action={
            <Button
              size="sm"
              variant="outline"
              onClick={() => void loadProjects()}
            >
              Retry
            </Button>
          }
        >
          {error}
        </AlertBanner>
      )}

      {/* Search & Filters */}
      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
          <div className="relative md:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]" />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
              placeholder="Search project name, code, city, or RERA..."
              aria-label="Search projects"
              className="w-full rounded-lg border border-[#E2E8F0] bg-white py-2.5 pl-9 pr-3 text-sm text-[#0F172A] placeholder:text-slate-400 focus:border-[#2563EB] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20"
            />
          </div>

          <select
            aria-label="Filter by project status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as ProjectStatus | '')
              setPage(1)
            }}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2.5 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
          >
            <option value="">All Statuses</option>
            <option value="PLANNED">Planned</option>
            <option value="UNDER_CONSTRUCTION">Under Construction</option>
            <option value="COMPLETED">Completed</option>
            <option value="ON_HOLD">On Hold</option>
          </select>

          <select
            aria-label="Filter by project type"
            value={typeFilter}
            onChange={(e) => {
              setTypeFilter(e.target.value)
              setPage(1)
            }}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2.5 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
          >
            <option value="">All Types</option>
            {PROJECT_TYPES.map((t) => (
              <option key={t} value={t}>
                {formatStatusLabel(t)}
              </option>
            ))}
          </select>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-[#E2E8F0] pt-3 text-xs text-[#64748B]">
          <span>
            Showing <strong className="text-[#0F172A]">{projects.length}</strong>{' '}
            of <strong className="text-[#0F172A]">{total}</strong> projects
          </span>
          <label className="inline-flex cursor-pointer items-center gap-2 font-medium text-[#0F172A]">
            <input
              type="checkbox"
              checked={includeArchived}
              onChange={(e) => {
                setIncludeArchived(e.target.checked)
                setPage(1)
              }}
              className="h-4 w-4 rounded border-[#E2E8F0] text-[#2563EB] focus:ring-[#2563EB]"
            />
            Show archived projects
          </label>
        </div>
      </Card>

      {/* Project Cards */}
      {loading ? (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <Card key={idx} className="overflow-hidden">
              <Skeleton className="h-40 w-full rounded-none" />
              <div className="p-5 space-y-3">
                <Skeleton className="h-5 w-48" />
                <Skeleton className="h-4 w-32" />
                <Skeleton className="h-3 w-full" />
              </div>
            </Card>
          ))}
        </div>
      ) : projects.length === 0 ? (
        <EmptyState
          icon={<FolderKanban className="h-5 w-5" />}
          title="No projects match your criteria"
          description="Create a new residential or commercial project, or adjust your status/search filters."
          action={
            <Button
              size="sm"
              leftIcon={<Plus className="h-4 w-4" />}
              onClick={() => setCreateOpen(true)}
            >
              Create Project
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
          {projects.map((project) => {
            const cover = coverMediaByProject[project.id]
            const statusMeta = PROJECT_STATUS_META[project.status] ?? {
              label: formatStatusLabel(project.status),
              tone: 'neutral',
            }
            const progress = Math.min(
              100,
              Math.max(0, toNumber(project.construction_progress_percent)),
            )

            return (
              <Card
                key={project.id}
                className="flex flex-col overflow-hidden transition-all duration-150 hover:border-[#2563EB]/50 hover:shadow-md"
              >
                <div className="relative h-40 bg-[#0F172A]">
                  {cover ? (
                    <ProtectedImage
                      mediaId={cover.id}
                      alt={`${project.name} site photo`}
                      className="h-full w-full"
                    />
                  ) : (
                    <div className="relative h-full w-full">
                      <img
                        src={getProjectShowcaseImage(project.project_type)}
                        alt={`${project.name} exterior`}
                        className="h-full w-full object-cover"
                      />
                      <div className="absolute inset-0 bg-gradient-to-t from-[#0F172A]/80 via-[#0F172A]/20 to-transparent" />
                      <span className="absolute bottom-3 left-3 text-xs font-semibold text-white">
                        {formatStatusLabel(project.project_type)} Development
                      </span>
                    </div>
                  )}
                  <div className="absolute left-3 top-3 flex flex-wrap gap-1.5">
                    <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
                    {project.is_archived ? (
                      <Badge tone="error">Archived</Badge>
                    ) : project.is_published ? (
                      <Badge tone="success">Published</Badge>
                    ) : (
                      <Badge tone="neutral">Draft</Badge>
                    )}
                  </div>
                </div>

                <div className="flex flex-1 flex-col justify-between p-5">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <h3 className="truncate text-base font-semibold text-[#0F172A]">
                          {project.name}
                        </h3>
                        <p className="text-xs font-medium text-[#2563EB]">
                          {project.code}
                        </p>
                      </div>
                    </div>

                    <div className="mt-3 space-y-1.5 text-xs text-[#64748B]">
                      <p className="flex items-center gap-1.5">
                        <MapPin className="h-3.5 w-3.5 shrink-0" />
                        <span className="truncate">
                          {project.address}, {project.city}, {project.state}{' '}
                          {project.pin_code}
                        </span>
                      </p>
                      {project.rera_number && (
                        <p className="flex items-center gap-1.5">
                          <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-[#10B981]" />
                          <span>RERA: {project.rera_number}</span>
                        </p>
                      )}
                      <p className="flex items-center gap-1.5">
                        <Calendar className="h-3.5 w-3.5 shrink-0" />
                        <span>
                          Est. Completion:{' '}
                          {formatDate(project.expected_completion_date)}
                        </span>
                      </p>
                    </div>

                    <div className="mt-4 space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="text-[#64748B]">
                          Construction Progress
                        </span>
                        <span className="font-semibold tabular-nums text-[#0F172A]">
                          {progress.toFixed(0)}%
                        </span>
                      </div>
                      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-[#2563EB]"
                          style={{ width: `${progress}%` }}
                        />
                      </div>
                    </div>
                  </div>

                  <div className="mt-5 flex items-center justify-between border-t border-[#E2E8F0] pt-4">
                    <Link
                      to={`/inventory?project=${project.id}`}
                      className="text-xs font-medium text-[#64748B] hover:text-[#0F172A]"
                    >
                      View Inventory
                    </Link>
                    <Link to={`/projects/${project.id}`}>
                      <Button size="sm" variant="outline">
                        Manage Project
                        <ArrowRight className="h-3.5 w-3.5" />
                      </Button>
                    </Link>
                  </div>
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

      <CreateProjectModal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        onCreated={(created) => {
          setCreateOpen(false)
          setFeedback(`Project "${created.name}" (${created.code}) created.`)
          void loadProjects()
        }}
      />
    </div>
  )
}

function CreateProjectModal({
  open,
  onClose,
  onCreated,
}: {
  open: boolean
  onClose: () => void
  onCreated: (project: ProjectItem) => void
}) {
  const [name, setName] = useState('')
  const [code, setCode] = useState('')
  const [projectType, setProjectType] = useState('RESIDENTIAL')
  const [status, setStatus] = useState<ProjectStatus>('UNDER_CONSTRUCTION')
  const [address, setAddress] = useState('')
  const [city, setCity] = useState('')
  const [stateName, setStateName] = useState('')
  const [pinCode, setPinCode] = useState('')
  const [reraNumber, setReraNumber] = useState('')
  const [startDate, setStartDate] = useState('')
  const [expectedCompletion, setExpectedCompletion] = useState('')
  const [progress, setProgress] = useState('0')
  const [description, setDescription] = useState('')
  const [isPublished, setIsPublished] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setError(null)
    setSaving(true)

    const payload: ProjectCreatePayload = {
      name: name.trim(),
      code: code.trim().toUpperCase(),
      description: description.trim() || null,
      address: address.trim(),
      city: city.trim(),
      state: stateName.trim(),
      pin_code: pinCode.trim(),
      rera_number: reraNumber.trim() || null,
      project_type: projectType,
      start_date: startDate || null,
      expected_completion_date: expectedCompletion || null,
      status,
      construction_progress_percent: Number(progress) || 0,
      is_published: isPublished,
    }

    try {
      const created = await projectsApi.create(payload)
      setName('')
      setCode('')
      setAddress('')
      setCity('')
      setStateName('')
      setPinCode('')
      setReraNumber('')
      setDescription('')
      onCreated(created)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to create project.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Create Real Estate Project"
      description="Register a project before configuring towers, wings, floors, and approved flat pricing."
    >
      <form onSubmit={handleSubmit} className="space-y-4 max-h-[75vh] overflow-y-auto pr-1">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Input
            id="proj-name"
            label="Project Name"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Skyline Residency"
          />
          <Input
            id="proj-code"
            label="Project Code"
            required
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="SKY-PUN-01"
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Select
            id="proj-type"
            label="Project Type"
            value={projectType}
            onChange={(e) => setProjectType(e.target.value)}
          >
            {PROJECT_TYPES.map((t) => (
              <option key={t} value={t}>
                {formatStatusLabel(t)}
              </option>
            ))}
          </Select>

          <Select
            id="proj-status"
            label="Lifecycle Status"
            value={status}
            onChange={(e) => setStatus(e.target.value as ProjectStatus)}
          >
            <option value="PLANNED">Planned</option>
            <option value="UNDER_CONSTRUCTION">Under Construction</option>
            <option value="COMPLETED">Completed</option>
            <option value="ON_HOLD">On Hold</option>
          </Select>
        </div>

        <Input
          id="proj-address"
          label="Site Address"
          required
          value={address}
          onChange={(e) => setAddress(e.target.value)}
          placeholder="Survey No. 42, Baner Road"
        />

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Input
            id="proj-city"
            label="City"
            required
            value={city}
            onChange={(e) => setCity(e.target.value)}
            placeholder="Pune"
          />
          <Input
            id="proj-state"
            label="State"
            required
            value={stateName}
            onChange={(e) => setStateName(e.target.value)}
            placeholder="Maharashtra"
          />
          <Input
            id="proj-pin"
            label="PIN Code"
            required
            value={pinCode}
            onChange={(e) => setPinCode(e.target.value)}
            placeholder="411045"
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Input
            id="proj-rera"
            label="RERA Registration No."
            value={reraNumber}
            onChange={(e) => setReraNumber(e.target.value)}
            placeholder="P52100045678"
          />
          <Input
            id="proj-progress"
            label="Initial Progress (%)"
            type="number"
            min={0}
            max={100}
            step="0.5"
            value={progress}
            onChange={(e) => setProgress(e.target.value)}
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Input
            id="proj-start"
            label="Start Date"
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
          />
          <Input
            id="proj-end"
            label="Expected Completion"
            type="date"
            value={expectedCompletion}
            onChange={(e) => setExpectedCompletion(e.target.value)}
          />
        </div>

        <Textarea
          id="proj-desc"
          label="Project Description"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Highlights, amenities, and tower specifications..."
        />

        <label className="flex items-center gap-2.5 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs font-medium text-[#0F172A]">
          <input
            type="checkbox"
            checked={isPublished}
            onChange={(e) => setIsPublished(e.target.checked)}
            className="h-4 w-4 rounded border-[#E2E8F0] text-[#2563EB]"
          />
          Publish project immediately to assigned salespersons
        </label>

        <div className="flex justify-end gap-3 border-t border-[#E2E8F0] pt-4">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saving}>
            Create Project
          </Button>
        </div>
      </form>
    </Modal>
  )
}
