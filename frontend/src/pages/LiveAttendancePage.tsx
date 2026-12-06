import { useCallback, useEffect, useState } from 'react'
import { Activity, Building2, CheckCircle2, Clock, RefreshCw, Wifi, WifiOff, XCircle } from 'lucide-react'
import { apiFetch, getWebSocketUrl } from '../lib/api'
import { formatIST } from '../lib/time'

interface LiveEvent {
  id: string
  session_code: string
  session_title: string
  roll_number: string
  student_name: string
  building_name: string
  status: string
  risk_score: number
  signals: string[]
  timestamp: string
}

interface LiveMonitorData {
  active_sessions: Array<{
    id: string
    session_code: string
    title: string
    branch: string
    academic_year: string
    sections: string[]
    building_name: string
    seminar_hall_name?: string | null
    start_time: string
    end_time: string
  }>
  counts: {
    accepted: number
    pending: number
    failed: number
  }
  building_wise: Array<{
    building_id: string
    building_name: string
    active_sessions: number
    present: number
    pending: number
    failed: number
  }>
  recent_events: LiveEvent[]
  last_updated_utc: string
}

export function LiveAttendancePage() {
  const [data, setData] = useState<LiveMonitorData | null>(null)
  const [wsConnected, setWsConnected] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadSnapshot = useCallback(async () => {
    try {
      const res = await apiFetch<LiveMonitorData>('/dashboard/live')
      setData(res)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load live monitor.')
    }
  }, [])

  useEffect(() => {
    loadSnapshot()
    let ws: WebSocket | null = null
    let closed = false

    try {
      ws = new WebSocket(getWebSocketUrl('/ws/live-attendance'))
      ws.onopen = () => setWsConnected(true)
      ws.onclose = () => {
        if (!closed) setWsConnected(false)
      }
      ws.onerror = () => {
        if (!closed) setWsConnected(false)
      }
      ws.onmessage = () => {
        loadSnapshot()
      }
    } catch {
      setWsConnected(false)
    }

    return () => {
      closed = true
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.close()
      }
    }
  }, [loadSnapshot])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Live Attendance Monitor</h2>
          <p className="text-xs text-slate-500">
            Real-time stream of active CRT sessions and verification outcomes. Last update:{' '}
            {data ? formatIST(data.last_updated_utc) : '—'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
              wsConnected ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'
            }`}
          >
            {wsConnected ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
            {wsConnected ? 'WebSocket Live' : 'Polling / Reconnecting'}
          </span>
          <button
            onClick={loadSnapshot}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="rounded-xl border border-emerald-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-emerald-700">
            <span>Live Accepted Attendance</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-emerald-700">{data?.counts.accepted ?? 0}</p>
        </div>
        <div className="rounded-xl border border-amber-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-amber-700">
            <span>Pending Verification / Review</span>
            <Clock className="h-4 w-4 text-amber-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-amber-700">{data?.counts.pending ?? 0}</p>
        </div>
        <div className="rounded-xl border border-red-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-red-700">
            <span>Failed Verification</span>
            <XCircle className="h-4 w-4 text-red-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-red-700">{data?.counts.failed ?? 0}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-blue-600" />
            <h3 className="text-sm font-semibold text-slate-900">Active CRT Sessions</h3>
          </div>
          {!data || data.active_sessions.length === 0 ? (
            <p className="text-xs text-slate-500">No CRT sessions are currently active.</p>
          ) : (
            <div className="space-y-2">
              {data.active_sessions.map((s) => (
                <div key={s.id} className="rounded-lg border border-slate-200 p-3 text-xs">
                  <div className="flex items-center justify-between font-semibold text-slate-900">
                    <span>{s.title}</span>
                    <span className="rounded bg-emerald-50 px-2 py-0.5 text-[11px] text-emerald-700">
                      {s.session_code}
                    </span>
                  </div>
                  <p className="mt-1 text-slate-500">
                    {s.branch} · Year {s.academic_year}
                    {s.sections.length > 0 ? ` · Sec ${s.sections.join(', ')}` : ''} · {s.building_name}
                    {s.seminar_hall_name ? ` (${s.seminar_hall_name})` : ''}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <div className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-blue-600" />
            <h3 className="text-sm font-semibold text-slate-900">Building-Wise Live Breakdown</h3>
          </div>
          {!data || data.building_wise.length === 0 ? (
            <p className="text-xs text-slate-500">No active building sessions to display.</p>
          ) : (
            <div className="space-y-2">
              {data.building_wise.map((b) => (
                <div key={b.building_id} className="flex items-center justify-between rounded-lg border border-slate-200 p-3 text-xs">
                  <div>
                    <p className="font-semibold text-slate-900">{b.building_name}</p>
                    <p className="text-slate-500">{b.active_sessions} active session(s)</p>
                  </div>
                  <div className="flex gap-3 font-semibold">
                    <span className="text-emerald-700">Present: {b.present}</span>
                    <span className="text-amber-700">Pending: {b.pending}</span>
                    <span className="text-red-700">Failed: {b.failed}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <h3 className="text-sm font-semibold text-slate-900">Recent Attendance Events</h3>
        {!data || data.recent_events.length === 0 ? (
          <p className="text-xs text-slate-500">No attendance events recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                <tr>
                  <th className="px-3 py-2">Time (IST)</th>
                  <th className="px-3 py-2">Roll No</th>
                  <th className="px-3 py-2">Student</th>
                  <th className="px-3 py-2">Session</th>
                  <th className="px-3 py-2">Building</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Signals</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.recent_events.map((ev) => (
                  <tr key={ev.id}>
                    <td className="px-3 py-2 text-slate-500">{formatIST(ev.timestamp)}</td>
                    <td className="px-3 py-2 font-mono font-semibold text-slate-900">{ev.roll_number}</td>
                    <td className="px-3 py-2 text-slate-800">{ev.student_name}</td>
                    <td className="px-3 py-2 text-slate-600">{ev.session_code}</td>
                    <td className="px-3 py-2 text-slate-600">{ev.building_name}</td>
                    <td className="px-3 py-2">
                      <span
                        className={`rounded-full px-2 py-0.5 font-semibold ${
                          ev.status === 'Present'
                            ? 'bg-emerald-50 text-emerald-700'
                            : ev.status === 'Pending'
                              ? 'bg-amber-50 text-amber-700'
                              : 'bg-red-50 text-red-700'
                        }`}
                      >
                        {ev.status}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-slate-500">
                      {ev.signals.length > 0 ? ev.signals.join('; ') : 'Clean'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}

