import { useCallback, useEffect, useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import { Copy, QrCode, RefreshCw, Shuffle, X } from 'lucide-react'
import { apiFetch } from '../../lib/api'
import type { SessionItem } from '../../types/attendance'

interface QrChallengeResponse {
  challenge_id: string
  session_id: string
  checkpoint_type: 'initial' | 'checkpoint'
  expiry_seconds: number
  expires_at: string
  qr_token: string
}

export function SessionQrModal({
  session,
  onClose,
}: {
  session: SessionItem
  onClose: () => void
}) {
  const [checkpointType, setCheckpointType] = useState<'initial' | 'checkpoint'>('initial')
  const [expirySeconds, setExpirySeconds] = useState(10)
  const [challenge, setChallenge] = useState<QrChallengeResponse | null>(null)
  const [secondsLeft, setSecondsLeft] = useState(10)
  const [error, setError] = useState<string | null>(null)

  const fetchChallenge = useCallback(async () => {
    try {
      const res = await apiFetch<QrChallengeResponse>(`/sessions/${session.id}/qr-challenge`, {
        method: 'POST',
        body: JSON.stringify({
          checkpoint_type: checkpointType,
          expiry_seconds: expirySeconds,
        }),
      })
      setChallenge(res)
      setSecondsLeft(res.expiry_seconds)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate QR challenge.')
    }
  }, [session.id, checkpointType, expirySeconds])

  useEffect(() => {
    fetchChallenge()
  }, [fetchChallenge])

  useEffect(() => {
    const timer = window.setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          fetchChallenge()
          return expirySeconds
        }
        return prev - 1
      })
    }, 1000)
    return () => window.clearInterval(timer)
  }, [fetchChallenge, expirySeconds])

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <QrCode className="h-4 w-4 text-blue-600" />
              {session.title}
            </h3>
            <p className="text-xs text-slate-500">
              {session.session_code} · {session.building_name}
              {session.seminar_hall_name ? ` (${session.seminar_hall_name})` : ''}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex rounded-lg border border-slate-200 p-0.5 bg-slate-50">
            <button
              type="button"
              onClick={() => setCheckpointType('initial')}
              className={`rounded-md px-2.5 py-1 font-semibold cursor-pointer ${
                checkpointType === 'initial' ? 'bg-blue-600 text-white' : 'text-slate-600'
              }`}
            >
              Initial Check-In
            </button>
            <button
              type="button"
              onClick={() => setCheckpointType('checkpoint')}
              className={`rounded-md px-2.5 py-1 font-semibold inline-flex items-center gap-1 cursor-pointer ${
                checkpointType === 'checkpoint' ? 'bg-amber-600 text-white' : 'text-slate-600'
              }`}
            >
              <Shuffle className="h-3 w-3" />
              Random Checkpoint
            </button>
          </div>

          <select
            value={expirySeconds}
            onChange={(e) => setExpirySeconds(Number(e.target.value))}
            className="rounded-lg border border-slate-200 px-2 py-1 text-xs"
            title="QR rotation interval"
          >
            <option value={10}>10s rotation</option>
            <option value={15}>15s rotation</option>
            <option value={30}>30s rotation</option>
            <option value={60}>60s rotation</option>
          </select>
        </div>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        <div className="flex flex-col items-center justify-center rounded-xl border border-slate-200 bg-slate-50 p-5 space-y-3">
          {challenge ? (
            <div className="rounded-xl bg-white p-3 shadow-sm border border-slate-100">
              <QRCodeSVG value={challenge.qr_token} size={220} level="M" />
            </div>
          ) : (
            <div className="h-[220px] w-[220px] flex items-center justify-center text-xs text-slate-400">
              Generating signed QR...
            </div>
          )}

          <div className="w-full space-y-1 text-center">
            <div className="h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
              <div
                className="h-full bg-blue-600 transition-all duration-1000"
                style={{ width: `${Math.max(0, (secondsLeft / expirySeconds) * 100)}%` }}
              />
            </div>
            <p className="text-xs font-semibold text-slate-700">
              Rotates in {secondsLeft}s · Challenge ID: <span className="font-mono">{challenge?.challenge_id ?? '—'}</span>
            </p>
            <p className="text-[11px] text-slate-500">
              HMAC-SHA256 signed session challenge. Contains no passwords or student PII.
            </p>
          </div>
        </div>

        <div className="flex justify-end gap-2">
          {challenge && (
            <button
              type="button"
              onClick={() => navigator.clipboard?.writeText(challenge.qr_token)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <Copy className="h-3.5 w-3.5" />
              Copy QR Token
            </button>
          )}
          <button
            type="button"
            onClick={fetchChallenge}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Rotate Now
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg bg-slate-900 px-4 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 cursor-pointer"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  )
}

