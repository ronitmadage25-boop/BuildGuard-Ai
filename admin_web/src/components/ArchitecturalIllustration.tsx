export function ArchitecturalIllustration() {
  return (
    <div className="relative overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
      <svg
        viewBox="0 0 460 220"
        className="h-auto w-full"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        {/* Subtle blueprint grid */}
        <path
          d="M0 40H460M0 80H460M0 120H460M0 160H460M0 200H460M60 0V220M140 0V220M220 0V220M300 0V220M380 0V220"
          stroke="#1E293B"
          strokeWidth="1"
        />

        {/* Ground baseline */}
        <path d="M24 196H436" stroke="#334155" strokeWidth="1.5" />

        {/* Left residential tower */}
        <rect
          x="56"
          y="74"
          width="88"
          height="122"
          rx="3"
          fill="#0F172A"
          stroke="#334155"
          strokeWidth="1.5"
        />
        <path
          d="M74 96H92M108 96H126M74 118H92M108 118H126M74 140H92M108 140H126M74 162H92M108 162H126"
          stroke="#475569"
          strokeWidth="2"
          strokeLinecap="round"
        />

        {/* Center primary tower highlighted in Primary Blue */}
        <rect
          x="168"
          y="34"
          width="118"
          height="162"
          rx="4"
          fill="#0F172A"
          stroke="#2563EB"
          strokeWidth="2"
        />
        <path d="M196 34V22H258V34" stroke="#2563EB" strokeWidth="1.8" />
        <path
          d="M188 58H214M240 58H266M188 80H214M240 80H266M188 102H214M240 102H266M188 124H214M240 124H266M188 146H214M240 146H266"
          stroke="#60A5FA"
          strokeWidth="2.2"
          strokeLinecap="round"
        />
        <rect
          x="212"
          y="166"
          width="30"
          height="30"
          rx="2"
          stroke="#2563EB"
          strokeWidth="1.5"
          fill="#1E3A8A"
          fillOpacity="0.35"
        />

        {/* Right commercial wing */}
        <rect
          x="310"
          y="94"
          width="94"
          height="102"
          rx="3"
          fill="#0F172A"
          stroke="#334155"
          strokeWidth="1.5"
        />
        <path
          d="M328 116H386M328 136H386M328 156H386M328 176H360"
          stroke="#475569"
          strokeWidth="2"
          strokeLinecap="round"
        />

        {/* Governance indicator node */}
        <circle cx="286" cy="34" r="6" fill="#2563EB" />
        <circle cx="286" cy="34" r="11" stroke="#2563EB" strokeOpacity="0.35" strokeWidth="1.5" />
      </svg>

      <div className="mt-4 flex items-center justify-between border-t border-slate-800 pt-3 text-xs text-slate-400">
        <span>Approved Price Ledger</span>
        <span className="text-slate-600">|</span>
        <span>Role-Enforced CRM</span>
        <span className="text-slate-600">|</span>
        <span>Audited Access</span>
      </div>
    </div>
  )
}
