/**
 * Calibrated Eye Aspect Ratio (EAR) & Blink-to-Capture State Machine.
 * Requires a genuine OPEN -> CLOSED -> REOPENED sequence across multiple frames.
 */

export interface Point2D {
  x: number
  y: number
}

export type BlinkStage = 'waiting_for_open' | 'eyes_open' | 'eyes_closed' | 'blink_confirmed'

export interface BlinkState {
  stage: BlinkStage
  openFrames: number
  closedFrames: number
  reopenFrames: number
}

export const INITIAL_BLINK_STATE: BlinkState = {
  stage: 'waiting_for_open',
  openFrames: 0,
  closedFrames: 0,
  reopenFrames: 0,
}

// MediaPipe FaceLandmarker 468/478 landmark indices for 6-point EAR
export const LEFT_EYE_EAR_INDICES = [33, 160, 158, 133, 153, 144] as const
export const RIGHT_EYE_EAR_INDICES = [362, 385, 387, 263, 373, 380] as const

export const EAR_OPEN_THRESHOLD = 0.23
export const EAR_CLOSED_THRESHOLD = 0.185

function dist(a: Point2D, b: Point2D): number {
  return Math.hypot(a.x - b.x, a.y - b.y)
}

export function computeEyeAspectRatio(pts: readonly [Point2D, Point2D, Point2D, Point2D, Point2D, Point2D]): number {
  const v1 = dist(pts[1], pts[5])
  const v2 = dist(pts[2], pts[4])
  const h = dist(pts[0], pts[3])
  if (h <= 1e-6) return 0
  return (v1 + v2) / (2.0 * h)
}

export function computeAverageEar(landmarks: Point2D[]): number | null {
  if (landmarks.length < 390) return null
  const left = LEFT_EYE_EAR_INDICES.map((i) => landmarks[i]) as [Point2D, Point2D, Point2D, Point2D, Point2D, Point2D]
  const right = RIGHT_EYE_EAR_INDICES.map((i) => landmarks[i]) as [Point2D, Point2D, Point2D, Point2D, Point2D, Point2D]
  return (computeEyeAspectRatio(left) + computeEyeAspectRatio(right)) / 2.0
}

export function isFaceAlignedInOval(landmarks: Point2D[]): boolean {
  if (landmarks.length < 400) return false
  // Nose tip ~ index 1, left cheek ~ 234, right cheek ~ 454, forehead ~ 10, chin ~ 152
  const nose = landmarks[1]
  const leftCheek = landmarks[234]
  const rightCheek = landmarks[454]
  const faceWidth = Math.abs(rightCheek.x - leftCheek.x)
  const centerOk = nose.x >= 0.32 && nose.x <= 0.68 && nose.y >= 0.25 && nose.y <= 0.72
  const sizeOk = faceWidth >= 0.16 && faceWidth <= 0.65
  return centerOk && sizeOk
}

export function advanceBlinkStateMachine(
  prev: BlinkState,
  ear: number,
  aligned: boolean
): BlinkState {
  if (!aligned) {
    return INITIAL_BLINK_STATE
  }
  if (prev.stage === 'blink_confirmed') {
    return prev
  }

  if (prev.stage === 'waiting_for_open') {
    if (ear >= EAR_OPEN_THRESHOLD) {
      const openFrames = prev.openFrames + 1
      return {
        stage: openFrames >= 2 ? 'eyes_open' : 'waiting_for_open',
        openFrames,
        closedFrames: 0,
        reopenFrames: 0,
      }
    }
    return { ...prev, openFrames: 0 }
  }

  if (prev.stage === 'eyes_open') {
    if (ear <= EAR_CLOSED_THRESHOLD) {
      return {
        stage: 'eyes_closed',
        openFrames: prev.openFrames,
        closedFrames: 1,
        reopenFrames: 0,
      }
    }
    return prev
  }

  if (prev.stage === 'eyes_closed') {
    if (ear <= EAR_CLOSED_THRESHOLD) {
      const closedFrames = prev.closedFrames + 1
      // If eyes stay shut for too long (>30 frames), reset so prolonged closure doesn't false-trigger
      if (closedFrames > 30) {
        return INITIAL_BLINK_STATE
      }
      return { ...prev, closedFrames }
    }
    if (ear >= EAR_OPEN_THRESHOLD) {
      const reopenFrames = prev.reopenFrames + 1
      if (reopenFrames >= 1 && prev.closedFrames >= 1) {
        return {
          stage: 'blink_confirmed',
          openFrames: prev.openFrames,
          closedFrames: prev.closedFrames,
          reopenFrames,
        }
      }
      return { ...prev, reopenFrames }
    }
  }

  return prev
}

