import { BRAND_CONFIG } from '../config/branding'

export type BrandMarkVariant =
  | 'horizontal'
  | 'horizontal-compact'
  | 'stacked'
  | 'shield'

export function BrandMark({
  dark = false,
  compact = false,
  variant = 'horizontal',
  className = '',
  imgClassName,
}: {
  dark?: boolean
  compact?: boolean
  variant?: BrandMarkVariant
  className?: string
  imgClassName?: string
}) {
  const effectiveVariant: BrandMarkVariant = compact ? 'shield' : variant

  const src =
    effectiveVariant === 'shield'
      ? dark
        ? BRAND_CONFIG.logos.shield.dark
        : BRAND_CONFIG.logos.shield.light
      : effectiveVariant === 'stacked'
        ? dark
          ? BRAND_CONFIG.logos.stacked.dark
          : BRAND_CONFIG.logos.stacked.light
        : effectiveVariant === 'horizontal-compact'
          ? dark
            ? BRAND_CONFIG.logos.horizontalCompact.dark
            : BRAND_CONFIG.logos.horizontalCompact.light
          : dark
            ? BRAND_CONFIG.logos.horizontal.dark
            : BRAND_CONFIG.logos.horizontal.light

  const defaultSizeClass =
    effectiveVariant === 'shield'
      ? 'h-9 w-9'
      : effectiveVariant === 'stacked'
        ? 'h-24 w-auto'
        : effectiveVariant === 'horizontal-compact'
          ? 'h-9 w-auto'
          : 'h-10 w-auto max-w-[200px]'

  return (
    <span className={`inline-flex items-center select-none ${className}`}>
      <img
        src={src}
        alt={`${BRAND_CONFIG.productName} — ${BRAND_CONFIG.tagline}`}
        className={`object-contain ${imgClassName ?? defaultSizeClass}`}
        decoding="async"
      />
    </span>
  )
}
