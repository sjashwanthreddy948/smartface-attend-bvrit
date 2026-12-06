import { useCallback, useEffect, useState } from 'react'
import { RefreshCw, ScrollText } from 'lucide-react'
import { apiFetch } from '../lib/api'
import { formatIST } from '../lib/time'

interface AuditLogEntry {
  id: string
  action: string
  resource_type: string
  resource_id?: string | null
  actor_email?: string | null
  actor_role?: string | null
  details: Record<string, unknown>
  created_at: string
}

export function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogEntry[]>([])
  const [actionFilter, setActionFilter] = useState('')
  const [error, setError] = useState<string | null>(null)

  const loadLogs = useCallback(async () => {
    try {
      const params = new URLSearchParams({ limit: '150' })
      if (actionFilter.trim()) params.set('action', actionFilter.trim())
      const res = await apiFetch<AuditLogEntry[]>(`/dashboard/audit-logs?${params.toString()}`)
      setLogs(res)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load audit logs.')
    }
  }, [actionFilter])

  useEffect(() => {
    loadLogs()
  }, [loadLogs])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Immutable Audit Logs</h2>
          <p className="text-xs text-slate-500">
            Chronological record of authentication, geofence updates, student imports, session actions, and HOD reviews.
          </p>
        </div>
        <button
          onClick={loadLogs}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
          {error}
        </div>
      )}

      <div className="flex gap-2">
        <input
          type="text"
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          placeholder="Filter by exact action (e.g., SUSPICIOUS_EVENT_REVIEWED)"
          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs w-80"
        />
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <div className="flex items-center gap-2">
          <ScrollText className="h-4 w-4 text-blue-600" />
          <h3 className="text-sm font-semibold text-slate-900">Audit Trail ({logs.length})</h3>
        </div>
        {logs.length === 0 ? (
          <p className="text-xs text-slate-500">No audit entries found.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                <tr>
                  <th className="px-3 py-2">Timestamp (IST)</th>
                  <th className="px-3 py-2">Action</th>
                  <th className="px-3 py-2">Actor</th>
                  <th className="px-3 py-2">Resource</th>
                  <th className="px-3 py-2">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((log) => (
                  <tr key={log.id}>
                    <td className="px-3 py-2 text-slate-500 whitespace-nowrap">{formatIST(log.created_at)}</td>
                    <td className="px-3 py-2 font-mono font-semibold text-slate-900">{log.action}</td>
                    <td className="px-3 py-2 text-slate-700">
                      {log.actor_email || 'system'} ({log.actor_role || 'system'})
                    </td>
                    <td className="px-3 py-2 text-slate-600">
                      {log.resource_type}
                      {log.resource_id ? `:${log.resource_id.slice(-6)}` : ''}
                    </td>
                    <td className="px-3 py-2 text-slate-500 font-mono text-[11px]">
                      {Object.keys(log.details || {}).length > 0 ? JSON.stringify(log.details) : '—'}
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

