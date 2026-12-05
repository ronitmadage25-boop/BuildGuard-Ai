export function BrandMark({
  dark = false,
  compact = false,
}: {
  dark?: boolean
  compact?: boolean
}) {
  return (
    <div className="inline-flex items-center gap-3">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#2563EB] text-white shadow-xs">
        <svg
          className="h-5 w-5"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.9"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M12 2 4 5.5v6.2c0 5.1 3.4 9.5 8 10.8 4.6-1.3 8-5.7 8-10.8V5.5L12 2Z" />
          <path d="M9 17V9.5l3-1.5 3 1.5V17" />
          <path d="M12 8v9" />
        </svg>
      </div>
      {!compact && (
        <div className="leading-tight">
          <span
            className={`block text-base font-semibold tracking-tight ${
              dark ? 'text-white' : 'text-[#0F172A]'
            }`}
          >
            BuildGuard AI
          </span>
          <span
            className={`block text-[11px] font-medium ${
              dark ? 'text-slate-400' : 'text-[#64748B]'
            }`}
          >
            Enterprise Real Estate CRM
          </span>
        </div>
      )}
    </div>
  )
}
