import { useState, type ReactNode } from 'react'
import {
  BarChart3,
  Building2,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  FolderKanban,
  HardHat,
  LayoutDashboard,
  LogOut,
  Menu,
  PhoneCall,
  Settings,
  ShieldCheck,
  Sparkles,
  UserCheck,
  Users,
  X,
} from 'lucide-react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'

import { BrandMark } from '../components/BrandMark'
import { Badge } from '../components/ui/Primitives'
import { useAuth } from '../context/useAuth'

interface NavItem {
  label: string
  path: string
  icon: typeof LayoutDashboard
}

const ADMIN_NAV_ITEMS: NavItem[] = [
  { label: 'Overview', path: '/overview', icon: LayoutDashboard },
  { label: 'Projects', path: '/projects', icon: FolderKanban },
  { label: 'Property Inventory', path: '/inventory', icon: Building2 },
  { label: 'Customers and Leads', path: '/leads', icon: Users },
  { label: 'Employees', path: '/employees', icon: UserCheck },
  { label: 'Calls and Recordings', path: '/calls', icon: PhoneCall },
  { label: 'Calling Settings', path: '/calling-settings', icon: ShieldCheck },
  { label: 'AI Insights', path: '/ai-insights', icon: Sparkles },
  { label: 'Construction Progress', path: '/construction', icon: HardHat },
  { label: 'Bookings', path: '/bookings', icon: ClipboardCheck },
  { label: 'Reports', path: '/reports', icon: BarChart3 },
  { label: 'Settings', path: '/settings', icon: Settings },
]

export function DashboardLayout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [loggingOut, setLoggingOut] = useState(false)

  const currentNav =
    ADMIN_NAV_ITEMS.find((item) => location.pathname.startsWith(item.path)) ||
    ADMIN_NAV_ITEMS[0]

  async function handleLogout() {
    setLoggingOut(true)
    try {
      await logout()
      navigate('/login', { replace: true })
    } finally {
      setLoggingOut(false)
    }
  }

  const renderNavLinks = (collapsed: boolean, onNavigate?: () => void) => (
    <nav aria-label="Primary Navigation" className="flex-1 space-y-1 px-3 py-4 overflow-y-auto">
      {ADMIN_NAV_ITEMS.map((item) => {
        const Icon = item.icon
        return (
          <NavLink
            key={item.path}
            to={item.path}
            onClick={onNavigate}
            title={collapsed ? item.label : undefined}
            className={({ isActive }) =>
              `group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB] ${
                isActive
                  ? 'bg-[#2563EB] text-white shadow-2xs'
                  : 'text-slate-300 hover:bg-slate-800/80 hover:text-white'
              } ${collapsed ? 'justify-center px-2' : ''}`
            }
          >
            <Icon className="h-4 w-4 shrink-0" strokeWidth={1.8} />
            {!collapsed && <span className="truncate">{item.label}</span>}
          </NavLink>
        )
      })}
    </nav>
  )

  return (
    <div className="min-h-screen flex bg-[#F8FAFC] text-[#0F172A]">
      {/* Desktop Collapsible Sidebar */}
      <aside
        className={`hidden lg:flex flex-col border-r border-slate-800 bg-[#0F172A] text-white transition-all duration-200 shrink-0 ${
          sidebarCollapsed ? 'w-20' : 'w-64'
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
          <BrandMark dark compact={sidebarCollapsed} />
          <button
            type="button"
            onClick={() => setSidebarCollapsed((prev) => !prev)}
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!sidebarCollapsed}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB]"
          >
            {sidebarCollapsed ? (
              <ChevronRight className="h-4 w-4" strokeWidth={1.8} />
            ) : (
              <ChevronLeft className="h-4 w-4" strokeWidth={1.8} />
            )}
          </button>
        </div>

        {renderNavLinks(sidebarCollapsed)}

        <div className="border-t border-slate-800 p-3">
          <button
            type="button"
            onClick={handleLogout}
            disabled={loggingOut}
            title={sidebarCollapsed ? 'Sign out' : undefined}
            className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-slate-300 transition-colors hover:bg-slate-800 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB] ${
              sidebarCollapsed ? 'justify-center px-2' : ''
            }`}
          >
            <LogOut className="h-4 w-4 shrink-0" strokeWidth={1.8} />
            {!sidebarCollapsed && <span>{loggingOut ? 'Signing out...' : 'Sign out'}</span>}
          </button>
        </div>
      </aside>

      {/* Mobile Navigation Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#0F172A]/60"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative z-10 flex w-72 max-w-[85vw] flex-col bg-[#0F172A] text-white shadow-2xl">
            <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
              <BrandMark dark />
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-5 w-5" strokeWidth={1.8} />
              </button>
            </div>
            {renderNavLinks(false, () => setMobileMenuOpen(false))}
            <div className="border-t border-slate-800 p-3">
              <button
                type="button"
                onClick={handleLogout}
                disabled={loggingOut}
                className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-slate-300 hover:bg-slate-800 hover:text-white"
              >
                <LogOut className="h-4 w-4 shrink-0" strokeWidth={1.8} />
                <span>{loggingOut ? 'Signing out...' : 'Sign out'}</span>
              </button>
            </div>
          </aside>
        </div>
      )}

      {/* Main Content Shell */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-[#E2E8F0] bg-white px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-lg border border-[#E2E8F0] p-2 text-[#0F172A] hover:bg-[#F8FAFC] lg:hidden"
            >
              <Menu className="h-4 w-4" strokeWidth={1.8} />
            </button>
            <div className="min-w-0">
              <h1 className="truncate text-base font-semibold text-[#0F172A]">
                {currentNav.label}
              </h1>
              <p className="hidden sm:block truncate text-xs text-[#64748B]">
                {user?.company.name} — Admin Workspace
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Badge tone="primary" className="hidden sm:inline-flex">
              {user?.company.name}
            </Badge>

            <div className="flex items-center gap-2.5 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5">
              <div className="flex h-7 w-7 items-center justify-center rounded-full bg-[#0F172A] text-xs font-semibold text-white">
                {(user?.profile?.full_name || user?.email || 'A')
                  .slice(0, 1)
                  .toUpperCase()}
              </div>
              <div className="hidden md:block leading-tight">
                <p className="text-xs font-semibold text-[#0F172A]">
                  {user?.profile?.full_name || user?.email}
                </p>
                <p className="text-[11px] text-[#64748B]">
                  {user?.role} · {user?.email}
                </p>
              </div>
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  )
}
