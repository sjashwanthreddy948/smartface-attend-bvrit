import { useCallback, useEffect, useState } from 'react'
import { BarChart3, Filter, TrendingUp } from 'lucide-react'
import { apiFetch } from '../lib/api'
import type { Building } from '../types/geofence'
import type { SessionItem } from '../types/attendance'

interface SeriesItem {
  label: string
  present: number
  total: number
  percentage: number
}

interface AnalyticsData {
  total_records: number
  daily: SeriesItem[]
  weekly: SeriesItem[]
  monthly: SeriesItem[]
  by_branch: SeriesItem[]
  by_year: SeriesItem[]
  by_section: SeriesItem[]
  by_building: SeriesItem[]
  by_session: Array<{
    session_id: string
    session_code: string
    session_title: string
    present: number
    total: number
    percentage: number
  }>
  low_attendance_students: Array<{
    roll_number: string
    student_name: string
    branch: string
    academic_year: string
    section: string
    present: number
    total: number
    percentage: number
  }>
  suspicious_trends: Array<{ label: string; count: number }>
}

function BarBreakdownCard({ title, items }: { title: string; items: SeriesItem[] }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
      <div className="flex items-center gap-2">
        <BarChart3 className="h-4 w-4 text-blue-600" />
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      </div>
      {items.length === 0 ? (
        <p className="text-xs text-slate-500">No attendance data for this breakdown.</p>
      ) : (
        <div className="space-y-2.5">
          {items.map((item) => (
            <div key={item.label} className="space-y-1 text-xs">
              <div className="flex justify-between font-medium text-slate-700">
                <span>{item.label}</span>
                <span>
                  {item.present}/{item.total} ({item.percentage}%)
                </span>
              </div>
              <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                <div
                  className="h-full rounded-full bg-blue-600 transition-all"
                  style={{ width: `${Math.min(100, item.percentage)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsData | null>(null)
  const [buildings, setBuildings] = useState<Building[]>([])
  const [sessions, setSessions] = useState<SessionItem[]>([])
  const [branch, setBranch] = useState('')
  const [year, setYear] = useState('')
  const [section, setSection] = useState('')
  const [buildingId, setBuildingId] = useState('')
  const [sessionId, setSessionId] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([apiFetch<Building[]>('/geofences/buildings'), apiFetch<SessionItem[]>('/sessions')])
      .then(([b, s]) => {
        setBuildings(b)
        setSessions(s)
      })
      .catch(() => {})
  }, [])

  const loadAnalytics = useCallback(async () => {
    try {
      const params = new URLSearchParams()
      if (branch) params.set('branch', branch)
      if (year) params.set('academic_year', year)
      if (section) params.set('section', section)
      if (buildingId) params.set('building_id', buildingId)
      if (sessionId) params.set('session_id', sessionId)
      if (startDate) params.set('start_date', startDate)
      if (endDate) params.set('end_date', endDate)
      const res = await apiFetch<AnalyticsData>(`/dashboard/analytics?${params.toString()}`)
      setData(res)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load analytics.')
    }
  }, [branch, year, section, buildingId, sessionId, startDate, endDate])

  useEffect(() => {
    loadAnalytics()
  }, [loadAnalytics])

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-bold text-slate-900">Attendance Analytics</h2>
        <p className="text-xs text-slate-500">
          Multi-dimensional attendance trends computed from real MongoDB attendance and verification records.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
          <Filter className="h-3.5 w-3.5" />
          Filters:
        </div>
        <input
          type="date"
          value={startDate}
          onChange={(e) => setStartDate(e.target.value)}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
        />
        <input
          type="date"
          value={endDate}
          onChange={(e) => setEndDate(e.target.value)}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
        />
        <input
          type="text"
          placeholder="Branch (AIML)"
          value={branch}
          onChange={(e) => setBranch(e.target.value)}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs w-28"
        />
        <input
          type="text"
          placeholder="Year (2)"
          value={year}
          onChange={(e) => setYear(e.target.value)}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs w-24"
        />
        <input
          type="text"
          placeholder="Section (A)"
          value={section}
          onChange={(e) => setSection(e.target.value)}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs w-24"
        />
        <select
          value={buildingId}
          onChange={(e) => setBuildingId(e.target.value)}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
        >
          <option value="">All Buildings</option>
          {buildings.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
            </option>
          ))}
        </select>
        <select
          value={sessionId}
          onChange={(e) => setSessionId(e.target.value)}
          className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
        >
          <option value="">All Sessions</option>
          {sessions.map((s) => (
            <option key={s.id} value={s.id}>
              {s.session_code}
            </option>
          ))}
        </select>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <BarBreakdownCard title="Daily Attendance" items={data?.daily ?? []} />
        <BarBreakdownCard title="Building-Wise Attendance" items={data?.by_building ?? []} />
        <BarBreakdownCard title="Branch-Wise Attendance" items={data?.by_branch ?? []} />
        <BarBreakdownCard title="Section-Wise Attendance" items={data?.by_section ?? []} />
        <BarBreakdownCard title="Weekly Attendance" items={data?.weekly ?? []} />
        <BarBreakdownCard title="Monthly Attendance" items={data?.monthly ?? []} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <div className="flex items-center gap-2">
            <TrendingUp className="h-4 w-4 text-amber-600" />
            <h3 className="text-sm font-semibold text-slate-900">Suspicious Attempt Trends</h3>
          </div>
          {!data || data.suspicious_trends.length === 0 ? (
            <p className="text-xs text-slate-500">No suspicious trends recorded in this range.</p>
          ) : (
            <div className="space-y-2 text-xs">
              {data.suspicious_trends.map((t) => (
                <div key={t.label} className="flex justify-between rounded border border-slate-100 px-3 py-2">
                  <span className="font-mono text-slate-700">{t.label}</span>
                  <span className="font-bold text-amber-700">{t.count} flagged</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">Low Attendance Students (&lt;75%)</h3>
          {!data || data.low_attendance_students.length === 0 ? (
            <p className="text-xs text-slate-500">No students currently below 75% in the filtered scope.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-xs">
                <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                  <tr>
                    <th className="px-2 py-1.5">Roll No</th>
                    <th className="px-2 py-1.5">Name</th>
                    <th className="px-2 py-1.5">Present/Total</th>
                    <th className="px-2 py-1.5">%</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.low_attendance_students.map((st) => (
                    <tr key={st.roll_number}>
                      <td className="px-2 py-1.5 font-mono font-semibold">{st.roll_number}</td>
                      <td className="px-2 py-1.5">{st.student_name}</td>
                      <td className="px-2 py-1.5">
                        {st.present}/{st.total}
                      </td>
                      <td className="px-2 py-1.5 font-bold text-red-700">{st.percentage}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

