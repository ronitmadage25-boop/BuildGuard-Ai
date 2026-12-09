import { useEffect, useRef, useState } from 'react'
import {
  Pause,
  Play,
  RefreshCw,
  ShieldAlert,
  Trash2,
  Volume2,
} from 'lucide-react'

import { ApiError, callingApi } from '../lib/api'
import { formatBytes, formatDateTime, formatDuration } from '../lib/format'
import type { CallRecordingSummaryItem } from '../types/api'
import { Button } from './ui/Button'
import { ConfirmDialog } from './ui/ConfirmDialog'
import { AlertBanner } from './ui/Feedback'
import { Input } from './ui/Input'
import { Badge, Skeleton } from './ui/Primitives'

const SPEED_OPTIONS = [0.75, 1, 1.25, 1.5, 2]

export function SecureAudioPlayer({
  callId,
  recording,
  isSimulated,
  onRecordingUpdated,
}: {
  callId: string
  recording: CallRecordingSummaryItem
  isSimulated: boolean
  onRecordingUpdated: () => Promise<void> | void
}) {
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const [blobState, setBlobState] = useState<{
    callId: string
    url: string | null
    error: string | null
  }>({ callId: '', url: null, error: null })
  const [reloadNonce, setReloadNonce] = useState(0)

  const [isPlaying, setIsPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration, setDuration] = useState(recording.duration_seconds || 0)
  const [playbackRate, setPlaybackRate] = useState(1)

  const [retryingDownload, setRetryingDownload] = useState(false)
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false)
  const [deleteReason, setDeleteReason] = useState('Compliance & retention policy removal')
  const [deleting, setDeleting] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  useEffect(() => {
    if (recording.status !== 'AVAILABLE') return
    let active = true
    let createdUrl: string | null = null

    callingApi
      .fetchRecordingAudioObjectUrl(callId)
      .then((url) => {
        if (!active) {
          URL.revokeObjectURL(url)
          return
        }
        createdUrl = url
        setBlobState({ callId, url, error: null })
        setIsPlaying(false)
        setCurrentTime(0)
      })
      .catch((err) => {
        if (!active) return
        setBlobState({
          callId,
          url: null,
          error:
            err instanceof ApiError
              ? err.message
              : 'Unable to load authenticated recording stream.',
        })
      })

    return () => {
      active = false
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl)
      }
    }
  }, [callId, recording.status, reloadNonce])

  function togglePlay() {
    const el = audioRef.current
    if (!el) return
    if (el.paused) {
      el.playbackRate = playbackRate
      el.play().then(() => setIsPlaying(true)).catch(() => {
        setActionError('Audio playback could not start in this browser.')
      })
    } else {
      el.pause()
      setIsPlaying(false)
    }
  }

  function handleSeek(nextSec: number) {
    const el = audioRef.current
    if (!el) return
    el.currentTime = nextSec
    setCurrentTime(nextSec)
  }

  function handleSpeedChange(rate: number) {
    setPlaybackRate(rate)
    if (audioRef.current) {
      audioRef.current.playbackRate = rate
    }
  }

  async function handleRetryProviderDownload() {
    setActionError(null)
    setRetryingDownload(true)
    try {
      await callingApi.retryRecordingDownload(callId)
      setReloadNonce((n) => n + 1)
      await onRecordingUpdated()
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.message : 'Retry download failed.',
      )
    } finally {
      setRetryingDownload(false)
    }
  }

  async function handleConfirmDelete() {
    if (deleteReason.trim().length < 3) {
      setActionError('Provide a short reason before deleting the recording.')
      return
    }
    setActionError(null)
    setDeleting(true)
    try {
      await callingApi.deleteRecording(callId, deleteReason.trim())
      setDeleteDialogOpen(false)
      await onRecordingUpdated()
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.message : 'Unable to delete recording.',
      )
    } finally {
      setDeleting(false)
    }
  }

  const loadingAudio =
    recording.status === 'AVAILABLE' && blobState.callId !== callId

  return (
    <div className="space-y-4 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Volume2 className="h-4 w-4 text-[#2563EB]" strokeWidth={1.8} />
          <h4 className="text-sm font-semibold text-[#0F172A]">
            Authenticated Call Recording
          </h4>
          {isSimulated && <Badge tone="warning">Simulated Audio</Badge>}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge
            tone={
              recording.status === 'AVAILABLE'
                ? 'success'
                : recording.status === 'FAILED_DOWNLOAD'
                  ? 'error'
                  : 'neutral'
            }
          >
            {recording.status}
          </Badge>
          {recording.recording_channels && (
            <Badge tone="navy">{recording.recording_channels.toUpperCase()}</Badge>
          )}
        </div>
      </div>

      {actionError && <AlertBanner tone="error">{actionError}</AlertBanner>}

      {recording.status === 'DELETED' && (
        <AlertBanner tone="warning" title="Recording Removed">
          Deleted on {formatDateTime(recording.deleted_at)}. Reason:{' '}
          {recording.deletion_reason || 'Retention removal'}.
        </AlertBanner>
      )}

      {recording.status === 'FAILED_DOWNLOAD' && (
        <AlertBanner
          tone="error"
          title="Recording Retrieval Failed"
          action={
            <Button
              size="sm"
              variant="outline"
              onClick={handleRetryProviderDownload}
              isLoading={retryingDownload}
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            >
              Retry Download
            </Button>
          }
        >
          Attempts: {recording.download_attempts}.{' '}
          {recording.last_error || 'Provider recording download failed.'}
        </AlertBanner>
      )}

      {recording.status === 'PENDING' && (
        <AlertBanner tone="info">
          Recording has not been delivered or retrieved from the telephony provider yet.
        </AlertBanner>
      )}

      {loadingAudio && <Skeleton className="h-16 w-full" />}

      {!loadingAudio && recording.status === 'AVAILABLE' && blobState.error && (
        <AlertBanner
          tone="error"
          action={
            <Button
              size="sm"
              variant="outline"
              onClick={() => setReloadNonce((n) => n + 1)}
            >
              Reload Audio
            </Button>
          }
        >
          {blobState.error}
        </AlertBanner>
      )}

      {!loadingAudio && recording.status === 'AVAILABLE' && blobState.url && (
        <div className="space-y-3 rounded-lg border border-[#E2E8F0] bg-white p-3.5">
          <audio
            ref={audioRef}
            src={blobState.url}
            preload="metadata"
            onLoadedMetadata={(e) => {
              const d = e.currentTarget.duration
              if (Number.isFinite(d) && d > 0) setDuration(d)
            }}
            onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
            onEnded={() => setIsPlaying(false)}
          />

          <div className="flex items-center gap-3">
            <Button
              type="button"
              size="sm"
              onClick={togglePlay}
              aria-label={isPlaying ? 'Pause recording' : 'Play recording'}
              leftIcon={
                isPlaying ? (
                  <Pause className="h-3.5 w-3.5" />
                ) : (
                  <Play className="h-3.5 w-3.5" />
                )
              }
            >
              {isPlaying ? 'Pause' : 'Play'}
            </Button>

            <div className="flex flex-1 flex-col gap-1">
              <input
                type="range"
                aria-label="Recording seek bar"
                min={0}
                max={Math.max(duration, 0.1)}
                step={0.1}
                value={Math.min(currentTime, Math.max(duration, 0.1))}
                onChange={(e) => handleSeek(Number(e.target.value))}
                className="w-full accent-[#2563EB] cursor-pointer"
              />
              <div className="flex justify-between text-[11px] font-medium text-[#64748B] tabular-nums">
                <span>{formatDuration(currentTime)}</span>
                <span>{formatDuration(duration)}</span>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E2E8F0] pt-2.5">
            <div className="flex flex-wrap items-center gap-1">
              <span className="text-[11px] font-medium text-[#64748B] mr-1">
                Speed:
              </span>
              {SPEED_OPTIONS.map((rate) => (
                <button
                  key={rate}
                  type="button"
                  onClick={() => handleSpeedChange(rate)}
                  className={`rounded px-2 py-0.5 text-[11px] font-semibold transition-colors ${
                    playbackRate === rate
                      ? 'bg-[#2563EB] text-white'
                      : 'bg-slate-100 text-[#64748B] hover:bg-slate-200'
                  }`}
                >
                  {rate}x
                </button>
              ))}
            </div>

            <Button
              type="button"
              size="sm"
              variant="ghost"
              className="text-[#EF4444] hover:bg-red-50 hover:text-red-700"
              leftIcon={<Trash2 className="h-3.5 w-3.5" />}
              onClick={() => setDeleteDialogOpen(true)}
            >
              Delete Recording
            </Button>
          </div>
        </div>
      )}

      {/* Recording & Analysis Metadata */}
      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs sm:grid-cols-3">
        <div>
          <dt className="text-[#64748B]">Format / Size</dt>
          <dd className="font-medium text-[#0F172A]">
            {recording.mime_type || '—'} · {formatBytes(recording.size_bytes)}
          </dd>
        </div>
        <div>
          <dt className="text-[#64748B]">Storage</dt>
          <dd className="font-medium text-[#0F172A]">
            Private Encrypted Vault
          </dd>
        </div>
        <div>
          <dt className="text-[#64748B]">Retention Expiry</dt>
          <dd className="font-medium text-[#0F172A]">
            {formatDateTime(recording.retention_expires_at)}
          </dd>
        </div>
        <div className="col-span-2 sm:col-span-3">
          <dt className="text-[#64748B]">Verification Checksum</dt>
          <dd className="truncate font-mono text-[11px] text-[#0F172A]">
            {recording.sha256_checksum || '—'}
          </dd>
        </div>
        <div className="col-span-2 sm:col-span-3 flex flex-wrap items-center gap-2 pt-1">
          <span className="text-[#64748B]">Analysis Status:</span>
          <Badge tone="neutral">
            Transcript:{' '}
            {recording.transcription_status === 'PENDING_PHASE_6'
              ? 'Awaiting Analysis'
              : recording.transcription_status.replace(/_/g, ' ')}
          </Badge>
          <Badge tone="neutral">
            Review:{' '}
            {recording.ai_analysis_status === 'PENDING_PHASE_6'
              ? 'Awaiting Review'
              : recording.ai_analysis_status.replace(/_/g, ' ')}
          </Badge>
        </div>
      </dl>

      <ConfirmDialog
        open={deleteDialogOpen}
        onClose={() => setDeleteDialogOpen(false)}
        onConfirm={handleConfirmDelete}
        title="Delete Call Recording Permanently?"
        description="Removes the stored audio file immediately and preserves an audit record. This cannot be undone."
        confirmLabel="Delete Permanently"
        tone="danger"
        isLoading={deleting}
      >
        <div className="space-y-3">
          <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
            <span>
              Administrators only. Deletion is recorded in the immutable audit log.
            </span>
          </div>
          <Input
            id="delete-rec-reason"
            label="Deletion Reason"
            value={deleteReason}
            onChange={(e) => setDeleteReason(e.target.value)}
            required
          />
        </div>
      </ConfirmDialog>
    </div>
  )
}
