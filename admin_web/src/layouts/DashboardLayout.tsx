import { useCallback, useEffect, useState, type ReactNode } from 'react'
import {
  BarChart3,
  Bell,
  Building2,
  ChevronDown,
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
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { PageTransition } from '../components/ui/MotionPrimitives'
import { Badge } from '../components/ui/Primitives'
import { useAuth } from '../context/useAuth'
import { transcriptionApi } from '../lib/api'
import { formatDateTime } from '../lib/format'
import type { AdminNotificationItem } from '../types/api'

interface NavItem {
  label: string
  path: string
  icon: typeof LayoutDashboard
  badge?: string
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
  const [profileMenuOpen, setProfileMenuOpen] = useState(false)
  const [notifMenuOpen, setNotifMenuOpen] = useState(false)
  const [notifications, setNotifications] = useState<AdminNotificationItem[]>([])
  const [unreadCount, setUnreadCount] = useState(0)
  const [confirmLogoutOpen, setConfirmLogoutOpen] = useState(false)
  const [loggingOut, setLoggingOut] = useState(false)

  const refreshNotifications = useCallback(async () => {
    try {
      const res = await transcriptionApi.listNotifications({ limit: 15 })
      setNotifications(res.items)
      setUnreadCount(res.unread_count)
    } catch {
      // Non-blocking background notification fetch
    }
  }, [])

  useEffect(() => {
    let active = true
    transcriptionApi
      .listNotifications({ limit: 15 })
      .then((res) => {
        if (!active) return
        setNotifications(res.items)
        setUnreadCount(res.unread_count)
      })
      .catch(() => {
        // Non-blocking background notification fetch
      })
    const timer = window.setInterval(() => {
      void refreshNotifications()
    }, 30000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [refreshNotifications])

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
      setConfirmLogoutOpen(false)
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
              `group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#3B82F6] ${
                isActive
                  ? 'bg-gradient-to-r from-[#2563EB] to-[#3B82F6] text-white shadow-sm'
                  : 'text-slate-300 hover:bg-white/10 hover:text-white'
              } ${collapsed ? 'justify-center px-2' : ''}`
            }
          >
            <Icon className="h-4 w-4 shrink-0" strokeWidth={1.85} />
            {!collapsed && <span className="truncate flex-1">{item.label}</span>}
            {!collapsed && item.badge && (
              <span className="rounded-md bg-white/10 px-1.5 py-0.5 text-[10px] font-semibold text-blue-200">
                {item.badge}
              </span>
            )}
          </NavLink>
        )
      })}
    </nav>
  )

  return (
    <div className="min-h-screen flex bg-[#F8FAFC] text-[#0F172A]">
      {/* Desktop Collapsible Sidebar */}
      <aside
        className={`hidden lg:flex flex-col border-r border-slate-800/80 bg-gradient-to-b from-[#0B1F3A] to-[#0F172A] text-white transition-all duration-200 shrink-0 ${
          sidebarCollapsed ? 'w-20' : 'w-64'
        }`}
      >
        <div
          className={`flex h-16 items-center justify-between border-b border-white/10 ${
            sidebarCollapsed ? 'px-2.5 gap-1' : 'px-4'
          }`}
        >
          <BrandMark
            dark
            compact={sidebarCollapsed}
            variant="horizontal"
            imgClassName={
              sidebarCollapsed ? 'h-8 w-8' : 'h-9 w-auto max-w-[186px]'
            }
          />
          <button
            type="button"
            onClick={() => setSidebarCollapsed((prev) => !prev)}
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!sidebarCollapsed}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#3B82F6]"
          >
            {sidebarCollapsed ? (
              <ChevronRight className="h-4 w-4" strokeWidth={1.8} />
            ) : (
              <ChevronLeft className="h-4 w-4" strokeWidth={1.8} />
            )}
          </button>
        </div>

        {renderNavLinks(sidebarCollapsed)}

        <div className="border-t border-white/10 p-3">
          <button
            type="button"
            onClick={() => setConfirmLogoutOpen(true)}
            disabled={loggingOut}
            title={sidebarCollapsed ? 'Sign out' : undefined}
            className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-slate-300 transition-colors hover:bg-white/10 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#3B82F6] ${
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
            className="fixed inset-0 bg-[#0F172A]/60 backdrop-blur-xs"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative z-10 flex w-72 max-w-[85vw] flex-col bg-gradient-to-b from-[#0B1F3A] to-[#0F172A] text-white shadow-2xl">
            <div className="flex h-16 items-center justify-between border-b border-white/10 px-4">
              <BrandMark dark variant="horizontal" imgClassName="h-9 w-auto max-w-[196px]" />
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-white"
              >
                <X className="h-5 w-5" strokeWidth={1.8} />
              </button>
            </div>
            {renderNavLinks(false, () => setMobileMenuOpen(false))}
            <div className="border-t border-white/10 p-3">
              <button
                type="button"
                onClick={() => {
                  setMobileMenuOpen(false)
                  setConfirmLogoutOpen(true)
                }}
                disabled={loggingOut}
                className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-slate-300 hover:bg-white/10 hover:text-white"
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
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-[#E2E8F0] bg-white/90 px-4 backdrop-blur-md sm:px-6 lg:px-8">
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
              <div className="flex items-center gap-1.5 text-[11px] font-medium text-[#64748B]">
                <span>{user?.company.name}</span>
                <span>/</span>
                <span className="text-[#2563EB]">{currentNav.label}</span>
              </div>
              <h1 className="truncate text-base font-bold tracking-tight text-[#0F172A]">
                {currentNav.label}
              </h1>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Badge tone="primary" className="hidden sm:inline-flex">
              {user?.company.name}
            </Badge>

            {/* Admin AI Notification Bell */}
            <div className="relative">
              <button
                type="button"
                aria-label="AI Notifications"
                onClick={() => {
                  const next = !notifMenuOpen
                  setNotifMenuOpen(next)
                  if (next) void refreshNotifications()
                }}
                className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] text-[#0F172A] transition-colors hover:bg-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB]"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#EF4444] px-1 text-[10px] font-bold text-white">
                    {unreadCount > 99 ? '99+' : unreadCount}
                  </span>
                )}
              </button>

              {notifMenuOpen && (
                <>
                  <div
                    className="fixed inset-0 z-10"
                    onClick={() => setNotifMenuOpen(false)}
                  />
                  <div className="absolute right-0 z-20 mt-2 w-80 sm:w-96 rounded-xl border border-[#E2E8F0] bg-white shadow-elevated">
                    <div className="flex items-center justify-between border-b border-[#E2E8F0] px-3.5 py-2.5">
                      <span className="text-xs font-bold text-[#0F172A]">
                        AI Intelligence Alerts ({unreadCount} unread)
                      </span>
                      {unreadCount > 0 && (
                        <button
                          type="button"
                          onClick={() => {
                            void transcriptionApi
                              .markAllNotificationsRead()
                              .then(() => void refreshNotifications())
                          }}
                          className="text-[11px] font-semibold text-[#2563EB] hover:underline"
                        >
                          Mark all read
                        </button>
                      )}
                    </div>
                    <div className="max-h-80 divide-y divide-[#E2E8F0] overflow-y-auto">
                      {notifications.length === 0 ? (
                        <p className="p-4 text-center text-xs text-[#64748B]">
                          No AI notifications yet.
                        </p>
                      ) : (
                        notifications.map((n) => (
                          <button
                            key={n.id}
                            type="button"
                            onClick={() => {
                              setNotifMenuOpen(false)
                              if (!n.is_read) {
                                void transcriptionApi
                                  .markNotificationRead(n.id)
                                  .then(() => void refreshNotifications())
                              }
                              navigate(n.deep_link_path || '/ai-insights')
                            }}
                            className={`flex w-full flex-col gap-1 px-3.5 py-2.5 text-left transition-colors hover:bg-[#F8FAFC] ${
                              n.is_read ? 'opacity-75' : 'bg-blue-50/40'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="truncate text-xs font-semibold text-[#0F172A]">
                                {n.title}
                              </span>
                              <Badge
                                tone={
                                  n.severity === 'HIGH'
                                    ? 'error'
                                    : n.severity === 'MEDIUM'
                                      ? 'warning'
                                      : 'primary'
                                }
                              >
                                {n.severity}
                              </Badge>
                            </div>
                            <p className="line-clamp-2 text-[11px] text-[#475569]">
                              {n.message}
                            </p>
                            <span className="text-[10px] text-[#94A3B8]">
                              {formatDateTime(n.created_at)}
                            </span>
                          </button>
                        ))
                      )}
                    </div>
                  </div>
                </>
              )}
            </div>

            <div className="relative">
              <button
                type="button"
                onClick={() => setProfileMenuOpen((prev) => !prev)}
                className="flex items-center gap-2.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] px-3 py-1.5 text-left transition-colors hover:bg-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB]"
              >
                <div className="flex h-7 w-7 items-center justify-center rounded-full bg-gradient-to-br from-[#2563EB] to-[#0B1F3A] text-xs font-bold text-white">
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
                <ChevronDown className="h-3.5 w-3.5 text-[#64748B]" />
              </button>

              {profileMenuOpen && (
                <>
                  <div
                    className="fixed inset-0 z-10"
                    onClick={() => setProfileMenuOpen(false)}
                  />
                  <div className="absolute right-0 z-20 mt-2 w-52 rounded-xl border border-[#E2E8F0] bg-white p-1.5 shadow-elevated">
                    <button
                      type="button"
                      onClick={() => {
                        setProfileMenuOpen(false)
                        navigate('/settings')
                      }}
                      className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-[#0F172A] hover:bg-[#F8FAFC]"
                    >
                      <Settings className="h-3.5 w-3.5 text-[#64748B]" />
                      Account Settings
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setProfileMenuOpen(false)
                        navigate('/calling-settings')
                      }}
                      className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-[#0F172A] hover:bg-[#F8FAFC]"
                    >
                      <ShieldCheck className="h-3.5 w-3.5 text-[#64748B]" />
                      Calling &amp; Office Networks
                    </button>
                    <div className="my-1 h-px bg-[#E2E8F0]" />
                    <button
                      type="button"
                      onClick={() => {
                        setProfileMenuOpen(false)
                        setConfirmLogoutOpen(true)
                      }}
                      className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold text-[#EF4444] hover:bg-red-50"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      Sign out
                    </button>
                  </div>
                </>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          <PageTransition key={location.pathname}>{children}</PageTransition>
        </main>
      </div>

      <ConfirmDialog
        open={confirmLogoutOpen}
        title="Sign out of BuildGuard AI?"
        description="Your current administrator browser session will end immediately."
        confirmLabel="Sign out"
        tone="danger"
        isLoading={loggingOut}
        onClose={() => setConfirmLogoutOpen(false)}
        onConfirm={handleLogout}
      />
    </div>
  )
}
