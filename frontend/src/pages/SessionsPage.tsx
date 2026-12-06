import React, { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { CalendarClock, Play, Plus, QrCode, RotateCcw, Square, X } from 'lucide-react'
import { SessionQrModal } from '../components/sessions/SessionQrModal'
import { apiFetch } from '../lib/api'
import { formatIST } from '../lib/time'
import type { SessionItem } from '../types/attendance'
import type { Building } from '../types/geofence'

export function SessionsPage() {
  const [sessions, setSessions] = useState<SessionItem[]>([])
  const [buildings, setBuildings] = useState<Building[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [showCreate, setShowCreate] = useState(false)
  const [title, setTitle] = useState('')
  const [branch, setBranch] = useState('AIML')
  const [year, setYear] = useState('3')
  const [sectionsText, setSectionsText] = useState('A, B, C')
  const [buildingId, setBuildingId] = useState('')
  const [hallId, setHallId] = useState('')
  const [durationMins, setDurationMins] = useState('60')
  const [windowMins, setWindowMins] = useState('')
  const [requireBio, setRequireBio] = useState(false)

  const [reopenTarget, setReopenTarget] = useState<SessionItem | null>(null)
  const [reopenReason, setReopenReason] = useState('')
  const [qrTarget, setQrTarget] = useState<SessionItem | null>(null)

  const loadData = async () => {
    setLoading(true)
    setError(null)
    try {
      const [sessList, bList] = await Promise.all([
        apiFetch<SessionItem[]>('/sessions'),
        apiFetch<Building[]>('/geofences/buildings'),
      ])
      setSessions(sessList)
      setBuildings(bList)
      if (!buildingId && bList.length > 0) {
        setBuildingId(bList[0].id)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load sessions.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData()
  }, [])

  const selectedBuilding = buildings.find((b) => b.id === buildingId) || null

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setNotice(null)
    try {
      const now = new Date()
      const end = new Date(now.getTime() + Number(durationMins || 60) * 60000)
      const sections = sectionsText
        .split(',')
        .map((s) => s.trim().toUpperCase())
        .filter(Boolean)

      const created = await apiFetch<SessionItem>('/sessions', {
        method: 'POST',
        body: JSON.stringify({
          title,
          branch,
          academic_year: year,
          sections,
          building_id: buildingId,
          seminar_hall_id: hallId || null,
          start_time: now.toISOString(),
          end_time: end.toISOString(),
          attendance_window_minutes: windowMins.trim() ? Number(windowMins) : null,
          require_biometric: requireBio,
          auto_activate: true,
        }),
      })
      setShowCreate(false)
      setTitle('')
      setNotice(`Created and activated session ${created.session_code}.`)
      await loadData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create session.')
    }
  }

  const handleAction = async (id: string, action: 'activate' | 'close') => {
    setError(null)
    try {
      await apiFetch(`/sessions/${id}/${action}`, { method: 'POST' })
      await loadData()
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to ${action} session.`)
    }
  }

  const handleReopen = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!reopenTarget) return
    setError(null)
    try {
      await apiFetch(`/sessions/${reopenTarget.id}/reopen`, {
        method: 'POST',
        body: JSON.stringify({ reason: reopenReason }),
      })
      setReopenTarget(null)
      setReopenReason('')
      setNotice('Session reopened and audit-logged.')
      await loadData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reopen session.')
    }
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="space-y-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">CRT Attendance Sessions</h2>
          <p className="text-xs text-slate-500">
            Bind each session to a specific BVRIT building, branch, year, and section.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-700 cursor-pointer"
        >
          <Plus className="h-3.5 w-3.5" />
          New CRT Session
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {notice}
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        {loading ? (
          <p className="text-xs text-slate-500 py-6 text-center">Loading sessions...</p>
        ) : sessions.length === 0 ? (
          <div className="py-10 text-center space-y-2">
            <CalendarClock className="mx-auto h-8 w-8 text-slate-300" />
            <p className="text-sm font-semibold text-slate-700">No CRT sessions created yet</p>
            <p className="text-xs text-slate-500">
              Create a session to enable geofenced student attendance.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {sessions.map((s) => (
              <div
                key={s.id}
                className="rounded-xl border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-4"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-blue-700 bg-blue-50 px-2 py-0.5 rounded">
                      {s.session_code}
                    </span>
                    <span className="text-sm font-bold text-slate-900">{s.title}</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        s.status === 'Active'
                          ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                          : s.status === 'Closed'
                          ? 'bg-slate-100 text-slate-600'
                          : 'bg-amber-50 text-amber-800'
                      }`}
                    >
                      {s.status}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600">
                    {s.branch} • Year {s.academic_year} • Sections:{' '}
                    {s.sections.length > 0 ? s.sections.join(', ') : 'All'} •{' '}
                    <strong>{s.building_name}</strong>
                    {s.seminar_hall_name ? ` (${s.seminar_hall_name})` : ''}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    {formatIST(s.start_time)} → {formatIST(s.end_time)}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-3">
                  <div className="flex gap-2 text-xs">
                    <span className="rounded bg-emerald-50 px-2 py-1 text-emerald-700 font-semibold">
                      Present: {s.present_count}
                    </span>
                    <span className="rounded bg-amber-50 px-2 py-1 text-amber-800 font-semibold">
                      Pending: {s.pending_count}
                    </span>
                    <span className="rounded bg-red-50 px-2 py-1 text-red-700 font-semibold">
                      Failed: {s.failed_count}
                    </span>
                  </div>

                  {s.status === 'Scheduled' && (
                    <button
                      type="button"
                      onClick={() => handleAction(s.id, 'activate')}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 cursor-pointer"
                    >
                      <Play className="h-3 w-3" /> Activate
                    </button>
                  )}
                  {s.status === 'Active' && (
                    <>
                      <button
                        type="button"
                        onClick={() => setQrTarget(s)}
                        className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 cursor-pointer"
                      >
                        <QrCode className="h-3 w-3" /> Project QR
                      </button>
                      <button
                        type="button"
                        onClick={() => handleAction(s.id, 'close')}
                        className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 cursor-pointer"
                      >
                        <Square className="h-3 w-3" /> Close
                      </button>
                    </>
                  )}
                  {s.status === 'Closed' && (
                    <button
                      type="button"
                      onClick={() => setReopenTarget(s)}
                      className="inline-flex items-center gap-1 rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1.5 text-xs font-semibold text-amber-800 hover:bg-amber-100 cursor-pointer"
                    >
                      <RotateCcw className="h-3 w-3" /> Reopen (Audited)
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {qrTarget && <SessionQrModal session={qrTarget} onClose={() => setQrTarget(null)} />}

      {/* Create Session Modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl border border-slate-200 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Create CRT Attendance Session</h3>
              <button type="button" onClick={() => setShowCreate(false)} className="text-slate-400 cursor-pointer">
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Session Title</label>
                <input
                  type="text"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. CRT Aptitude & Coding - Morning"
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                />
              </div>
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Branch</label>
                  <input
                    type="text"
                    required
                    value={branch}
                    onChange={(e) => setBranch(e.target.value.toUpperCase())}
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Year</label>
                  <input
                    type="text"
                    required
                    value={year}
                    onChange={(e) => setYear(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Sections</label>
                  <input
                    type="text"
                    value={sectionsText}
                    onChange={(e) => setSectionsText(e.target.value)}
                    placeholder="A, B"
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">Authorized Building</label>
                <select
                  value={buildingId}
                  onChange={(e) => {
                    setBuildingId(e.target.value)
                    setHallId('')
                  }}
                  className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
                >
                  {buildings.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} ({b.validation_status})
                    </option>
                  ))}
                </select>
              </div>
              {selectedBuilding && selectedBuilding.seminar_halls.length > 0 && (
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Seminar Hall (Optional)
                  </label>
                  <select
                    value={hallId}
                    onChange={(e) => setHallId(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
                  >
                    <option value="">Entire Building</option>
                    {selectedBuilding.seminar_halls.map((h) => (
                      <option key={h.id} value={h.id}>
                        {h.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Duration (mins)</label>
                  <input
                    type="number"
                    min={5}
                    max={480}
                    value={durationMins}
                    onChange={(e) => setDurationMins(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Marking Window (mins)
                  </label>
                  <input
                    type="number"
                    min={1}
                    placeholder="Full duration"
                    value={windowMins}
                    onChange={(e) => setWindowMins(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 px-2.5 py-2 text-xs"
                  />
                </div>
              </div>
              <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={requireBio}
                  onChange={(e) => setRequireBio(e.target.checked)}
                />
                Require biometric verification (routes to manual review if unconfigured)
              </label>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCreate(false)}
                  className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 cursor-pointer"
                >
                  Create &amp; Activate
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Reopen Session Modal */}
      {reopenTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl border border-slate-200 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">
              Reopen {reopenTarget.session_code} (Audited Action)
            </h3>
            <form onSubmit={handleReopen} className="space-y-3">
              <textarea
                required
                minLength={5}
                value={reopenReason}
                onChange={(e) => setReopenReason(e.target.value)}
                placeholder="Reason for reopening attendance..."
                rows={3}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
              />
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setReopenTarget(null)}
                  className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="rounded-lg bg-amber-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-amber-700 cursor-pointer"
                >
                  Confirm Reopen
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </motion.div>
  )
}
