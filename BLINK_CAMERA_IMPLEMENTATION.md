# Blink-to-Capture Camera Implementation (`BLINK_CAMERA_IMPLEMENTATION.md`)

## 1. Root Cause
- The earlier student attendance page had no facial landmark or blink detection—only a manual camera open/capture button—and did not enforce face alignment or automatic capture on blink.

## 2. Files Changed
- `frontend/src/lib/blinkDetection.ts` — Pure Eye Aspect Ratio (EAR) calculation (`computeEyeAspectRatio`, `computeAverageEar`), oval face-alignment check (`isFaceAlignedInOval`), and multi-frame state machine (`advanceBlinkStateMachine`: `waiting_for_open` -> `eyes_open` -> `eyes_closed` -> `blink_confirmed`).
- `frontend/src/components/camera/BlinkCaptureCamera.tsx` — Live front-camera component (`getUserMedia` with `facingMode: 'user'`) + `@mediapipe/tasks-vision` `FaceLandmarker`:
  - Renders oval face alignment overlay and live status (`"Position your face inside the oval."` / `"Blink once to capture your photo."`).
  - Automatically captures a single frame once a valid blink completes, then immediately stops all camera tracks.
  - Enforces 25s timeout, retry button, HTTPS check, denied/unavailable camera handling, and manual review fallback.

## 3. Limitations & Safeguards
- Blink detection alone is **not** sufficient to prove liveness against all presentation attacks (e.g., video replays). Additional anti-spoofing requires configuring an approved external liveness provider.

