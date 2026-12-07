export function BrandMark({
  dark = false,
  compact = false,
}: {
  dark?: boolean
  compact?: boolean
}) {
  return (
    <div className="inline-flex items-center gap-3">
      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#3B82F6] via-[#2563EB] to-[#0B1F3A] text-white shadow-sm ring-1 ring-white/15">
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
          <path d="M8.5 16.5V9.5l3.5-1.7 3.5 1.7v7" />
          <path d="M12 7.8v8.7" />
        </svg>
      </div>
      {!compact && (
        <div className="leading-tight">
          <span
            className={`block text-base font-bold tracking-tight ${
              dark ? 'text-white' : 'text-[#0F172A]'
            }`}
          >
            BuildGuard <span className="text-[#3B82F6]">AI</span>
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
