import {
  BarChart3,
  Building2,
  ClipboardCheck,
  FolderKanban,
  HardHat,
  PhoneCall,
  Sparkles,
  Users,
} from 'lucide-react'
import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom'

import { Skeleton } from './components/ui/Primitives'
import { AuthProvider } from './context/AuthContext'
import { useAuth } from './context/useAuth'
import { DashboardLayout } from './layouts/DashboardLayout'
import { EmployeesPage } from './pages/EmployeesPage'
import { LoginPage } from './pages/LoginPage'
import { ModulePlaceholderPage } from './pages/ModulePlaceholderPage'
import { OverviewPage } from './pages/OverviewPage'
import { SettingsPage } from './pages/SettingsPage'

function SessionLoadingScreen() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F8FAFC] p-6">
      <div className="w-full max-w-md space-y-4 rounded-2xl border border-[#E2E8F0] bg-white p-8 shadow-xs">
        <Skeleton className="h-7 w-40" />
        <Skeleton className="h-4 w-64" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
      </div>
    </div>
  )
}

function ProtectedAdminRoute() {
  const { status, user } = useAuth()

  if (status === 'loading') {
    return <SessionLoadingScreen />
  }

  if (status !== 'authenticated' || !user || user.role !== 'ADMIN') {
    return <Navigate to="/login" replace />
  }

  return (
    <DashboardLayout>
      <Outlet />
    </DashboardLayout>
  )
}

function PublicLoginRoute() {
  const { status, user } = useAuth()

  if (status === 'loading') {
    return <SessionLoadingScreen />
  }

  if (status === 'authenticated' && user?.role === 'ADMIN') {
    return <Navigate to="/overview" replace />
  }

  return <LoginPage />
}

export function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<PublicLoginRoute />} />

          <Route element={<ProtectedAdminRoute />}>
            <Route path="/overview" element={<OverviewPage />} />
            <Route path="/employees" element={<EmployeesPage />} />
            <Route path="/settings" element={<SettingsPage />} />

            <Route
              path="/projects"
              element={
                <ModulePlaceholderPage
                  title="Projects"
                  phase="Phase 4"
                  summary="Manage builder projects, RERA registration references, and locations."
                  icon={<FolderKanban className="h-5 w-5" />}
                  capabilities={[
                    'Create and manage real estate projects per builder tenant',
                    'Track project timelines, towers, and assigned teams',
                  ]}
                />
              }
            />
            <Route
              path="/inventory"
              element={
                <ModulePlaceholderPage
                  title="Property Inventory"
                  phase="Phase 4"
                  summary="Tower, floor, flat availability, and official approved pricing ledger."
                  icon={<Building2 className="h-5 w-5" />}
                  capabilities={[
                    'Project -> Building -> Floor -> Flat inventory hierarchy',
                    'Immutable approved flat price versioning and status controls',
                  ]}
                />
              }
            />
            <Route
              path="/leads"
              element={
                <ModulePlaceholderPage
                  title="Customers and Leads"
                  phase="Phase 4"
                  summary="Centralized buyer CRM, Excel bulk imports, and salesperson assignment."
                  icon={<Users className="h-5 w-5" />}
                  capabilities={[
                    'Validated Excel lead import with duplicate phone detection',
                    'Lead assignment and audited reassignment across salespersons',
                  ]}
                />
              }
            />
            <Route
              path="/calls"
              element={
                <ModulePlaceholderPage
                  title="Calls and Recordings"
                  phase="Phase 5"
                  summary="Office-network-authorized business call history and encrypted recordings."
                  icon={<PhoneCall className="h-5 w-5" />}
                  capabilities={[
                    'Authorized office network verification policies',
                    'Immutable S3-backed business recording playback (no salesperson delete)',
                  ]}
                />
              }
            />
            <Route
              path="/ai-insights"
              element={
                <ModulePlaceholderPage
                  title="AI Insights"
                  phase="Phase 6"
                  summary="Hindi, Marathi, and English transcripts and human-reviewed price alerts."
                  icon={<Sparkles className="h-5 w-5" />}
                  capabilities={[
                    'Speaker-attributed multilingual transcripts and conversation summaries',
                    'Potential price mismatch alerts with mandatory Admin audio review',
                  ]}
                />
              }
            />
            <Route
              path="/construction"
              element={
                <ModulePlaceholderPage
                  title="Construction Progress"
                  phase="Phase 4"
                  summary="Tower and floor construction milestone tracking with progress media."
                  icon={<HardHat className="h-5 w-5" />}
                  capabilities={[
                    'Milestone completion percentages and dated progress logs',
                    'Site progress photographs stored in private S3 storage',
                  ]}
                />
              }
            />
            <Route
              path="/bookings"
              element={
                <ModulePlaceholderPage
                  title="Bookings"
                  phase="Phase 4"
                  summary="Deal submission review comparing quoted values against approved prices."
                  icon={<ClipboardCheck className="h-5 w-5" />}
                  capabilities={[
                    'Approve or reject salesperson booking requests with audit trail',
                    'Database-enforced concurrency lock preventing double-booked flats',
                  ]}
                />
              }
            />
            <Route
              path="/reports"
              element={
                <ModulePlaceholderPage
                  title="Reports"
                  phase="Phase 6"
                  summary="Employee performance, conversion metrics, and pricing compliance analytics."
                  icon={<BarChart3 className="h-5 w-5" />}
                  capabilities={[
                    'Salesperson follow-up adherence and conversion scorecards',
                    'Verified pricing deviation trend analysis',
                  ]}
                />
              }
            />
          </Route>

          <Route path="/" element={<Navigate to="/overview" replace />} />
          <Route path="*" element={<Navigate to="/overview" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}

export default App
