import { MotionConfig } from 'motion/react'
import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom'

import { BrandMark } from './components/BrandMark'
import { Skeleton } from './components/ui/Primitives'
import { BRAND_CONFIG } from './config/branding'
import { AuthProvider } from './context/AuthContext'
import { useAuth } from './context/useAuth'
import { DashboardLayout } from './layouts/DashboardLayout'
import { ActivateAccountPage } from './pages/ActivateAccountPage'
import { AiInsightsPage } from './pages/AiInsightsPage'
import { BookingsPage } from './pages/BookingsPage'
import { CallingSettingsPage } from './pages/CallingSettingsPage'
import { CallsPage } from './pages/CallsPage'
import { ConstructionPage } from './pages/ConstructionPage'
import { EmployeesPage } from './pages/EmployeesPage'
import { InventoryPage } from './pages/InventoryPage'
import { LeadsPage } from './pages/LeadsPage'
import { LoginPage } from './pages/LoginPage'
import { OverviewPage } from './pages/OverviewPage'
import { ProjectDetailPage } from './pages/ProjectDetailPage'
import { ProjectsPage } from './pages/ProjectsPage'
import { ReportsPage } from './pages/ReportsPage'
import { SettingsPage } from './pages/SettingsPage'

function SessionLoadingScreen() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F8FAFC] p-6">
      <div className="w-full max-w-md space-y-5 rounded-2xl border border-[#E2E8F0] bg-white p-8 shadow-xs">
        <div className="flex items-center justify-between border-b border-[#E2E8F0] pb-4">
          <BrandMark variant="horizontal" imgClassName="h-9 w-auto max-w-[200px]" />
          <span className="text-[11px] font-medium text-[#64748B]">
            Verifying session...
          </span>
        </div>
        <p className="text-xs text-[#64748B]">{BRAND_CONFIG.tagline}</p>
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
    <MotionConfig reducedMotion="user">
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
            <Route path="/calls" element={<CallsPage />} />
            <Route path="/calling-settings" element={<CallingSettingsPage />} />
            <Route path="/ai-insights" element={<AiInsightsPage />} />
            <Route path="/construction" element={<ConstructionPage />} />
            <Route path="/bookings" element={<BookingsPage />} />
            <Route path="/reports" element={<ReportsPage />} />
          </Route>

          <Route path="/" element={<Navigate to="/overview" replace />} />
          <Route path="*" element={<Navigate to="/overview" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
    </MotionConfig>
  )
}

export default App
