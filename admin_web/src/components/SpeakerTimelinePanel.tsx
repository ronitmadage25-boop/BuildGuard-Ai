import { useMemo, useState } from 'react'
import {
  AlertTriangle,
  Check,
  Clock,
  Edit3,
  Info,
  Users,
  X,
} from 'lucide-react'

import { Button } from './ui/Button'
import { AlertBanner } from './ui/Feedback'
import { Badge } from './ui/Primitives'
import { ApiError, transcriptionApi } from '../lib/api'
import {
  SPEAKER_ROLE_META,
  formatDuration,
  getSpeakerColorStyle,
} from '../lib/format'
import type {
  DetectedSpeakerItem,
  SpeakerDiarizationResultItem,
  SpeakerIntervalItem,
  SpeakerRole,
} from '../types/api'

export function SpeakerTimelinePanel({
  recordingId,
  result,
  audioDurationSeconds,
  currentTime,
  onSeek,
  onSpeakerUpdated,
}: {
  recordingId: string
  result: SpeakerDiarizationResultItem
  audioDurationSeconds: number
  currentTime: number
  onSeek: (seconds: number, autoPlay?: boolean) => void
  onSpeakerUpdated: () => Promise<void> | void
}) {
  const [editingSpeakerId, setEditingSpeakerId] = useState<string | null>(null)
  const [editRole, setEditRole] = useState<SpeakerRole>('UNKNOWN')
  const [editName, setEditName] = useState('')
  const [editNote, setEditNote] = useState('')
  const [savingSpeaker, setSavingSpeaker] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)

  const orderedLabels = useMemo(
    () => result.speakers.map((s) => s.speaker_label),
    [result.speakers],
  )

  const regularIntervalsBySpeaker = useMemo(() => {
    const map = new Map<string, SpeakerIntervalItem[]>()
    for (const label of orderedLabels) {
      map.set(label, [])
    }
    for (const iv of result.intervals) {
      if (iv.timeline_kind !== 'REGULAR') continue
      const arr = map.get(iv.speaker_label)
      if (arr) arr.push(iv)
      else map.set(iv.speaker_label, [iv])
    }
    return map
  }, [orderedLabels, result.intervals])

  const overlapSpans = useMemo(() => {
    const spans: Array<{ start: number; end: number }> = []
    for (const iv of result.intervals) {
      if (iv.timeline_kind === 'REGULAR' && iv.is_overlapping) {
        spans.push({ start: iv.start_seconds, end: iv.end_seconds })
      }
    }
    return spans
  }, [result.intervals])

  const timelineSpan = Math.max(
    audioDurationSeconds,
    result.audio_duration_seconds,
    0.5,
  )
  const playheadPercent = Math.max(
    0,
    Math.min(100, (currentTime / timelineSpan) * 100),
  )

  function beginEdit(spk: DetectedSpeakerItem) {
    setEditingSpeakerId(spk.id)
    setEditRole(spk.assigned_role)
    setEditName(spk.display_name || '')
    setEditNote(spk.attribution_note || '')
    setSaveError(null)
  }

  async function handleSaveSpeaker(e: React.FormEvent) {
    e.preventDefault()
    if (!editingSpeakerId) return
    setSavingSpeaker(true)
    setSaveError(null)
    try {
      await transcriptionApi.updateSpeakerAttribution(recordingId, editingSpeakerId, {
        assigned_role: editRole,
        display_name: editName.trim() || null,
        attribution_note: editNote.trim() || null,
      })
      setEditingSpeakerId(null)
      await onSpeakerUpdated()
    } catch (err) {
      setSaveError(
        err instanceof ApiError ? err.message : 'Unable to save speaker attribution.',
      )
    } finally {
      setSavingSpeaker(false)
    }
  }

  return (
    <div className="space-y-4">
      {/* Additional Speaker Notice (Non-accusatory) */}
      {result.possible_additional_speaker && (
        <AlertBanner
          tone="warning"
          title={`Possible Additional Speaker Detected (${result.detected_speaker_count} detected vs ${result.expected_speaker_count} expected)`}
        >
          More distinct voices were detected than expected. Review intervals cleanly — extra voices may belong to a family member, colleague, speaker phone, or background conversation.
        </AlertBanner>
      )}

      {/* Real Summary Statistics Row */}
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
          <div className="flex items-center justify-between text-[11px] font-medium text-[#64748B]">
            <span>Detected Speakers</span>
            <Users className="h-3.5 w-3.5 text-[#2563EB]" />
          </div>
          <p className="mt-1 text-lg font-bold text-[#0F172A] tabular-nums">
            {result.detected_speaker_count}
          </p>
        </div>

        <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
          <div className="flex items-center justify-between text-[11px] font-medium text-[#64748B]">
            <span>Speech Turns</span>
            <Clock className="h-3.5 w-3.5 text-[#10B981]" />
          </div>
          <p className="mt-1 text-lg font-bold text-[#0F172A] tabular-nums">
            {result.speakers.reduce((acc, s) => acc + s.turn_count, 0)}
          </p>
        </div>

        <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
          <div className="flex items-center justify-between text-[11px] font-medium text-[#64748B]">
            <span>Overlap Duration</span>
            <AlertTriangle className="h-3.5 w-3.5 text-[#F59E0B]" />
          </div>
          <p className="mt-1 text-lg font-bold text-[#0F172A] tabular-nums">
            {result.total_overlap_seconds.toFixed(1)}s
          </p>
        </div>

        <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3">
          <div className="flex items-center justify-between text-[11px] font-medium text-[#64748B]">
            <span>Analysis Time</span>
            <Clock className="h-3.5 w-3.5 text-[#64748B]" />
          </div>
          <p className="mt-1 text-lg font-bold text-[#0F172A] tabular-nums">
            {result.processing_duration_seconds.toFixed(1)}s
          </p>
        </div>
      </div>

      {/* Horizontal Multi-Track Speaker Timeline */}
      <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h4 className="text-xs font-bold uppercase tracking-wide text-[#0F172A]">
              Speaker Interval Timeline
            </h4>
            <p className="text-[11px] text-[#64748B]">
              Click any interval or track position to seek audio playback.
            </p>
          </div>
          <span className="text-[11px] font-semibold text-[#64748B] tabular-nums">
            00:00 – {formatDuration(timelineSpan)}
          </span>
        </div>

        {result.speakers.length === 0 ? (
          <p className="py-4 text-center text-xs text-[#64748B]">
            No voiced speaker turns detected above silence threshold.
          </p>
        ) : (
          <div className="relative space-y-2.5 pt-1">
            {result.speakers.map((spk, idx) => {
              const style = getSpeakerColorStyle(spk.speaker_label, orderedLabels)
              const intervals = regularIntervalsBySpeaker.get(spk.speaker_label) || []
              const labelText =
                spk.display_name ||
                `Speaker ${idx + 1} (${spk.speaker_label})`

              return (
                <div key={spk.id} className="space-y-1">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-semibold text-[#0F172A] truncate">
                      {labelText}
                    </span>
                    <span className="text-[#64748B] tabular-nums">
                      {spk.total_speaking_seconds.toFixed(1)}s ({spk.speaking_percentage.toFixed(0)}%)
                    </span>
                  </div>

                  <div
                    role="button"
                    tabIndex={0}
                    aria-label={`Timeline track for ${labelText}`}
                    onClick={(e) => {
                      const rect = e.currentTarget.getBoundingClientRect()
                      const ratio = Math.max(
                        0,
                        Math.min(1, (e.clientX - rect.left) / rect.width),
                      )
                      onSeek(ratio * timelineSpan, true)
                    }}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && intervals[0]) {
                        onSeek(intervals[0].start_seconds, true)
                      }
                    }}
                    className="relative h-6 w-full cursor-pointer overflow-hidden rounded-md border border-[#E2E8F0] bg-[#F8FAFC]"
                  >
                    {intervals.map((iv) => {
                      const leftPct = (iv.start_seconds / timelineSpan) * 100
                      const widthPct = Math.max(
                        0.8,
                        ((iv.end_seconds - iv.start_seconds) / timelineSpan) * 100,
                      )
                      return (
                        <button
                          key={iv.id}
                          type="button"
                          title={`${labelText}: ${formatDuration(iv.start_seconds)} – ${formatDuration(iv.end_seconds)}${iv.is_overlapping ? ' (Overlap)' : ''}`}
                          onClick={(e) => {
                            e.stopPropagation()
                            onSeek(iv.start_seconds, true)
                          }}
                          style={{
                            left: `${Math.min(100, Math.max(0, leftPct))}%`,
                            width: `${Math.min(100 - leftPct, widthPct)}%`,
                          }}
                          className={`absolute top-0.5 bottom-0.5 rounded-[3px] transition-opacity hover:opacity-90 ${style.bar} ${
                            iv.is_overlapping ? 'ring-1 ring-[#0F172A]/40' : ''
                          }`}
                        />
                      )
                    })}

                    {/* Synchronized Playback Playhead */}
                    <div
                      style={{ left: `${playheadPercent}%` }}
                      className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-[#0F172A] z-10"
                    />
                  </div>
                </div>
              )
            })}

            {/* Overlapping Speech Marker Track */}
            {overlapSpans.length > 0 && (
              <div className="space-y-1 pt-1">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-semibold text-amber-800">
                    Overlapping Speech Intervals
                  </span>
                  <span className="text-[#64748B] tabular-nums">
                    {result.overlap_segment_count} windows ({result.total_overlap_seconds.toFixed(1)}s)
                  </span>
                </div>
                <div className="relative h-3 w-full overflow-hidden rounded-md border border-amber-200 bg-amber-50/60">
                  {overlapSpans.map((ov, i) => {
                    const leftPct = (ov.start / timelineSpan) * 100
                    const widthPct = Math.max(
                      0.8,
                      ((ov.end - ov.start) / timelineSpan) * 100,
                    )
                    return (
                      <button
                        key={`${ov.start}-${i}`}
                        type="button"
                        title={`Overlap: ${formatDuration(ov.start)} – ${formatDuration(ov.end)}`}
                        onClick={() => onSeek(ov.start, true)}
                        style={{
                          left: `${Math.min(100, leftPct)}%`,
                          width: `${Math.min(100 - leftPct, widthPct)}%`,
                        }}
                        className="absolute top-0 bottom-0 bg-[#F59E0B] hover:bg-amber-600"
                      />
                    )
                  })}
                  <div
                    style={{ left: `${playheadPercent}%` }}
                    className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-[#0F172A] z-10"
                  />
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Detected Speakers & Role Assignment Cards */}
      <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-xs font-bold uppercase tracking-wide text-[#0F172A]">
            Detected Speakers &amp; Verified Roles
          </h4>
          <span className="text-[11px] text-[#64748B]">
            Manual confirmation required — no automatic voice biometrics
          </span>
        </div>

        <div className="space-y-2.5">
          {result.speakers.map((spk, idx) => {
            const color = getSpeakerColorStyle(spk.speaker_label, orderedLabels)
            const roleMeta = SPEAKER_ROLE_META[spk.assigned_role]
            const isEditing = editingSpeakerId === spk.id

            return (
              <div
                key={spk.id}
                className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC]/70 p-3 space-y-2.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span
                      className={`inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border text-xs font-bold ${color.bg} ${color.text} ${color.border}`}
                    >
                      S{idx + 1}
                    </span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-xs font-bold text-[#0F172A] truncate">
                          {spk.display_name || `Speaker ${idx + 1}`}
                        </span>
                        <span className="text-[11px] font-medium text-[#64748B]">
                          ({spk.speaker_label})
                        </span>
                        <Badge tone={roleMeta.tone}>{roleMeta.label}</Badge>
                        {spk.is_additional_speaker && (
                          <Badge tone="warning">Additional Voice</Badge>
                        )}
                      </div>
                      <p className="mt-0.5 text-[11px] text-[#64748B] tabular-nums">
                        {spk.total_speaking_seconds.toFixed(1)}s speaking ·{' '}
                        {spk.turn_count} turns · {spk.speaking_percentage.toFixed(1)}% share
                      </p>
                    </div>
                  </div>

                  {!isEditing && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      leftIcon={<Edit3 className="h-3 w-3" />}
                      onClick={() => beginEdit(spk)}
                    >
                      Assign Role
                    </Button>
                  )}
                </div>

                {/* Proportional Share Progress Indicator */}
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className={`h-full transition-all duration-300 ${color.bar}`}
                    style={{
                      width: `${Math.min(100, Math.max(2, spk.speaking_percentage))}%`,
                    }}
                  />
                </div>

                {isEditing && (
                  <form
                    onSubmit={handleSaveSpeaker}
                    className="rounded-lg border border-[#CBD5E1] bg-white p-3 space-y-2.5"
                  >
                    {saveError && <AlertBanner tone="error">{saveError}</AlertBanner>}
                    <div className="grid gap-2.5 sm:grid-cols-2">
                      <div>
                        <label className="block text-[11px] font-semibold text-[#0F172A]">
                          Verified Participant Role
                        </label>
                        <select
                          value={editRole}
                          onChange={(e) => setEditRole(e.target.value as SpeakerRole)}
                          className="mt-1 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                        >
                          <option value="UNKNOWN">Unassigned Role</option>
                          <option value="SALESPERSON">Salesperson</option>
                          <option value="CUSTOMER">Customer</option>
                          <option value="ADDITIONAL_PARTICIPANT">
                            Additional Participant
                          </option>
                        </select>
                      </div>

                      <div>
                        <label className="block text-[11px] font-semibold text-[#0F172A]">
                          Custom Display Label (Optional)
                        </label>
                        <input
                          type="text"
                          maxLength={120}
                          placeholder="e.g., Rohan (Sales) or Customer Spouse"
                          value={editName}
                          onChange={(e) => setEditName(e.target.value)}
                          className="mt-1 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                        />
                      </div>
                    </div>

                    <div>
                      <label className="block text-[11px] font-semibold text-[#0F172A]">
                        Attribution Note (Optional)
                      </label>
                      <input
                        type="text"
                        maxLength={255}
                        placeholder="e.g., Introduced themselves at 00:04"
                        value={editNote}
                        onChange={(e) => setEditNote(e.target.value)}
                        className="mt-1 w-full rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                      />
                    </div>

                    <div className="flex justify-end gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        leftIcon={<X className="h-3.5 w-3.5" />}
                        onClick={() => setEditingSpeakerId(null)}
                      >
                        Cancel
                      </Button>
                      <Button
                        type="submit"
                        size="sm"
                        variant="primary"
                        isLoading={savingSpeaker}
                        leftIcon={<Check className="h-3.5 w-3.5" />}
                      >
                        Save Role
                      </Button>
                    </div>
                  </form>
                )}
              </div>
            )
          })}
        </div>

        <div className="flex items-start gap-2 rounded-lg bg-[#F8FAFC] px-3 py-2 text-[11px] text-[#64748B]">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#2563EB]" />
          <span>{result.overlap_counting_note}</span>
        </div>
      </div>
    </div>
  )
}
