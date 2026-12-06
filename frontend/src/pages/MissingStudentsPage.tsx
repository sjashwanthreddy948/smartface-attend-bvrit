import { useCallback, useEffect, useState } from 'react'
import { Download, Filter, UserMinus } from 'lucide-react'
import { apiDownload, apiFetch } from '../lib/api'
import { formatIST } from '../lib/time'
import type { SessionItem } from '../types/attendance'

interface MissingRow {
  session_id: string
  session_code: string
  session_title: string
  session_status: string
  student_id: string
  roll_number: string
  full_name: string
  branch: string
  academic_year: string
  section: string
  attendance_status: string
  last_attempt_time?: string | null
  failure_reason?: string | null
}

interface MissingData {
  rows: MissingRow[]
  repeated_absences: Array<{
    student_id: string
    roll_number: string
    full_name: string
    branch: string
    academic_year: string
    section: string
    missed_count: number
  }>
  summary: {
    total_missing_or_pending: number
    absent: number
    pending: number
    failed: number
    repeated_absence_students: number
  }
  include_provisional: boolean
}

export function MissingStudentsPage() {
  const [sessions, setSessions] = useState<SessionItem[]>([])
  const [sessionId, setSessionId] = useState('')
  const [branch, setBranch] = useState('')
  const [includeProvisional, setIncludeProvisional] = useState(false)
  const [data, setData] = useState<MissingData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiFetch<SessionItem[]>('/sessions')
      .then(setSessions)
      .catch(() => {})
  }, [])

  const loadMissing = useCallback(async () => {
    try {
      const params = new URLSearchParams()
      if (sessionId) params.set('session_id', sessionId)
      if (branch) params.set('branch', branch)
      if (includeProvisional) params.set('include_provisional', 'true')
      const res = await apiFetch<MissingData>(`/dashboard/missing-students?${params.toString()}`)
      setData(res)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to compute missing students.')
    }
  }, [sessionId, branch, includeProvisional])

  useEffect(() => {
    loadMissing()
  }, [loadMissing])

  const handleExport = async (fmt: 'csv' | 'xlsx') => {
    const params = new URLSearchParams({ report_type: 'missing', format: fmt })
    if (sessionId) params.set('session_id', sessionId)
    if (branch) params.set('branch', branch)
    await apiDownload(`/dashboard/reports/export?${params.toString()}`, `bvrit_missing_students.${fmt}`)
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Missing Student Intelligence</h2>
          <p className="text-xs text-slate-500">
            Automatically compares eligible student rosters against accepted attendance records.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => handleExport('csv')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </button>
          <button
            onClick={() => handleExport('xlsx')}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-700"
          >
            <Download className="h-3.5 w-3.5" />
            Export Excel
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm flex flex-wrap items-center gap-4">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
          <Filter className="h-3.5 w-3.5" />
          Filters:
        </div>
        <select
          value={sessionId}
          onChange={(e) => setSessionId(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
        >
          <option value="">All Sessions</option>
          {sessions.map((s) => (
            <option key={s.id} value={s.id}>
              {s.session_code} — {s.title} ({s.status})
            </option>
          ))}
        </select>
        <input
          type="text"
          placeholder="Branch (e.g. AIML)"
          value={branch}
          onChange={(e) => setBranch(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs w-40"
        />
        <label className="flex items-center gap-2 text-xs text-slate-700">
          <input
            type="checkbox"
            checked={includeProvisional}
            onChange={(e) => setIncludeProvisional(e.target.checked)}
          />
          Provisional Absent View (for active sessions)
        </label>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs text-slate-500">Total Unresolved</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">
            {data?.summary.total_missing_or_pending ?? 0}
          </p>
        </div>
        <div className="rounded-xl border border-red-200 bg-white p-4 shadow-sm">
          <p className="text-xs text-red-700">Absent (Closed)</p>
          <p className="mt-1 text-2xl font-bold text-red-700">{data?.summary.absent ?? 0}</p>
        </div>
        <div className="rounded-xl border border-amber-200 bg-white p-4 shadow-sm">
          <p className="text-xs text-amber-700">Pending (Open / Review)</p>
          <p className="mt-1 text-2xl font-bold text-amber-700">{data?.summary.pending ?? 0}</p>
        </div>
        <div className="rounded-xl border border-red-200 bg-white p-4 shadow-sm">
          <p className="text-xs text-red-700">Repeated Absences (≥2)</p>
          <p className="mt-1 text-2xl font-bold text-red-700">
            {data?.summary.repeated_absence_students ?? 0}
          </p>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <div className="flex items-center gap-2">
          <UserMinus className="h-4 w-4 text-red-600" />
          <h3 className="text-sm font-semibold text-slate-900">Missing / Unresolved Roster</h3>
        </div>
        {!data || data.rows.length === 0 ? (
          <p className="text-xs text-slate-500">
            No missing or pending students found for the selected filters.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                <tr>
                  <th className="px-3 py-2">Roll No</th>
                  <th className="px-3 py-2">Name</th>
                  <th className="px-3 py-2">Branch / Year / Sec</th>
                  <th className="px-3 py-2">Session</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Last Attempt (IST)</th>
                  <th className="px-3 py-2">Failure Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.rows.map((r, idx) => (
                  <tr key={`${r.session_id}-${r.student_id}-${idx}`}>
                    <td className="px-3 py-2 font-mono font-semibold text-slate-900">{r.roll_number}</td>
                    <td className="px-3 py-2 text-slate-800">{r.full_name}</td>
                    <td className="px-3 py-2 text-slate-600">
                      {r.branch} · Y{r.academic_year} · {r.section}
                    </td>
                    <td className="px-3 py-2 text-slate-600">{r.session_code}</td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded-full px-2 py-0.5 font-semibold ${
                          r.attendance_status === 'Pending'
                            ? 'bg-amber-50 text-amber-700'
                            : 'bg-red-50 text-red-700'
                        }`}
                      >
                        {r.attendance_status}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-slate-500">
                      {r.last_attempt_time ? formatIST(r.last_attempt_time) : 'No attempt'}
                    </td>
                    <td className="px-3 py-2 text-slate-500">{r.failure_reason || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {data && data.repeated_absences.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">Repeated Absence Analysis</h3>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                <tr>
                  <th className="px-3 py-2">Roll No</th>
                  <th className="px-3 py-2">Name</th>
                  <th className="px-3 py-2">Branch / Year / Sec</th>
                  <th className="px-3 py-2">Missed Sessions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.repeated_absences.map((s) => (
                  <tr key={s.student_id}>
                    <td className="px-3 py-2 font-mono font-semibold text-slate-900">{s.roll_number}</td>
                    <td className="px-3 py-2 text-slate-800">{s.full_name}</td>
                    <td className="px-3 py-2 text-slate-600">
                      {s.branch} · Y{s.academic_year} · {s.section}
                    </td>
                    <td className="px-3 py-2 font-bold text-red-700">{s.missed_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

