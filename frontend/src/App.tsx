import React from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/layout/AppShell'
import { StudentShell } from './components/layout/StudentShell'
import { AuthProvider, useAuth } from './context/AuthContext'
import { AnalyticsPage } from './pages/AnalyticsPage'
import { AuditLogsPage } from './pages/AuditLogsPage'
import { GeofencesPage } from './pages/GeofencesPage'
import { LiveAttendancePage } from './pages/LiveAttendancePage'
import { LoginPage } from './pages/LoginPage'
import { MissingStudentsPage } from './pages/MissingStudentsPage'
import { OverviewPage } from './pages/OverviewPage'
import { ReportsPage } from './pages/ReportsPage'
import { ReviewCentrePage } from './pages/ReviewCentrePage'
import { SessionsPage } from './pages/SessionsPage'
import { SettingsPage } from './pages/SettingsPage'
import {
  StudentHelpPage,
  StudentHistoryPage,
  StudentHomePage,
  StudentMarkAttendancePage,
  StudentProfilePage,
} from './pages/StudentPortalPages'
import { StudentsPage } from './pages/StudentsPage'
import { SuspiciousAttemptsPage } from './pages/SuspiciousAttemptsPage'

function ProtectedHodRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-sm text-slate-500">
        Verifying session...
      </div>
    )
  }
  if (!user) {
    return <Navigate to="/login" replace />
  }
  if (user.role === 'student') {
    return <Navigate to="/student" replace />
  }
  if (user.role !== 'hod' && user.role !== 'admin') {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 p-4 text-sm text-red-700">
        Access denied. The HOD dashboard is restricted to authorized HOD/Admin accounts.
      </div>
    )
  }
  return <>{children}</>
}

function ProtectedStudentRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-sm text-slate-500">
        Verifying session...
      </div>
    )
  }
  if (!user) {
    return <Navigate to="/login" replace />
  }
  if (user.role !== 'student') {
    return <Navigate to="/geofences" replace />
  }
  return <>{children}</>
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <ProtectedHodRoute>
                <AppShell />
              </ProtectedHodRoute>
            }
          >
            <Route index element={<Navigate to="/overview" replace />} />
            <Route path="overview" element={<OverviewPage />} />
            <Route path="geofences" element={<GeofencesPage />} />
            <Route path="live" element={<LiveAttendancePage />} />
            <Route path="sessions" element={<SessionsPage />} />
            <Route path="students" element={<StudentsPage />} />
            <Route path="missing" element={<MissingStudentsPage />} />
            <Route path="suspicious" element={<SuspiciousAttemptsPage />} />
            <Route path="review" element={<ReviewCentrePage />} />
            <Route path="analytics" element={<AnalyticsPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="audit-logs" element={<AuditLogsPage />} />
          </Route>
          <Route
            path="/student"
            element={
              <ProtectedStudentRoute>
                <StudentShell />
              </ProtectedStudentRoute>
            }
          >
            <Route index element={<StudentHomePage />} />
            <Route path="mark" element={<StudentMarkAttendancePage />} />
            <Route path="history" element={<StudentHistoryPage />} />
            <Route path="profile" element={<StudentProfilePage />} />
            <Route path="help" element={<StudentHelpPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}

export default App
