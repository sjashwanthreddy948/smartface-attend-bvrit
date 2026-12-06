import { useEffect, useState } from 'react'
import { Download, FileSpreadsheet, FileText, Printer } from 'lucide-react'
import { apiDownload, apiFetch } from '../lib/api'
import type { SessionItem } from '../types/attendance'

const REPORT_TYPES = [
  { value: 'session', label: 'Session-wise Attendance Report' },
  { value: 'daily', label: 'Daily Attendance Report' },
  { value: 'weekly', label: 'Weekly Attendance Report' },
  { value: 'monthly', label: 'Monthly Attendance Report' },
  { value: 'student', label: 'Individual Student Attendance Report' },
  { value: 'missing', label: 'Missing Students Report' },
  { value: 'suspicious', label: 'Suspicious Attempts Report' },
  { value: 'branch', label: 'Branch-wise Report' },
  { value: 'section', label: 'Section-wise Report' },
  { value: 'building', label: 'Building-wise Report' },
]

export function ReportsPage() {
  const [reportType, setReportType] = useState('session')
  const [sessionId, setSessionId] = useState('')
  const [branch, setBranch] = useState('')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [sessions, setSessions] = useState<SessionItem[]>([])
  const [downloading, setDownloading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiFetch<SessionItem[]>('/sessions')
      .then(setSessions)
      .catch(() => {})
  }, [])

  const handleDownload = async (format: 'csv' | 'xlsx') => {
    setDownloading(true)
    setError(null)
    try {
      const params = new URLSearchParams({ report_type: reportType, format })
      if (sessionId) params.set('session_id', sessionId)
      if (branch) params.set('branch', branch)
      if (startDate) params.set('start_date', startDate)
      if (endDate) params.set('end_date', endDate)
      await apiDownload(`/dashboard/reports/export?${params.toString()}`, `bvrit_${reportType}_report.${format}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed.')
    } finally {
      setDownloading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Reports &amp; Exports</h2>
          <p className="text-xs text-slate-500">
            Generate audited CSV, Excel (.xlsx), and printable PDF reports directly from MongoDB records.
          </p>
        </div>
        <button
          onClick={() => window.print()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 print:hidden"
        >
          <Printer className="h-3.5 w-3.5" />
          Print / Save as PDF
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Report Type</label>
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              {REPORT_TYPES.map((rt) => (
                <option key={rt.value} value={rt.value}>
                  {rt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Session (Optional)</label>
            <select
              value={sessionId}
              onChange={(e) => setSessionId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            >
              <option value="">All Sessions</option>
              {sessions.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.session_code} — {s.title}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Branch (Optional)</label>
            <input
              type="text"
              placeholder="e.g., AIML"
              value={branch}
              onChange={(e) => setBranch(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Start Date (IST)</label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">End Date (IST)</label>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-3 pt-2">
          <button
            disabled={downloading}
            onClick={() => handleDownload('csv')}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <FileText className="h-4 w-4 text-slate-600" />
            Download CSV
          </button>
          <button
            disabled={downloading}
            onClick={() => handleDownload('xlsx')}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
          >
            <FileSpreadsheet className="h-4 w-4" />
            Download Excel (.xlsx)
          </button>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 flex items-center gap-2">
        <Download className="h-4 w-4 text-slate-500 shrink-0" />
        <span>
          Every report export is logged to the immutable <strong className="text-slate-800">Audit Logs</strong>{' '}
          collection with reviewer identity, report type, and row count.
        </span>
      </div>
    </div>
  )
}

