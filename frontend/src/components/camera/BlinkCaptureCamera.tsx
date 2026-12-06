import { useCallback, useEffect, useRef, useState } from 'react'
import { FaceLandmarker, FilesetResolver } from '@mediapipe/tasks-vision'
import { Camera, CheckCircle2, RefreshCw, ShieldAlert, X } from 'lucide-react'
import {
  advanceBlinkStateMachine,
  computeAverageEar,
  INITIAL_BLINK_STATE,
  isFaceAlignedInOval,
  type BlinkState,
} from '../../lib/blinkDetection'

export interface BlinkCaptureResult {
  photoDataUrl: string
  blinkDetected: boolean
  capturedAtIso: string
}

interface BlinkCaptureCameraProps {
  autoStart?: boolean
  onCapture: (result: BlinkCaptureResult) => void
  onCancel?: () => void
  onFallbackManual?: () => void
}

const TIMEOUT_MS = 25000

export function BlinkCaptureCamera({
  autoStart = true,
  onCapture,
  onCancel,
  onFallbackManual,
}: BlinkCaptureCameraProps) {
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const landmarkerRef = useRef<FaceLandmarker | null>(null)
  const rafRef = useRef<number | null>(null)
  const blinkStateRef = useRef<BlinkState>(INITIAL_BLINK_STATE)
  const capturedRef = useRef(false)
  const timeoutRef = useRef<number | null>(null)

  const [permissionStatus, setPermissionStatus] = useState<'requesting' | 'granted' | 'denied' | 'unavailable'>(
    'requesting'
  )
  const [faceAligned, setFaceAligned] = useState(false)
  const [blinkStatus, setBlinkStatus] = useState('Initializing front camera & landmark detector...')
  const [progress, setProgress] = useState(10)
  const [error, setError] = useState<string | null>(null)
  const [timedOut, setTimedOut] = useState(false)

  const cleanupCamera = useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current)
      rafRef.current = null
    }
    if (timeoutRef.current !== null) {
      window.clearTimeout(timeoutRef.current)
      timeoutRef.current = null
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop())
      streamRef.current = null
    }
  }, [])

  const captureFrameAndFinish = useCallback(() => {
    if (capturedRef.current) return
    const video = videoRef.current
    if (!video || video.videoWidth === 0) return

    capturedRef.current = true
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
    const photoDataUrl = canvas.toDataURL('image/jpeg', 0.85)

    cleanupCamera()
    setProgress(100)
    setBlinkStatus('Blink verified! Live photo captured.')
    onCapture({
      photoDataUrl,
      blinkDetected: true,
      capturedAtIso: new Date().toISOString(),
    })
  }, [cleanupCamera, onCapture])

  const startSession = useCallback(async () => {
    cleanupCamera()
    capturedRef.current = false
    blinkStateRef.current = INITIAL_BLINK_STATE
    setTimedOut(false)
    setError(null)
    setFaceAligned(false)
    setProgress(15)
    setPermissionStatus('requesting')
    setBlinkStatus('Requesting front camera permission...')

    if (!window.isSecureContext && window.location.hostname !== 'localhost' && window.location.hostname !== '127.0.0.1') {
      setPermissionStatus('unavailable')
      setError('Camera access requires HTTPS on mobile and remote browsers.')
      return
    }

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setPermissionStatus('unavailable')
      setError('Camera API is unavailable on this browser.')
      return
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      })
      streamRef.current = stream
      setPermissionStatus('granted')
      setProgress(35)
      setBlinkStatus('Loading MediaPipe Face Landmarker...')

      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play()
      }

      if (!landmarkerRef.current) {
        const vision = await FilesetResolver.forVisionTasks(
          'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@latest/wasm'
        )
        landmarkerRef.current = await FaceLandmarker.createFromOptions(vision, {
          baseOptions: {
            modelAssetPath:
              'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task',
            delegate: 'GPU',
          },
          runningMode: 'VIDEO',
          numFaces: 1,
        })
      }

      setProgress(50)
      setBlinkStatus('Position your face inside the oval.')

      timeoutRef.current = window.setTimeout(() => {
        if (!capturedRef.current) {
          cleanupCamera()
          setTimedOut(true)
          setBlinkStatus('Blink detection timed out. Please retry.')
        }
      }, TIMEOUT_MS)

      let lastVideoTime = -1
      const tick = () => {
        if (capturedRef.current) return
        const video = videoRef.current
        const landmarker = landmarkerRef.current
        if (!video || !landmarker || video.readyState < 2) {
          rafRef.current = requestAnimationFrame(tick)
          return
        }

        if (video.currentTime !== lastVideoTime) {
          lastVideoTime = video.currentTime
          const result = landmarker.detectForVideo(video, performance.now())
          const landmarks = result.faceLandmarks?.[0]

          if (!landmarks) {
            setFaceAligned(false)
            blinkStateRef.current = INITIAL_BLINK_STATE
            setProgress(50)
            setBlinkStatus('No face detected. Position your face inside the oval.')
          } else {
            const aligned = isFaceAlignedInOval(landmarks)
            setFaceAligned(aligned)
            const ear = computeAverageEar(landmarks)
            if (!aligned || ear === null) {
              blinkStateRef.current = INITIAL_BLINK_STATE
              setProgress(55)
              setBlinkStatus('Position your face inside the oval.')
            } else {
              const next = advanceBlinkStateMachine(blinkStateRef.current, ear, aligned)
              blinkStateRef.current = next
              if (next.stage === 'eyes_open') {
                setProgress(70)
                setBlinkStatus('Face aligned. Blink once to capture your photo.')
              } else if (next.stage === 'eyes_closed') {
                setProgress(88)
                setBlinkStatus('Blink in progress... reopen eyes to capture.')
              } else if (next.stage === 'blink_confirmed') {
                captureFrameAndFinish()
                return
              }
            }
          }
        }
        rafRef.current = requestAnimationFrame(tick)
      }

      rafRef.current = requestAnimationFrame(tick)
    } catch (err) {
      cleanupCamera()
      const msg = err instanceof Error ? err.message : 'Camera initialization failed.'
      if (msg.toLowerCase().includes('permission') || msg.toLowerCase().includes('denied') || msg.toLowerCase().includes('notallowed')) {
        setPermissionStatus('denied')
        setError('Camera permission denied. Enable camera access in browser settings or use manual review.')
      } else {
        setPermissionStatus('unavailable')
        setError(`Camera unavailable: ${msg}`)
      }
    }
  }, [captureFrameAndFinish, cleanupCamera])

  useEffect(() => {
    if (autoStart) {
      startSession()
    }
    return () => {
      cleanupCamera()
    }
  }, [autoStart, cleanupCamera, startSession])

  return (
    <div className="rounded-xl border border-slate-200 bg-slate-950 text-white p-4 space-y-3">
      <div className="flex items-center justify-between text-xs">
        <span className="inline-flex items-center gap-1.5 font-semibold text-blue-300">
          <Camera className="h-4 w-4" />
          Blink-to-Capture Verification
        </span>
        {onCancel && (
          <button
            type="button"
            onClick={() => {
              cleanupCamera()
              onCancel()
            }}
            className="rounded p-1 text-slate-400 hover:text-white cursor-pointer"
            aria-label="Close camera"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Status Badges */}
      <div className="flex flex-wrap gap-2 text-[11px]">
        <span className="rounded-full bg-slate-800 px-2.5 py-0.5 text-slate-200">
          Camera: {permissionStatus}
        </span>
        <span
          className={`rounded-full px-2.5 py-0.5 font-semibold ${
            faceAligned ? 'bg-emerald-900/70 text-emerald-300' : 'bg-amber-900/60 text-amber-200'
          }`}
        >
          {faceAligned ? 'Face Aligned' : 'Align Face in Oval'}
        </span>
      </div>

      {/* Live Preview + Oval Guide */}
      <div className="relative mx-auto w-full max-w-xs aspect-[3/4] rounded-xl overflow-hidden bg-black border border-slate-800">
        <video
          ref={videoRef}
          autoPlay
          playsInline
          muted
          className="h-full w-full object-cover scale-x-[-1]"
        />
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
          <div
            className={`w-48 h-64 rounded-[50%] border-2 transition-colors ${
              faceAligned ? 'border-emerald-400 shadow-[0_0_0_9999px_rgba(0,0,0,0.45)]' : 'border-white/75 shadow-[0_0_0_9999px_rgba(0,0,0,0.55)]'
            }`}
          />
        </div>
      </div>

      {/* Progress & Guidance */}
      <div className="space-y-1.5">
        <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
          <div
            className="h-full bg-emerald-500 transition-all duration-200"
            style={{ width: `${progress}%` }}
          />
        </div>
        <p className="text-xs font-medium text-center text-slate-100">{blinkStatus}</p>
        <p className="text-[11px] text-center text-slate-400">
          Position your face inside the oval. Blink once to capture automatically—no button needed.
        </p>
      </div>

      {(error || timedOut) && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-950/60 p-3 text-xs text-amber-200 space-y-2">
          <div className="flex items-start gap-2">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" />
            <span>{error || 'Blink detection timed out before a valid blink completed.'}</span>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={startSession}
              className="inline-flex items-center gap-1 rounded bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700 cursor-pointer"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry Camera
            </button>
            {onFallbackManual && (
              <button
                type="button"
                onClick={() => {
                  cleanupCamera()
                  onFallbackManual()
                }}
                className="inline-flex items-center gap-1 rounded border border-slate-600 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700 cursor-pointer"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Submit for Manual Review
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

