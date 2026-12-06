import React, { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Html5Qrcode } from 'html5-qrcode'
import { CheckCircle2, HelpCircle, LocateFixed, MapPin, QrCode, ShieldCheck, User } from 'lucide-react'
import { BlinkCaptureCamera, type BlinkCaptureResult } from '../components/camera/BlinkCaptureCamera'
import { apiFetch } from '../lib/api'
import { formatIST } from '../lib/time'
import type { AttendanceRecord, StudentActiveSession } from '../types/attendance'
import type { Student } from '../types/student'

interface CorrectionRequest {
  id: string
  session_code: string | null
  reason: string
  status: string
  created_at: string
}

function getClientDeviceHint(): string {
  const raw = `${navigator.userAgent}|${screen.width}x${screen.height}|${Intl.DateTimeFormat().resolvedOptions().timeZone}`
  let hash = 0
  for (let i = 0; i < raw.length; i += 1) {
    hash = (hash * 31 + raw.charCodeAt(i)) | 0
  }
  return `web-${Math.abs(hash).toString(16)}`
}

export function StudentHomePage() {
  const [profile, setProfile] = useState<Student | null>(null)
  const [activeSessions, setActiveSessions] = useState<StudentActiveSession[]>([])

  useEffect(() => {
    apiFetch<Student>('/student/profile').then(setProfile).catch(() => {})
    apiFetch<StudentActiveSession[]>('/student/sessions/active').then(setActiveSessions).catch(() => {})
  }, [])

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-2">
        <h2 className="text-base font-bold text-slate-900">
          Welcome{profile ? `, ${profile.full_name}` : ''}
        </h2>
        <p className="text-xs text-slate-600">
          {profile
            ? `${profile.roll_number} • ${profile.branch} • Year ${profile.academic_year} • Section ${profile.section}`
            : 'Loading your verified BVRIT profile...'}
        </p>
        <div className="pt-2 flex flex-wrap gap-2">
          <Link
            to="/student/mark"
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-700"
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            Mark Attendance ({activeSessions.length} active)
          </Link>
          <Link
            to="/student/history"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            Attendance History &amp; Corrections
          </Link>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm text-xs text-slate-600 space-y-2">
        <p className="font-semibold text-slate-900">Active Eligible CRT Sessions ({activeSessions.length})</p>
        {activeSessions.length === 0 ? (
          <p>No active CRT sessions match your branch, year, and section right now.</p>
        ) : (
          <div className="space-y-2">
            {activeSessions.map((s) => (
              <div key={s.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 flex items-center justify-between">
                <div>
                  <p className="font-semibold text-slate-900">{s.title}</p>
                  <p className="text-slate-500">{s.building_name} • Ends {formatIST(s.end_time)}</p>
                </div>
                <span className="rounded-full bg-white border border-slate-200 px-2.5 py-0.5 text-[11px] font-semibold">
                  {s.my_attendance_status || 'Not marked'}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

interface FaceUnlockResult {
  unlocked: boolean
  decision: string
  gps_verified?: boolean
  requires_blink_camera?: boolean
  verification_ticket_id?: string
  expires_in_seconds?: number
  unlock_expires_at?: string
  building_name?: string
  message: string
}

interface QrMarkResult {
  decision: string
  status?: string
  gps_verified: boolean
  requires_blink_camera: boolean
  building_name?: string
  checkpoint_count?: number
  measured_accuracy_meters?: number
  location_note?: string
  message: string
  timestamp_utc?: string
}

export function StudentMarkAttendancePage() {
  const [sessions, setSessions] = useState<StudentActiveSession[]>([])
  const [selectedSessionId, setSelectedSessionId] = useState<string>('')
  const [consent, setConsent] = useState(true)
  const [scanningQr, setScanningQr] = useState(false)
  const [manualQrToken, setManualQrToken] = useState('')
  const [gpsCoords, setGpsCoords] = useState<{
    lat: number
    lng: number
    accuracy: number
    deviceTs: string
    ageSeconds: number
  } | null>(null)
  const [showBlinkCamera, setShowBlinkCamera] = useState(false)
  const [capturedPreview, setCapturedPreview] = useState<string | null>(null)
  const [verificationTicketId, setVerificationTicketId] = useState<string | null>(null)
  const [secondsRemaining, setSecondsRemaining] = useState<number>(0)
  const [statusStep, setStatusStep] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [qrResult, setQrResult] = useState<QrMarkResult | null>(null)
  const scannerRef = useRef<Html5Qrcode | null>(null)

  const loadSessions = () => {
    apiFetch<StudentActiveSession[]>('/student/sessions/active')
      .then((list) => {
        setSessions(list)
        if (!selectedSessionId && list.length > 0) {
          setSelectedSessionId(list[0].id)
        }
      })
      .catch(() => {})
  }

  const stopQrScanner = async () => {
    if (scannerRef.current) {
      try {
        await scannerRef.current.stop()
      } catch {
        // ignore if already stopped
      }
      scannerRef.current = null
    }
    setScanningQr(false)
  }

  useEffect(() => {
    loadSessions()
    return () => {
      stopQrScanner()
    }
  }, [])

  // 5-minute countdown for QR scan unlock window
  useEffect(() => {
    if (secondsRemaining <= 0) return
    const t = window.setInterval(() => {
      setSecondsRemaining((prev) => {
        if (prev <= 1) {
          setVerificationTicketId(null)
          return 0
        }
        return prev - 1
      })
    }, 1000)
    return () => window.clearInterval(t)
  }, [secondsRemaining])

  const selectedSession = sessions.find((s) => s.id === selectedSessionId)
  const alreadyCheckedIn = selectedSession?.my_attendance_status === 'Present'
  const qrUnlocked = (Boolean(verificationTicketId) && secondsRemaining > 0) || alreadyCheckedIn

  const captureFreshGps = (): Promise<{
    lat: number
    lng: number
    accuracy: number
    deviceTs: string
    ageSeconds: number
  }> => {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error('Geolocation is not supported on this browser.'))
        return
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const fixMs = pos.timestamp || Date.now()
          resolve({
            lat: pos.coords.latitude,
            lng: pos.coords.longitude,
            accuracy: pos.coords.accuracy,
            deviceTs: new Date(fixMs).toISOString(),
            ageSeconds: Math.max(0, (Date.now() - fixMs) / 1000),
          })
        },
        (geoErr) => reject(new Error(`GPS error: ${geoErr.message}`)),
        { enableHighAccuracy: true, timeout: 12000, maximumAge: 0 }
      )
    })
  }

  // Step 1: Location + Blink-to-Capture Face Verification
  const startLocationAndFaceVerification = async () => {
    if (!selectedSessionId) return
    setError(null)
    setQrResult(null)
    setCapturedPreview(null)
    setStatusStep('Step 1: Capturing fresh GPS & checking building geofence...')

    try {
      const freshGps = await captureFreshGps()
      setGpsCoords(freshGps)

      const preflight = await apiFetch<FaceUnlockResult>(
        `/student/sessions/${selectedSessionId}/verify-face-and-unlock-qr`,
        {
          method: 'POST',
          body: JSON.stringify({
            lat: freshGps.lat,
            lng: freshGps.lng,
            accuracy_meters: freshGps.accuracy,
            device_location_timestamp: freshGps.deviceTs,
            location_age_seconds: freshGps.ageSeconds,
            device_fingerprint: getClientDeviceHint(),
            biometric_consent_given: consent,
            live_photo_captured: false,
            blink_detected: false,
          }),
        }
      )

      if (preflight.requires_blink_camera && preflight.gps_verified) {
        setStatusStep(preflight.message)
        setShowBlinkCamera(true)
      } else {
        setStatusStep(null)
        setError(preflight.message)
      }
    } catch (err) {
      setStatusStep(null)
      setError(err instanceof Error ? err.message : 'Location verification failed.')
    }
  }

  const handleBlinkCaptured = async (capture: BlinkCaptureResult) => {
    setShowBlinkCamera(false)
    setCapturedPreview(capture.photoDataUrl)
    if (!selectedSessionId || !gpsCoords) return

    setStatusStep('Blink verified! Unlocking 5-minute QR scan window...')
    try {
      const res = await apiFetch<FaceUnlockResult>(
        `/student/sessions/${selectedSessionId}/verify-face-and-unlock-qr`,
        {
          method: 'POST',
          body: JSON.stringify({
            lat: gpsCoords.lat,
            lng: gpsCoords.lng,
            accuracy_meters: gpsCoords.accuracy,
            device_location_timestamp: gpsCoords.deviceTs,
            location_age_seconds: gpsCoords.ageSeconds,
            device_fingerprint: getClientDeviceHint(),
            biometric_consent_given: consent,
            live_photo_captured: true,
            blink_detected: capture.blinkDetected,
          }),
        }
      )
      setStatusStep(null)
      if (res.unlocked && res.verification_ticket_id) {
        setVerificationTicketId(res.verification_ticket_id)
        setSecondsRemaining(res.expires_in_seconds ?? 300)
      } else {
        setError(res.message)
      }
    } catch (err) {
      setStatusStep(null)
      setError(err instanceof Error ? err.message : 'Face verification failed.')
    }
  }

  // Step 2: Scan Classroom QR within 5 minutes
  const handleQrDecoded = async (token: string) => {
    await stopQrScanner()
    setError(null)
    setQrResult(null)
    setStatusStep('Step 2: Capturing fresh GPS & validating classroom QR...')

    try {
      const freshGps = await captureFreshGps()
      setGpsCoords(freshGps)

      const finalRes = await apiFetch<QrMarkResult>('/student/qr/validate-and-mark', {
        method: 'POST',
        body: JSON.stringify({
          qr_token: token,
          verification_ticket_id: verificationTicketId,
          lat: freshGps.lat,
          lng: freshGps.lng,
          accuracy_meters: freshGps.accuracy,
          device_location_timestamp: freshGps.deviceTs,
          location_age_seconds: freshGps.ageSeconds,
          device_fingerprint: getClientDeviceHint(),
          stage: 'submit',
          biometric_consent_given: consent,
          live_photo_captured: Boolean(capturedPreview),
          blink_detected: Boolean(capturedPreview),
        }),
      })
      setStatusStep(null)
      setQrResult(finalRes)
      if (finalRes.decision === 'Accepted') {
        setVerificationTicketId(null)
        setSecondsRemaining(0)
      }
      loadSessions()
    } catch (err) {
      setStatusStep(null)
      setError(err instanceof Error ? err.message : 'QR validation failed.')
    }
  }

  const startQrScanner = async () => {
    setError(null)
    setQrResult(null)
    setScanningQr(true)
    setTimeout(async () => {
      try {
        const scanner = new Html5Qrcode('student-qr-reader')
        scannerRef.current = scanner
        await scanner.start(
          { facingMode: 'environment' },
          { fps: 10, qrbox: { width: 220, height: 220 } },
          (decodedText) => {
            handleQrDecoded(decodedText)
          },
          () => {}
        )
      } catch (err) {
        setScanningQr(false)
        setError(
          err instanceof Error
            ? `QR camera unavailable (${err.message}). You can paste the QR token below for testing.`
            : 'QR camera unavailable.'
        )
      }
    }, 80)
  }

  const fmtTimer = (secs: number) => {
    const m = Math.floor(secs / 60)
    const s = secs % 60
    return `${m}:${s.toString().padStart(2, '0')}`
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
      <div>
        <h2 className="text-base font-bold text-slate-900">Mark Attendance</h2>
        <p className="text-xs text-slate-500">
          Step 1: Verify building GPS &amp; blink-to-capture face → Step 2: Scan classroom QR within 5 minutes.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {error}
        </div>
      )}

      {statusStep && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs font-medium text-blue-800 flex items-center gap-2">
          <LocateFixed className="h-4 w-4 animate-pulse shrink-0" />
          <span>{statusStep}</span>
        </div>
      )}

      {sessions.length === 0 ? (
        <p className="text-xs text-slate-500 py-4">
          No active eligible CRT sessions are currently open for your branch/year/section.
        </p>
      ) : (
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1">Active Eligible Session</label>
            <select
              value={selectedSessionId}
              onChange={(e) => {
                setSelectedSessionId(e.target.value)
                setVerificationTicketId(null)
                setSecondsRemaining(0)
              }}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
            >
              {sessions.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.title} — {s.building_name} ({s.my_attendance_status || 'Pending'})
                </option>
              ))}
            </select>
          </div>

          <label className="inline-flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
            />
            I acknowledge the biometric/location privacy notice (manual review available if needed).
          </label>

          {/* STEP 1: Location + Face Blink Verification */}
          {!alreadyCheckedIn && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-slate-900">
                  Step 1: Building GPS + Blink Face Verification
                </span>
                {verificationTicketId && secondsRemaining > 0 && (
                  <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800">
                    QR Unlocked ({fmtTimer(secondsRemaining)})
                  </span>
                )}
              </div>

              {!showBlinkCamera && (
                <button
                  type="button"
                  onClick={startLocationAndFaceVerification}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-slate-900 py-2.5 text-xs font-semibold text-white hover:bg-slate-800 cursor-pointer"
                >
                  <ShieldCheck className="h-4 w-4" />
                  {verificationTicketId ? 'Re-verify Location & Face' : 'Verify Location & Face (Step 1)'}
                </button>
              )}

              {showBlinkCamera && (
                <BlinkCaptureCamera
                  autoStart
                  onCapture={handleBlinkCaptured}
                  onCancel={() => setShowBlinkCamera(false)}
                />
              )}

              {capturedPreview && (
                <img
                  src={capturedPreview}
                  alt="Blink-captured verification frame"
                  className="w-28 rounded-lg border border-emerald-300"
                />
              )}
            </div>
          )}

          {/* STEP 2: QR Scan (Locked until Step 1 passes) */}
          <div
            className={`rounded-xl border p-4 space-y-3 ${
              qrUnlocked ? 'border-blue-200 bg-blue-50/40' : 'border-slate-200 bg-slate-100 opacity-70'
            }`}
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-slate-900">
                Step 2: {alreadyCheckedIn ? 'Scan Random Checkpoint QR' : 'Scan Classroom QR (within 5 min)'}
              </span>
              {!qrUnlocked && (
                <span className="text-[11px] font-semibold text-slate-500">Locked until Step 1</span>
              )}
            </div>

            {qrUnlocked && !scanningQr && (
              <div className="space-y-2.5">
                <button
                  type="button"
                  onClick={startQrScanner}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 py-2.5 text-xs font-semibold text-white hover:bg-blue-700 cursor-pointer"
                >
                  <QrCode className="h-4 w-4" />
                  Scan Classroom QR Code
                </button>

                <div className="flex gap-2">
                  <input
                    type="text"
                    value={manualQrToken}
                    onChange={(e) => setManualQrToken(e.target.value)}
                    placeholder="Or paste signed QR payload for desktop testing..."
                    className="flex-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-mono"
                  />
                  <button
                    type="button"
                    disabled={!manualQrToken.trim()}
                    onClick={() => handleQrDecoded(manualQrToken.trim())}
                    className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-40 cursor-pointer"
                  >
                    Verify QR
                  </button>
                </div>
              </div>
            )}

            {scanningQr && (
              <div className="space-y-2">
                <div
                  id="student-qr-reader"
                  className="w-full max-w-xs mx-auto rounded-xl overflow-hidden border border-slate-300"
                />
                <button
                  type="button"
                  onClick={stopQrScanner}
                  className="w-full rounded-lg border border-slate-300 bg-white py-2 text-xs font-semibold text-slate-700 cursor-pointer"
                >
                  Cancel QR Scan
                </button>
              </div>
            )}
          </div>

          {gpsCoords && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-600 flex items-center gap-2">
              <MapPin className="h-3.5 w-3.5 text-blue-600 shrink-0" />
              <span>
                Fresh GPS: {gpsCoords.lat.toFixed(6)}, {gpsCoords.lng.toFixed(6)} (±{gpsCoords.accuracy.toFixed(1)}m)
              </span>
            </div>
          )}
        </div>
      )}

      {qrResult && (
        <div
          className={`rounded-lg border p-3 text-xs space-y-1 ${
            qrResult.decision === 'Accepted'
              ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
              : qrResult.decision === 'Rejected'
                ? 'border-red-200 bg-red-50 text-red-900'
                : 'border-amber-200 bg-amber-50 text-amber-900'
          }`}
        >
          <p className="font-bold">Decision: {qrResult.decision}</p>
          <p>{qrResult.message}</p>
          {qrResult.checkpoint_count !== undefined && (
            <p className="text-[11px]">Checkpoints recorded: {qrResult.checkpoint_count}</p>
          )}
          {qrResult.timestamp_utc && (
            <p className="text-[11px] opacity-80">Server Timestamp: {formatIST(qrResult.timestamp_utc)}</p>
          )}
        </div>
      )}
    </div>
  )
}

export function StudentHistoryPage() {
  const [records, setRecords] = useState<AttendanceRecord[]>([])
  const [requests, setRequests] = useState<CorrectionRequest[]>([])
  const [sessionCode, setSessionCode] = useState('')
  const [reason, setReason] = useState('')
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = () => {
    apiFetch<AttendanceRecord[]>('/student/attendance-history').then(setRecords).catch(() => {})
    apiFetch<CorrectionRequest[]>('/student/correction-requests').then(setRequests).catch(() => {})
  }

  useEffect(() => {
    load()
  }, [])

  const submitCorrection = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setNotice(null)
    try {
      await apiFetch('/student/correction-requests', {
        method: 'POST',
        body: JSON.stringify({ session_code: sessionCode || null, reason }),
      })
      setSessionCode('')
      setReason('')
      setNotice('Correction request submitted for HOD review.')
      load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit request.')
    }
  }

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <h2 className="text-base font-bold text-slate-900">Personal Attendance History</h2>
        {records.length === 0 ? (
          <p className="text-xs text-slate-500">No attendance records yet.</p>
        ) : (
          <div className="space-y-2">
            {records.map((r) => (
              <div key={r.id} className="rounded-lg border border-slate-200 p-3 text-xs flex items-center justify-between gap-2">
                <div>
                  <p className="font-semibold text-slate-900">
                    {r.session_title} <span className="font-mono text-slate-500">({r.session_code})</span>
                  </p>
                  <p className="text-slate-500">{r.building_name} • {formatIST(r.timestamp)}</p>
                </div>
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-semibold text-slate-800">
                  {r.status}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <h3 className="text-sm font-bold text-slate-900">Request Attendance Correction</h3>
        {error && <p className="text-xs text-red-600">{error}</p>}
        {notice && <p className="text-xs text-emerald-700">{notice}</p>}
        <form onSubmit={submitCorrection} className="space-y-2.5">
          <input
            type="text"
            value={sessionCode}
            onChange={(e) => setSessionCode(e.target.value)}
            placeholder="Session Code (optional)"
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
          />
          <textarea
            required
            minLength={10}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Describe the attendance issue (minimum 10 characters)..."
            rows={3}
            className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
          />
          <button
            type="submit"
            className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700 cursor-pointer"
          >
            Submit Correction Request
          </button>
        </form>

        {requests.length > 0 && (
          <div className="pt-2 space-y-2">
            <p className="text-xs font-semibold text-slate-700">Your Submitted Requests</p>
            {requests.map((r) => (
              <div key={r.id} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-xs">
                <div className="flex justify-between font-medium text-slate-800">
                  <span>{r.session_code || 'General Request'}</span>
                  <span className="text-amber-700">{r.status}</span>
                </div>
                <p className="text-slate-600 mt-1">{r.reason}</p>
                <p className="text-[11px] text-slate-400 mt-1">{formatIST(r.created_at)}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

export function StudentProfilePage() {
  const [profile, setProfile] = useState<Student | null>(null)

  useEffect(() => {
    apiFetch<Student>('/student/profile').then(setProfile).catch(() => {})
  }, [])

  if (!profile) {
    return <p className="text-xs text-slate-500">Loading profile...</p>
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
      <div className="flex items-center gap-2">
        <User className="h-4 w-4 text-blue-600" />
        <h2 className="text-base font-bold text-slate-900">Student Profile</h2>
      </div>
      <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
        <div><dt className="text-slate-500">Roll Number</dt><dd className="font-mono font-semibold">{profile.roll_number}</dd></div>
        <div><dt className="text-slate-500">Full Name</dt><dd className="font-semibold">{profile.full_name}</dd></div>
        <div><dt className="text-slate-500">College Email</dt><dd className="font-mono">{profile.college_email}</dd></div>
        <div><dt className="text-slate-500">Branch / Year / Section</dt><dd>{profile.branch} • Year {profile.academic_year} • {profile.section}</dd></div>
        <div><dt className="text-slate-500">Enrollment Status</dt><dd>{profile.enrollment_status}</dd></div>
        <div><dt className="text-slate-500">Face Enrollment Status</dt><dd>{profile.face_enrollment_status}</dd></div>
      </dl>
    </div>
  )
}

export function StudentHelpPage() {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3 text-xs text-slate-600">
      <div className="flex items-center gap-2 text-slate-900">
        <HelpCircle className="h-4 w-4 text-blue-600" />
        <h2 className="text-base font-bold">Student Help &amp; Privacy Notice</h2>
      </div>
      <div className="flex items-start gap-2 rounded-lg bg-blue-50 border border-blue-200 p-3 text-blue-900">
        <ShieldCheck className="h-4 w-4 shrink-0 mt-0.5" />
        <p>
          SmartFace Attend – BVRIT collects only your roll number, academic details, session GPS signal, and (when institutionally approved) consent-based verification status. Manual review is always available if GPS accuracy is low indoors.
        </p>
      </div>
    </div>
  )
}
