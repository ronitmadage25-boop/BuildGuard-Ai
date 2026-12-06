import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  Camera,
  CheckCircle2,
  HardHat,
  Plus,
  Upload,
  XCircle,
} from 'lucide-react'

import { ProtectedImage } from '../components/ProtectedImage'
import { Button } from '../components/ui/Button'
import { AlertBanner, EmptyState } from '../components/ui/Feedback'
import { Select, Textarea } from '../components/ui/FormControls'
import { Input } from '../components/ui/Input'
import { Modal } from '../components/ui/Modal'
import { Badge, Card, Skeleton } from '../components/ui/Primitives'
import { ApiError, constructionApi, projectsApi } from '../lib/api'
import {
  APPROVAL_STATUS_META,
  formatDate,
  formatDateTime,
  MILESTONE_STATUS_META,
  toNumber,
} from '../lib/format'
import type {
  ApprovalStatus,
  ConstructionUpdateItem,
  MilestoneItem,
  MilestoneStatus,
  ProjectItem,
  WingItem,
} from '../types/api'

const MAX_IMAGE_BYTES = 5 * 1024 * 1024

export function ConstructionPage() {
  const [projects, setProjects] = useState<ProjectItem[]>([])
  const [selectedProjectId, setSelectedProjectId] = useState('')
  const [wings, setWings] = useState<WingItem[]>([])
  const [selectedWingId, setSelectedWingId] = useState('')
  const [approvalFilter, setApprovalFilter] = useState<ApprovalStatus | ''>('')

  const [milestones, setMilestones] = useState<MilestoneItem[]>([])
  const [updates, setUpdates] = useState<ConstructionUpdateItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const [milestoneModalOpen, setMilestoneModalOpen] = useState(false)
  const [editingMilestone, setEditingMilestone] = useState<MilestoneItem | null>(null)
  const [updateModalOpen, setUpdateModalOpen] = useState(false)
  const [reviewTarget, setReviewTarget] = useState<{
    update: ConstructionUpdateItem
    approve: boolean
  } | null>(null)
  const [lightboxUrl, setLightboxUrl] = useState<string | null>(null)

  const loadWorkspace = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const projRes = await projectsApi.list({ page: 1, page_size: 100 })
      setProjects(projRes.items)

      const activeProjId =
        projRes.items.find((p) => p.id === selectedProjectId)?.id ??
        projRes.items[0]?.id ??
        ''
      setSelectedProjectId(activeProjId)

      if (activeProjId) {
        const [wingRows, milestoneRows, updateRows] = await Promise.all([
          projectsApi.listWings(activeProjId),
          constructionApi.listMilestones(activeProjId, selectedWingId || undefined),
          constructionApi.listUpdates({
            project_id: activeProjId,
            wing_id: selectedWingId || undefined,
            approval_status: approvalFilter || undefined,
          }),
        ])
        setWings(wingRows)
        setMilestones(milestoneRows)
        setUpdates(updateRows)
      } else {
        setWings([])
        setMilestones([])
        setUpdates([])
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to load construction tracking workspace.',
      )
    } finally {
      setLoading(false)
    }
  }, [selectedProjectId, selectedWingId, approvalFilter])

  useEffect(() => {
    let active = true
    projectsApi
      .list({ page: 1, page_size: 100 })
      .then(async (projRes) => {
        if (!active) return
        setProjects(projRes.items)
        const activeProjId =
          projRes.items.find((p) => p.id === selectedProjectId)?.id ??
          projRes.items[0]?.id ??
          ''
        setSelectedProjectId(activeProjId)
        if (!activeProjId) {
          setWings([])
          setMilestones([])
          setUpdates([])
          setError(null)
          return
        }
        const [wingRows, milestoneRows, updateRows] = await Promise.all([
          projectsApi.listWings(activeProjId),
          constructionApi.listMilestones(
            activeProjId,
            selectedWingId || undefined,
          ),
          constructionApi.listUpdates({
            project_id: activeProjId,
            wing_id: selectedWingId || undefined,
            approval_status: approvalFilter || undefined,
          }),
        ])
        if (!active) return
        setWings(wingRows)
        setMilestones(milestoneRows)
        setUpdates(updateRows)
        setError(null)
      })
      .catch((err) => {
        if (!active) return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load construction tracking workspace.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [selectedProjectId, selectedWingId, approvalFilter])

  const activeProject = projects.find((p) => p.id === selectedProjectId)

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-[#0F172A]">
            Construction Progress, Milestones & Site Media
          </h2>
          <p className="text-xs text-[#64748B]">
            Verify site photos submitted by engineers/salespersons and publish
            official completion progress.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            size="sm"
            leftIcon={<Plus className="h-4 w-4" />}
            disabled={!selectedProjectId}
            onClick={() => {
              setEditingMilestone(null)
              setMilestoneModalOpen(true)
            }}
          >
            Add Milestone
          </Button>
          <Button
            size="sm"
            leftIcon={<Camera className="h-4 w-4" />}
            disabled={!selectedProjectId}
            onClick={() => setUpdateModalOpen(true)}
          >
            Post Update & Photos
          </Button>
        </div>
      </div>

      {feedback && <AlertBanner tone="success">{feedback}</AlertBanner>}
      {error && (
        <AlertBanner
          tone="error"
          action={
            <Button size="sm" variant="outline" onClick={() => void loadWorkspace()}>
              Retry
            </Button>
          }
        >
          {error}
        </AlertBanner>
      )}

      {/* Filters */}
      <Card className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <select
            aria-label="Select project"
            value={selectedProjectId}
            onChange={(e) => {
              setSelectedProjectId(e.target.value)
              setSelectedWingId('')
            }}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2.5 text-sm text-[#0F172A]"
          >
            {projects.length === 0 && <option value="">No Projects</option>}
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.code})
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by wing"
            value={selectedWingId}
            onChange={(e) => setSelectedWingId(e.target.value)}
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2.5 text-sm text-[#0F172A]"
          >
            <option value="">All Wings</option>
            {wings.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by review status"
            value={approvalFilter}
            onChange={(e) =>
              setApprovalFilter(e.target.value as ApprovalStatus | '')
            }
            className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-2.5 text-sm text-[#0F172A]"
          >
            <option value="">All Approval States</option>
            <option value="PENDING_APPROVAL">Pending Approval</option>
            <option value="APPROVED">Approved</option>
            <option value="REJECTED">Rejected</option>
          </select>
        </div>
      </Card>

      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-48 w-full" />
        </div>
      ) : !activeProject ? (
        <EmptyState
          icon={<HardHat className="h-5 w-5" />}
          title="Create a project first"
          description="Construction milestones and verified photo logs are organized inside your registered real estate projects."
        />
      ) : (
        <>
          {/* Milestones */}
          <Card className="p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-base font-semibold text-[#0F172A]">
                  Construction Milestones — {activeProject.name}
                </h3>
                <p className="text-xs text-[#64748B]">
                  Project Progress:{' '}
                  <strong className="text-[#0F172A]">
                    {toNumber(activeProject.construction_progress_percent).toFixed(0)}%
                  </strong>
                </p>
              </div>
              <Badge tone="primary">{milestones.length} Milestones</Badge>
            </div>

            {milestones.length === 0 ? (
              <p className="rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] p-6 text-center text-xs text-[#64748B]">
                No milestones added yet (e.g., Foundation, Plinth, Slab 10, Finishing).
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {milestones.map((m) => {
                  const meta = MILESTONE_STATUS_META[m.status]
                  const pct = Math.min(100, Math.max(0, toNumber(m.completion_percent)))
                  return (
                    <div
                      key={m.id}
                      className="rounded-xl border border-[#E2E8F0] p-4 space-y-2.5"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-semibold text-[#0F172A]">
                            {m.name}
                          </p>
                          <p className="text-xs text-[#64748B]">
                            Target: {formatDate(m.target_date)}
                          </p>
                        </div>
                        <div className="flex items-center gap-2">
                          <Badge tone={meta.tone}>{meta.label}</Badge>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => {
                              setEditingMilestone(m)
                              setMilestoneModalOpen(true)
                            }}
                          >
                            Edit
                          </Button>
                        </div>
                      </div>
                      <div className="space-y-1">
                        <div className="flex justify-between text-xs">
                          <span className="text-[#64748B]">Completion</span>
                          <span className="font-semibold tabular-nums">
                            {pct.toFixed(0)}%
                          </span>
                        </div>
                        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                          <div
                            className="h-full rounded-full bg-[#10B981]"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </Card>

          {/* Site Updates & Protected Photos */}
          <div className="space-y-4">
            <h3 className="text-base font-semibold text-[#0F172A]">
              Progress Logs & Site Inspection Photos ({updates.length})
            </h3>

            {updates.length === 0 ? (
              <EmptyState
                icon={<Camera className="h-5 w-5" />}
                title="No site updates logged"
                description="Submit a construction progress update and attach authenticated site photos (JPEG, PNG, or WebP up to 5 MB)."
                action={
                  <Button size="sm" onClick={() => setUpdateModalOpen(true)}>
                    Post Construction Update
                  </Button>
                }
              />
            ) : (
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                {updates.map((upd) => {
                  const statusMeta = APPROVAL_STATUS_META[upd.approval_status]
                  return (
                    <Card key={upd.id} className="p-5 space-y-4">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
                            {upd.is_published && (
                              <Badge tone="primary">Published</Badge>
                            )}
                            <Badge tone="neutral">
                              {toNumber(upd.progress_percent).toFixed(0)}%
                            </Badge>
                          </div>
                          <h4 className="mt-2 text-base font-semibold text-[#0F172A]">
                            {upd.title}
                          </h4>
                          <p className="text-xs text-[#64748B]">
                            Log Date: {formatDate(upd.update_date)} · Created{' '}
                            {formatDateTime(upd.created_at)}
                          </p>
                        </div>
                      </div>

                      <p className="text-xs leading-relaxed text-[#0F172A]">
                        {upd.description}
                      </p>

                      {upd.media_items.length > 0 && (
                        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                          {upd.media_items.map((media) => (
                            <div
                              key={media.id}
                              className="h-28 overflow-hidden rounded-lg border border-[#E2E8F0] bg-[#F8FAFC]"
                            >
                              <ProtectedImage
                                mediaId={media.id}
                                alt={media.original_filename}
                                className="h-full w-full"
                                onOpenPreview={(url) => setLightboxUrl(url)}
                              />
                            </div>
                          ))}
                        </div>
                      )}

                      {upd.review_notes && (
                        <p className="rounded-lg bg-[#F8FAFC] p-2.5 text-xs text-[#64748B]">
                          Review notes: {upd.review_notes}
                        </p>
                      )}

                      {upd.approval_status === 'PENDING_APPROVAL' && (
                        <div className="flex flex-wrap justify-end gap-2 border-t border-[#E2E8F0] pt-3">
                          <Button
                            size="sm"
                            variant="outline"
                            leftIcon={<XCircle className="h-3.5 w-3.5 text-[#EF4444]" />}
                            onClick={() =>
                              setReviewTarget({ update: upd, approve: false })
                            }
                          >
                            Reject
                          </Button>
                          <Button
                            size="sm"
                            leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
                            onClick={() =>
                              setReviewTarget({ update: upd, approve: true })
                            }
                          >
                            Approve & Publish
                          </Button>
                        </div>
                      )}
                    </Card>
                  )
                })}
              </div>
            )}
          </div>
        </>
      )}

      {/* Modals */}
      {selectedProjectId && milestoneModalOpen && (
        <MilestoneModal
          key={editingMilestone?.id ?? 'new-milestone'}
          open={milestoneModalOpen}
          projectId={selectedProjectId}
          wings={wings}
          milestone={editingMilestone}
          onClose={() => setMilestoneModalOpen(false)}
          onSaved={async () => {
            setMilestoneModalOpen(false)
            setFeedback('Construction milestone saved.')
            await loadWorkspace()
          }}
        />
      )}

      {selectedProjectId && (
        <PostUpdateModal
          open={updateModalOpen}
          projectId={selectedProjectId}
          wings={wings}
          milestones={milestones}
          onClose={() => setUpdateModalOpen(false)}
          onSubmitted={async () => {
            setUpdateModalOpen(false)
            setFeedback('Construction update & site photos uploaded.')
            await loadWorkspace()
          }}
        />
      )}

      {reviewTarget && (
        <ReviewUpdateModal
          update={reviewTarget.update}
          approve={reviewTarget.approve}
          onClose={() => setReviewTarget(null)}
          onDone={async () => {
            setReviewTarget(null)
            setFeedback(
              reviewTarget.approve
                ? 'Construction update approved and published.'
                : 'Construction update rejected.',
            )
            await loadWorkspace()
          }}
        />
      )}

      <Modal
        open={Boolean(lightboxUrl)}
        onClose={() => setLightboxUrl(null)}
        title="Authenticated Site Inspection Photo"
      >
        {lightboxUrl && (
          <img
            src={lightboxUrl}
            alt="Full site photo preview"
            className="max-h-[70vh] w-full rounded-lg object-contain bg-[#0F172A]"
          />
        )}
      </Modal>
    </div>
  )
}

function MilestoneModal({
  open,
  projectId,
  wings,
  milestone,
  onClose,
  onSaved,
}: {
  open: boolean
  projectId: string
  wings: WingItem[]
  milestone: MilestoneItem | null
  onClose: () => void
  onSaved: () => void
}) {
  const [name, setName] = useState(milestone?.name || '')
  const [wingId, setWingId] = useState(milestone?.wing_id || '')
  const [targetDate, setTargetDate] = useState(milestone?.target_date || '')
  const [completionPercent, setCompletionPercent] = useState(
    milestone ? String(toNumber(milestone.completion_percent)) : '0',
  )
  const [status, setStatus] = useState<MilestoneStatus>(
    milestone?.status || 'IN_PROGRESS',
  )
  const [sortOrder, setSortOrder] = useState(
    milestone ? String(milestone.sort_order) : '1',
  )
  const [description, setDescription] = useState(milestone?.description || '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      if (milestone) {
        await constructionApi.updateMilestone(milestone.id, {
          name: name.trim(),
          description: description.trim() || null,
          target_date: targetDate || null,
          completion_percent: Number(completionPercent) || 0,
          status,
          sort_order: Number(sortOrder) || 0,
        })
      } else {
        await constructionApi.createMilestone({
          project_id: projectId,
          wing_id: wingId || null,
          name: name.trim(),
          description: description.trim() || null,
          target_date: targetDate || null,
          completion_percent: Number(completionPercent) || 0,
          status,
          sort_order: Number(sortOrder) || 0,
        })
      }
      onSaved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to save milestone.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={milestone ? 'Update Milestone' : 'Create Construction Milestone'}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}
        <Input
          id="ms-name"
          label="Milestone Name"
          required
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="5th Floor RCC Slab"
        />
        <div className="grid grid-cols-2 gap-3">
          {!milestone && (
            <Select
              id="ms-wing"
              label="Wing (Optional)"
              value={wingId}
              onChange={(e) => setWingId(e.target.value)}
            >
              <option value="">All Project Wings</option>
              {wings.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </Select>
          )}
          <Input
            id="ms-target"
            label="Target Date"
            type="date"
            value={targetDate}
            onChange={(e) => setTargetDate(e.target.value)}
          />
        </div>
        <div className="grid grid-cols-3 gap-3">
          <Select
            id="ms-status"
            label="Status"
            value={status}
            onChange={(e) => setStatus(e.target.value as MilestoneStatus)}
          >
            <option value="NOT_STARTED">Not Started</option>
            <option value="IN_PROGRESS">In Progress</option>
            <option value="COMPLETED">Completed</option>
            <option value="DELAYED">Delayed</option>
          </Select>
          <Input
            id="ms-pct"
            label="Completion (%)"
            type="number"
            min={0}
            max={100}
            value={completionPercent}
            onChange={(e) => setCompletionPercent(e.target.value)}
          />
          <Input
            id="ms-order"
            label="Sequence Order"
            type="number"
            min={0}
            value={sortOrder}
            onChange={(e) => setSortOrder(e.target.value)}
          />
        </div>
        <Textarea
          id="ms-desc"
          label="Notes"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saving}>
            Save Milestone
          </Button>
        </div>
      </form>
    </Modal>
  )
}

function PostUpdateModal({
  open,
  projectId,
  wings,
  milestones,
  onClose,
  onSubmitted,
}: {
  open: boolean
  projectId: string
  wings: WingItem[]
  milestones: MilestoneItem[]
  onClose: () => void
  onSubmitted: () => void
}) {
  const [title, setTitle] = useState('')
  const [wingId, setWingId] = useState('')
  const [milestoneId, setMilestoneId] = useState('')
  const [updateDate, setUpdateDate] = useState(() =>
    new Date().toISOString().slice(0, 10),
  )
  const [progressPercent, setProgressPercent] = useState('45')
  const [description, setDescription] = useState('')
  const [publishImmediately, setPublishImmediately] = useState(true)
  const [files, setFiles] = useState<File[]>([])
  const [uploadProgress, setUploadProgress] = useState<number | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function handleFileChange(fileList: FileList | null) {
    if (!fileList) return
    const selected = Array.from(fileList)
    for (const file of selected) {
      if (file.size > MAX_IMAGE_BYTES) {
        setError(`"${file.name}" exceeds the 5 MB upload limit.`)
        return
      }
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
        setError(`"${file.name}" must be JPEG, PNG, or WebP.`)
        return
      }
    }
    setError(null)
    setFiles(selected)
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    setUploadProgress(null)
    try {
      const created = await constructionApi.createUpdate({
        project_id: projectId,
        wing_id: wingId || null,
        milestone_id: milestoneId || null,
        title: title.trim(),
        description: description.trim(),
        update_date: updateDate,
        progress_percent: Number(progressPercent) || 0,
        publish_immediately: publishImmediately,
      })

      for (let idx = 0; idx < files.length; idx++) {
        await constructionApi.uploadMedia(created.id, files[idx], (pct) => {
          const overall = Math.round(((idx + pct / 100) / files.length) * 100)
          setUploadProgress(overall)
        })
      }

      setTitle('')
      setDescription('')
      setFiles([])
      onSubmitted()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Failed to submit construction update.',
      )
    } finally {
      setSaving(false)
      setUploadProgress(null)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Post Site Progress & Upload Photos">
      <form onSubmit={handleSubmit} className="space-y-4 max-h-[75vh] overflow-y-auto pr-1">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        <Input
          id="upd-title"
          label="Update Title"
          required
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Tower A 5th Slab Concreting Completed"
        />

        <div className="grid grid-cols-2 gap-3">
          <Select
            id="upd-wing"
            label="Wing (Optional)"
            value={wingId}
            onChange={(e) => setWingId(e.target.value)}
          >
            <option value="">All Wings</option>
            {wings.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
          </Select>

          <Select
            id="upd-ms"
            label="Milestone (Optional)"
            value={milestoneId}
            onChange={(e) => setMilestoneId(e.target.value)}
          >
            <option value="">None</option>
            {milestones.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </Select>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <Input
            id="upd-date"
            label="Log Date"
            type="date"
            required
            value={updateDate}
            onChange={(e) => setUpdateDate(e.target.value)}
          />
          <Input
            id="upd-prog"
            label="Updated Progress (%)"
            type="number"
            min={0}
            max={100}
            required
            value={progressPercent}
            onChange={(e) => setProgressPercent(e.target.value)}
          />
        </div>

        <Textarea
          id="upd-desc"
          label="Inspection Summary"
          required
          minLength={3}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />

        <div className="rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] p-4 space-y-2">
          <label
            htmlFor="upd-photos"
            className="flex cursor-pointer items-center justify-center gap-2 text-xs font-semibold text-[#2563EB]"
          >
            <Upload className="h-4 w-4" />
            Select JPEG, PNG, or WebP site photos (max 5 MB each)
          </label>
          <input
            id="upd-photos"
            type="file"
            multiple
            accept="image/jpeg,image/png,image/webp"
            onChange={(e) => handleFileChange(e.target.files)}
            className="hidden"
          />
          {files.length > 0 && (
            <p className="text-center text-xs text-[#0F172A]">
              {files.length} photo(s) ready:{' '}
              {files.map((f) => f.name).join(', ')}
            </p>
          )}
          {uploadProgress !== null && (
            <div className="space-y-1">
              <div className="flex justify-between text-[11px] text-[#64748B]">
                <span>Uploading securely...</span>
                <span>{uploadProgress}%</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                <div
                  className="h-full bg-[#2563EB] transition-all"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
            </div>
          )}
        </div>

        <label className="flex items-center gap-2 text-xs font-medium text-[#0F172A]">
          <input
            type="checkbox"
            checked={publishImmediately}
            onChange={(e) => setPublishImmediately(e.target.checked)}
            className="h-4 w-4 rounded border-[#E2E8F0] text-[#2563EB]"
          />
          Approve & publish immediately (Admin)
        </label>

        <div className="flex justify-end gap-2 border-t border-[#E2E8F0] pt-3">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" isLoading={saving}>
            Submit Update
          </Button>
        </div>
      </form>
    </Modal>
  )
}

function ReviewUpdateModal({
  update,
  approve,
  onClose,
  onDone,
}: {
  update: ConstructionUpdateItem
  approve: boolean
  onClose: () => void
  onDone: () => void
}) {
  const [notes, setNotes] = useState('')
  const [publish, setPublish] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setSaving(true)
    setError(null)
    try {
      if (approve) {
        await constructionApi.approveUpdate(update.id, {
          publish,
          review_notes: notes.trim() || null,
        })
      } else {
        await constructionApi.rejectUpdate(update.id, {
          review_notes: notes.trim() || null,
        })
      }
      onDone()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Review failed.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={approve ? 'Approve Site Progress Update' : 'Reject Site Progress Update'}
      description={update.title}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner tone="error">{error}</AlertBanner>}

        {approve && (
          <label className="flex items-center gap-2 text-xs font-medium text-[#0F172A]">
            <input
              type="checkbox"
              checked={publish}
              onChange={(e) => setPublish(e.target.checked)}
              className="h-4 w-4 rounded border-[#E2E8F0] text-[#2563EB]"
            />
            Publish update & update official project completion ({toNumber(update.progress_percent)}%)
          </label>
        )}

        <Textarea
          id="rev-notes"
          label="Review Remarks"
          required={!approve}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder={
            approve
              ? 'Verified site photographs...'
              : 'Explain required corrections or unclear imagery...'
          }
        />

        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            variant={approve ? 'primary' : 'danger'}
            isLoading={saving}
          >
            {approve ? 'Confirm Approval' : 'Reject Update'}
          </Button>
        </div>
      </form>
    </Modal>
  )
}
