import { useEffect, useState } from 'react'
import { ImageOff } from 'lucide-react'

import { constructionApi } from '../lib/api'
import { Skeleton } from './ui/Primitives'

export function ProtectedImage({
  mediaId,
  alt,
  className = '',
  onOpenPreview,
}: {
  mediaId: string
  alt: string
  className?: string
  onOpenPreview?: (objectUrl: string) => void
}) {
  const [loadedState, setLoadedState] = useState<{
    mediaId: string
    url: string | null
    failed: boolean
  }>({ mediaId: '', url: null, failed: false })

  useEffect(() => {
    let active = true
    let createdUrl: string | null = null

    constructionApi
      .fetchMediaObjectUrl(mediaId)
      .then((url: string) => {
        if (!active) {
          URL.revokeObjectURL(url)
          return
        }
        createdUrl = url
        setLoadedState({ mediaId, url, failed: false })
      })
      .catch(() => {
        if (active) {
          setLoadedState({ mediaId, url: null, failed: true })
        }
      })

    return () => {
      active = false
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl)
      }
    }
  }, [mediaId])

  if (loadedState.mediaId !== mediaId) {
    return <Skeleton className={`h-full w-full ${className}`} />
  }

  if (loadedState.failed || !loadedState.url) {
    return (
      <div
        className={`flex h-full w-full flex-col items-center justify-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-center text-xs text-[#64748B] ${className}`}
      >
        <ImageOff className="h-5 w-5" strokeWidth={1.7} />
        <span>Image unavailable</span>
      </div>
    )
  }

  const imageUrl = loadedState.url
  return (
    <img
      src={imageUrl}
      alt={alt}
      onClick={onOpenPreview ? () => onOpenPreview(imageUrl) : undefined}
      className={`${onOpenPreview ? 'cursor-zoom-in' : ''} object-cover ${className}`}
    />
  )
}
