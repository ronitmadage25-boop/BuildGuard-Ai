import { PhoneCall, Sparkles } from 'lucide-react'
import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom'

import { Skeleton } from './components/ui/Primitives'
import { AuthProvider } from './context/AuthContext'
import { useAuth } from './context/useAuth'
import { DashboardLayout } from './layouts/DashboardLayout'
import { ActivateAccountPage } from './pages/ActivateAccountPage'
import { BookingsPage } from './pages/BookingsPage'
import { ConstructionPage } from './pages/ConstructionPage'
import { EmployeesPage } from './pages/EmployeesPage'
import { InventoryPage } from './pages/InventoryPage'
import { LeadsPage } from './pages/LeadsPage'
import { LoginPage } from './pages/LoginPage'
import { ModulePlaceholderPage } from './pages/ModulePlaceholderPage'
import { OverviewPage } from './pages/OverviewPage'
import { ProjectDetailPage } from './pages/ProjectDetailPage'
import { ProjectsPage } from './pages/ProjectsPage'
import { ReportsPage } from './pages/ReportsPage'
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
          <Route path="/activate" element={<ActivateAccountPage />} />

          <Route element={<ProtectedAdminRoute />}>
            <Route path="/overview" element={<OverviewPage />} />
            <Route path="/employees" element={<EmployeesPage />} />
            <Route path="/settings" element={<SettingsPage />} />

            <Route path="/projects" element={<ProjectsPage />} />
            <Route path="/projects/:projectId" element={<ProjectDetailPage />} />
            <Route path="/inventory" element={<InventoryPage />} />
            <Route path="/leads" element={<LeadsPage />} />
            <Route path="/customers" element={<LeadsPage />} />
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
            <Route path="/construction" element={<ConstructionPage />} />
            <Route path="/bookings" element={<BookingsPage />} />
            <Route path="/reports" element={<ReportsPage />} />
          </Route>

          <Route path="/" element={<Navigate to="/overview" replace />} />
          <Route path="*" element={<Navigate to="/overview" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}

export default App
