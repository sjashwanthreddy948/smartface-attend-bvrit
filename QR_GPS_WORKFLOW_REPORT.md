# QR + Fresh GPS Workflow Report (`QR_GPS_WORKFLOW_REPORT.md`)

## 1. Root Cause
- Attendance previously relied on manual session selection and manual GPS capture without signed session QR challenges or fresh-location timestamp validation.

## 2. Files Changed
- `backend/app/api/v1/qr_sessions.py` — Implemented HMAC-SHA256 signed QR challenge generation (`POST /api/v1/sessions/{session_id}/qr-challenge`, default 10s expiry, configurable 5–120s) and `POST /api/v1/student/qr/validate-and-mark` enforcing signature, expiration, challenge single-use per student, fresh GPS timestamp (`<= 45s`), GPS accuracy threshold (`Technical failure` retry prompt on poor accuracy), and building polygon validation.
- `frontend/src/components/sessions/SessionQrModal.tsx` & `frontend/src/pages/SessionsPage.tsx` — Added auto-rotating HOD/Faculty QR projector modal.
- `frontend/src/pages/StudentPortalPages.tsx` — Added `Html5Qrcode` QR scanner -> immediate fresh GPS (`maximumAge: 0`) -> preflight geofence check -> automatic `BlinkCaptureCamera` launch.

## 3. Limitations Documented
- Building GPS verifies approximate building-level presence only and cannot distinguish a seminar hall from a nearby corridor or washroom. The UI never claims `"Seminar hall verified"` from GPS alone.

## 4. Tests Executed
- `test_qr_gps_checkpoints_and_ble_workflow` in `backend/tests/test_qr_gps_checkpoints_ble.py`: **PASSED** (invalid signature 401, stale GPS `Technical failure`, poor accuracy `Technical failure`, outside building `Rejected`, preflight `requires_blink_camera: true`, submit `Accepted`, challenge reuse 409).

