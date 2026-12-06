import { useCallback, useEffect, useState } from 'react'
import { CheckCircle2, ClipboardCheck, History, ShieldCheck, XCircle } from 'lucide-react'
import { apiFetch } from '../lib/api'
import { formatIST } from '../lib/time'
import type { SuspiciousEvent } from './SuspiciousAttemptsPage'

interface ReviewDecision {
  id: string
  reviewer_email: string
  previous_status: string
  new_status: string
  action_type: string
  reason: string
  comments?: string | null
  created_at: string
}

interface CorrectionReq {
  id: string
  roll_number: string
  session_code?: string | null
  reason: string
  status: string
  reviewer_comments?: string | null
  created_at: string
}

export function ReviewCentrePage() {
  const [tab, setTab] = useState<'cases' | 'corrections'>('cases')
  const [events, setEvents] = useState<SuspiciousEvent[]>([])
  const [selected, setSelected] = useState<SuspiciousEvent | null>(null)
  const [history, setHistory] = useState<ReviewDecision[]>([])
  const [corrections, setCorrections] = useState<CorrectionReq[]>([])
  const [riskFilter, setRiskFilter] = useState('')
  const [reason, setReason] = useState('')
  const [comments, setComments] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadData = useCallback(async () => {
    try {
      const params = new URLSearchParams()
      if (riskFilter) params.set('risk_level', riskFilter)
      const [evRes, corrRes] = await Promise.all([
        apiFetch<SuspiciousEvent[]>(`/dashboard/suspicious-events?${params.toString()}`),
        apiFetch<CorrectionReq[]>('/dashboard/correction-requests'),
      ])
      setEvents(evRes)
      setCorrections(corrRes)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load review centre.')
    }
  }, [riskFilter])

  useEffect(() => {
    loadData()
  }, [loadData])

  const selectEvent = async (ev: SuspiciousEvent) => {
    setSelected(ev)
    setReason('')
    setComments('')
    try {
      const hist = await apiFetch<ReviewDecision[]>(`/dashboard/suspicious-events/${ev.id}/history`)
      setHistory(hist)
    } catch {
      setHistory([])
    }
  }

  const submitDecision = async (
    newStatus: string,
    actionType:
      | 'clear_false_positive'
      | 'request_reverification'
      | 'confirm_policy_violation'
      | 'approve_attendance'
      | 'mark_excused'
  ) => {
    if (!selected || reason.trim().length < 3) {
      setError('Please enter a brief review reason (at least 3 characters).')
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      await apiFetch(`/dashboard/suspicious-events/${selected.id}/review`, {
        method: 'POST',
        body: JSON.stringify({
          new_status: newStatus,
          action_type: actionType,
          reason: reason.trim(),
          comments: comments.trim() || null,
        }),
      })
      await loadData()
      const hist = await apiFetch<ReviewDecision[]>(`/dashboard/suspicious-events/${selected.id}/history`)
      setHistory(hist)
      setSelected((prev) => (prev ? { ...prev, review_status: newStatus } : null))
      setReason('')
      setComments('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save review decision.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleCorrectionDecision = async (id: string, decision: 'Approved' | 'Rejected') => {
    try {
      await apiFetch(`/dashboard/correction-requests/${id}/review`, {
        method: 'POST',
        body: JSON.stringify({ decision }),
      })
      await loadData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update correction request.')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">HOD Review Centre</h2>
          <p className="text-xs text-slate-500">
            Auditable case-by-case review for flagged attendance attempts and student correction requests.
          </p>
        </div>
        <div className="flex rounded-lg border border-slate-300 bg-white p-0.5 text-xs font-semibold">
          <button
            onClick={() => setTab('cases')}
            className={`rounded-md px-3 py-1.5 ${tab === 'cases' ? 'bg-blue-600 text-white' : 'text-slate-600'}`}
          >
            Flagged Cases ({events.length})
          </button>
          <button
            onClick={() => setTab('corrections')}
            className={`rounded-md px-3 py-1.5 ${
              tab === 'corrections' ? 'bg-blue-600 text-white' : 'text-slate-600'
            }`}
          >
            Correction Requests ({corrections.length})
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      {tab === 'cases' ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-5 space-y-3">
            <select
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
            >
              <option value="">Filter by Risk Level (All)</option>
              <option value="high">High Risk</option>
              <option value="medium">Medium Risk</option>
              <option value="low">Low Risk</option>
            </select>

            <div className="space-y-2 max-h-[600px] overflow-y-auto">
              {events.length === 0 ? (
                <div className="rounded-xl border border-slate-200 bg-white p-5 text-xs text-slate-500">
                  No flagged cases found.
                </div>
              ) : (
                events.map((ev) => (
                  <button
                    key={ev.id}
                    onClick={() => selectEvent(ev)}
                    className={`w-full text-left rounded-xl border p-3.5 transition ${
                      selected?.id === ev.id
                        ? 'border-blue-600 bg-blue-50/40'
                        : 'border-slate-200 bg-white hover:bg-slate-50'
                    }`}
                  >
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-mono font-bold text-slate-900">{ev.roll_number}</span>
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                        Risk {ev.risk_score}
                      </span>
                    </div>
                    <p className="mt-1 text-xs font-medium text-slate-800">{ev.student_name}</p>
                    <p className="mt-0.5 text-[11px] text-slate-500">
                      {ev.session_code} · {ev.review_status}
                    </p>
                  </button>
                ))
              )}
            </div>
          </div>

          <div className="lg:col-span-7">
            {!selected ? (
              <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
                <ClipboardCheck className="mx-auto h-8 w-8 text-slate-400 mb-2" />
                Select a flagged case from the left to inspect evidence and record an audited decision.
              </div>
            ) : (
              <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">
                      {selected.roll_number} — {selected.student_name}
                    </h3>
                    <p className="text-xs text-slate-500">
                      {selected.session_title} ({selected.session_code}) · {selected.building_name}
                    </p>
                  </div>
                  <span className="rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700">
                    {selected.review_status}
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs bg-slate-50 rounded-lg p-3">
                  <div>
                    <span className="font-semibold text-slate-700">Attempted Coords:</span>{' '}
                    {selected.lat.toFixed(6)}, {selected.lng.toFixed(6)}
                  </div>
                  <div>
                    <span className="font-semibold text-slate-700">GPS Accuracy:</span>{' '}
                    {selected.accuracy_meters ? `±${Math.round(selected.accuracy_meters)}m` : 'N/A'}
                  </div>
                  <div>
                    <span className="font-semibold text-slate-700">Device Reuse:</span>{' '}
                    {selected.device_reuse_indicator ? 'Yes' : 'No'}
                  </div>
                  <div>
                    <span className="font-semibold text-slate-700">Time (IST):</span>{' '}
                    {formatIST(selected.timestamp)}
                  </div>
                  <div className="sm:col-span-2">
                    <span className="font-semibold text-slate-700">Signals:</span>{' '}
                    {selected.signals.join('; ')}
                  </div>
                </div>

                <div className="space-y-2">
                  <label className="block text-xs font-semibold text-slate-700">
                    Decision Reason (required for audit log)
                  </label>
                  <input
                    type="text"
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    placeholder="e.g., Verified student presence in classroom / GPS drift indoors"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                  />
                  <textarea
                    value={comments}
                    onChange={(e) => setComments(e.target.value)}
                    rows={2}
                    placeholder="Optional reviewer comments..."
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    disabled={submitting}
                    onClick={() => submitDecision('Cleared', 'approve_attendance')}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Approve Attendance &amp; Clear
                  </button>
                  <button
                    disabled={submitting}
                    onClick={() => submitDecision('Cleared', 'clear_false_positive')}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    Clear False Positive
                  </button>
                  <button
                    disabled={submitting}
                    onClick={() => submitDecision('Reviewed', 'request_reverification')}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                  >
                    Request Re-verification
                  </button>
                  <button
                    disabled={submitting}
                    onClick={() => submitDecision('Confirmed policy violation', 'confirm_policy_violation')}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-red-600 px-3 py-2 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-50"
                  >
                    <XCircle className="h-3.5 w-3.5" />
                    Confirm Policy Violation
                  </button>
                </div>

                <div className="border-t border-slate-100 pt-3 space-y-2">
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                    <History className="h-3.5 w-3.5" />
                    Decision History
                  </div>
                  {history.length === 0 ? (
                    <p className="text-xs text-slate-500">No prior review decisions recorded.</p>
                  ) : (
                    <div className="space-y-1.5">
                      {history.map((h) => (
                        <div key={h.id} className="rounded border border-slate-200 p-2.5 text-xs">
                          <div className="flex justify-between font-semibold text-slate-800">
                            <span>
                              {h.previous_status} → {h.new_status}
                            </span>
                            <span className="text-slate-500">{formatIST(h.created_at)}</span>
                          </div>
                          <p className="text-slate-600 mt-0.5">
                            By {h.reviewer_email}: {h.reason}
                          </p>
                          {h.comments && <p className="text-slate-500 italic">{h.comments}</p>}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <h3 className="text-sm font-semibold text-slate-900">Student Correction Requests</h3>
          {corrections.length === 0 ? (
            <p className="text-xs text-slate-500">No correction requests submitted yet.</p>
          ) : (
            <div className="space-y-2">
              {corrections.map((c) => (
                <div
                  key={c.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-3 text-xs"
                >
                  <div>
                    <p className="font-semibold text-slate-900">
                      <span className="font-mono">{c.roll_number}</span>{' '}
                      {c.session_code ? `· ${c.session_code}` : ''}
                    </p>
                    <p className="text-slate-600 mt-0.5">{c.reason}</p>
                    <p className="text-[11px] text-slate-400 mt-0.5">{formatIST(c.created_at)}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-semibold text-slate-700">
                      {c.status}
                    </span>
                    {c.status === 'Pending review' && (
                      <>
                        <button
                          onClick={() => handleCorrectionDecision(c.id, 'Approved')}
                          className="rounded bg-emerald-600 px-2.5 py-1 font-semibold text-white hover:bg-emerald-700"
                        >
                          Approve
                        </button>
                        <button
                          onClick={() => handleCorrectionDecision(c.id, 'Rejected')}
                          className="rounded bg-red-600 px-2.5 py-1 font-semibold text-white hover:bg-red-700"
                        >
                          Reject
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

