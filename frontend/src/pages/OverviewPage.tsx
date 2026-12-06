import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  Building2,
  CheckCircle2,
  Clock,
  Database,
  MailCheck,
  MapPin,
  Percent,
  ShieldCheck,
  UserCheck,
  Users,
  UserX,
} from 'lucide-react'
import { apiFetch } from '../lib/api'
import { formatIST } from '../lib/time'
import type { Building } from '../types/geofence'

interface HealthData {
  status: string
  app_name: string
  environment: string
  database_mode: string
  mongodb_atlas_configured: boolean
  email_provider: string
  server_time_ist: string
  counts: {
    buildings: number
    students: number
  }
}

interface DashboardSummary {
  total_registered_students: number
  total_eligible_students: number
  present_students: number
  absent_students: number
  pending_attendance: number
  failed_attempts: number
  excused_students: number
  flagged_attempts: number
  attendance_percentage: number
  active_sessions: number
  scope_session_count: number
  last_updated_utc: string
}

export function OverviewPage() {
  const [health, setHealth] = useState<HealthData | null>(null)
  const [summary, setSummary] = useState<DashboardSummary | null>(null)
  const [buildings, setBuildings] = useState<Building[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([
      apiFetch<HealthData>('/health'),
      apiFetch<DashboardSummary>('/dashboard/summary'),
      apiFetch<Building[]>('/geofences/buildings'),
    ])
      .then(([h, s, b]) => {
        setHealth(h)
        setSummary(s)
        setBuildings(b)
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Failed to load dashboard overview.')
      })
  }, [])

  const verifiedCount = buildings.filter(
    (b) => b.validation_status === 'Verified' || b.validation_status === 'Active'
  ).length

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">HOD Attendance Intelligence Overview</h2>
          <p className="text-xs text-slate-500">
            Live metrics computed from MongoDB records. Last updated:{' '}
            {summary ? formatIST(summary.last_updated_utc) : '—'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/live"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Activity className="h-3.5 w-3.5 text-emerald-600" />
            Live Monitor
          </Link>
          <Link
            to="/geofences"
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-700"
          >
            <MapPin className="h-3.5 w-3.5" />
            Campus Geofence Map
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {/* 8 Required HOD Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Total Registered Students</span>
            <Users className="h-4 w-4 text-slate-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {summary?.total_registered_students ?? '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">Imported institutional roster</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Total Eligible Students</span>
            <UserCheck className="h-4 w-4 text-blue-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {summary?.total_eligible_students ?? '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Across {summary?.scope_session_count ?? 0} scoped session(s)
          </p>
        </div>

        <div className="rounded-xl border border-emerald-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-emerald-700">
            <span>Present Students</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-emerald-700">
            {summary?.present_students ?? '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">Accepted geofenced check-ins</p>
        </div>

        <div className="rounded-xl border border-red-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-red-700">
            <span>Absent Students</span>
            <UserX className="h-4 w-4 text-red-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-red-700">
            {summary?.absent_students ?? '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">Closed sessions without accepted record</p>
        </div>

        <div className="rounded-xl border border-amber-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-amber-700">
            <span>Pending Attendance</span>
            <Clock className="h-4 w-4 text-amber-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-amber-700">
            {summary?.pending_attendance ?? '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">Open sessions or incomplete verification</p>
        </div>

        <div className="rounded-xl border border-red-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-red-700">
            <span>Flagged Attempts</span>
            <AlertTriangle className="h-4 w-4 text-red-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-red-700">
            {summary?.flagged_attempts ?? '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">Awaiting HOD Review Centre decision</p>
        </div>

        <div className="rounded-xl border border-blue-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-blue-700">
            <span>Attendance Percentage</span>
            <Percent className="h-4 w-4 text-blue-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-blue-700">
            {summary ? `${summary.attendance_percentage}%` : '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">(Present + Excused) / Eligible</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Active CRT Sessions</span>
            <Activity className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {summary?.active_sessions ?? '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">Currently open for student check-in</p>
        </div>
      </div>

      {/* Infrastructure & Readiness Row */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Campus Buildings</span>
            <Building2 className="h-4 w-4 text-blue-600" />
          </div>
          <p className="mt-2 text-xl font-bold text-slate-900">{health?.counts.buildings ?? '—'}</p>
          <p className="mt-1 text-xs text-slate-500">{verifiedCount} verified/active geofences</p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Database Mode</span>
            <Database className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-sm font-bold text-slate-900">
            {health?.mongodb_atlas_configured ? 'MongoDB Atlas' : 'Dev In-Memory Fallback'}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {health?.mongodb_atlas_configured
              ? 'Connected to Atlas'
              : 'Set MONGODB_URI in backend/.env for Atlas'}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
            <span>Student Email OTP</span>
            <MailCheck className="h-4 w-4 text-amber-600" />
          </div>
          <p className="mt-2 text-sm font-bold text-slate-900">
            {health?.email_provider === 'unconfigured' ? 'Adapter Unconfigured' : health?.email_provider || '—'}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Server IST: {formatIST(health?.server_time_ist)}
          </p>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-blue-600" />
          <h3 className="text-sm font-semibold text-slate-900">Safeguards &amp; Architectural Transparency</h3>
        </div>
        <ul className="text-xs text-slate-600 list-disc pl-5 space-y-1">
          <li>GPS coordinates are treated as a location signal, not conclusive proof of physical presence.</li>
          <li>Suspicious attempts are flagged for HOD Review Centre inspection—never auto-penalized.</li>
          <li>Biometric face/liveness verification requires institutional authorization and student consent.</li>
        </ul>
      </div>
    </div>
  )
}
