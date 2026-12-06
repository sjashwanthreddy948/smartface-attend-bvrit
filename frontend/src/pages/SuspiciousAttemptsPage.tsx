import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, ExternalLink, ShieldAlert } from 'lucide-react'
import { apiFetch } from '../lib/api'
import { formatIST } from '../lib/time'

export interface SuspiciousEvent {
  id: string
  session_id: string
  session_code: string
  session_title: string
  student_id: string
  roll_number: string
  student_name: string
  building_id: string
  building_name: string
  lat: number
  lng: number
  accuracy_meters?: number | null
  verification_result: string
  device_reuse_indicator: boolean
  signals: string[]
  reason_summary: string
  risk_score: number
  risk_level: string
  review_status: string
  timestamp: string
}

export function SuspiciousAttemptsPage() {
  const [events, setEvents] = useState<SuspiciousEvent[]>([])
  const [riskFilter, setRiskFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [error, setError] = useState<string | null>(null)

  const loadEvents = useCallback(async () => {
    try {
      const params = new URLSearchParams()
      if (riskFilter) params.set('risk_level', riskFilter)
      if (statusFilter) params.set('review_status', statusFilter)
      const res = await apiFetch<SuspiciousEvent[]>(`/dashboard/suspicious-events?${params.toString()}`)
      setEvents(res)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load suspicious attempts.')
    }
  }, [riskFilter, statusFilter])

  useEffect(() => {
    loadEvents()
  }, [loadEvents])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Suspicious Attempts &amp; Proxy Analysis</h2>
          <p className="text-xs text-slate-500">
            Explainable multi-signal anomaly detection. Flagged events require HOD review before any disciplinary action.
          </p>
        </div>
        <Link
          to="/review"
          className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-700"
        >
          Open HOD Review Centre
          <ExternalLink className="h-3.5 w-3.5" />
        </Link>
      </div>

      <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900 flex items-start gap-2.5">
        <ShieldAlert className="h-4 w-4 text-amber-700 shrink-0 mt-0.5" />
        <div>
          <p className="font-semibold">Safeguard Notice</p>
          <p className="mt-0.5">
            A flagged attempt is not automatic proof of proxy attendance. Neither GPS, device fingerprint, nor a
            single face match alone proves physical presence or absence.
          </p>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        <select
          value={riskFilter}
          onChange={(e) => setRiskFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
        >
          <option value="">All Risk Levels</option>
          <option value="high">High Risk (≥60)</option>
          <option value="medium">Medium Risk (25–59)</option>
          <option value="low">Low Risk (&lt;25)</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs"
        >
          <option value="">All Review Statuses</option>
          <option value="Needs review">Needs review</option>
          <option value="High priority review">High priority review</option>
          <option value="Cleared">Cleared</option>
          <option value="Reviewed">Reviewed</option>
          <option value="Confirmed policy violation">Confirmed policy violation</option>
        </select>
      </div>

      <div className="space-y-3">
        {events.length === 0 ? (
          <div className="rounded-xl border border-slate-200 bg-white p-6 text-center text-xs text-slate-500">
            No suspicious attempts match the selected filters.
          </div>
        ) : (
          events.map((ev) => (
            <div key={ev.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <AlertTriangle
                    className={`h-4 w-4 ${
                      ev.risk_level === 'high' ? 'text-red-600' : 'text-amber-600'
                    }`}
                  />
                  <span className="font-mono text-xs font-bold text-slate-900">{ev.roll_number}</span>
                  <span className="text-xs font-semibold text-slate-800">{ev.student_name}</span>
                  <span className="text-xs text-slate-500">· {ev.session_code}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      ev.risk_level === 'high'
                        ? 'bg-red-50 text-red-700'
                        : ev.risk_level === 'medium'
                          ? 'bg-amber-50 text-amber-700'
                          : 'bg-slate-100 text-slate-700'
                    }`}
                  >
                    Risk Score: {ev.risk_score}
                  </span>
                  <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-[11px] font-semibold text-blue-700">
                    {ev.review_status}
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs text-slate-600">
                <div>
                  <span className="font-semibold text-slate-700">Building:</span> {ev.building_name}
                </div>
                <div>
                  <span className="font-semibold text-slate-700">Coordinates:</span> {ev.lat.toFixed(6)},{' '}
                  {ev.lng.toFixed(6)} ({ev.accuracy_meters ? `±${Math.round(ev.accuracy_meters)}m` : 'Accuracy N/A'})
                </div>
                <div>
                  <span className="font-semibold text-slate-700">Time (IST):</span> {formatIST(ev.timestamp)}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-1.5 pt-1">
                {ev.signals.map((sig, i) => (
                  <span key={i} className="rounded bg-slate-100 px-2 py-0.5 text-[11px] text-slate-700">
                    {sig}
                  </span>
                ))}
                {ev.device_reuse_indicator && (
                  <span className="rounded bg-red-100 px-2 py-0.5 text-[11px] font-semibold text-red-800">
                    Device Reuse Detected
                  </span>
                )}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  )
}

