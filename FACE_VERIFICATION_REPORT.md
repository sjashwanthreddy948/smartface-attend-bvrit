# Face Verification & Enrollment Report (`FACE_VERIFICATION_REPORT.md`)

## 1. Root Cause
- Biometric evaluation needed explicit `enrollment_pending` vs `service_unconfigured` vs `consent_required` states tied to each authenticated student's `photograph_ref` and `face_enrollment_status`, without ever fabricating a match.

## 2. Files Changed
- `backend/app/services/biometric_adapter.py` — Updated `evaluate_biometric_verification(...)`:
  - Returns `"Face enrollment pending. Please contact the authorized administrator."` when the student has no `photograph_ref` or status is `Not enrolled` / `Pending`.
  - Returns `"Face verification service is not configured."` when `FACE_VERIFICATION_PROVIDER=unconfigured` (never fakes success).
  - Scoped strictly to the authenticated student's own enrolled record; never searches across the entire student database.
- `backend/app/models/attendance.py` & `backend/app/api/v1/student_portal.py` — Added `blink_detected` and `has_enrolled_photo` checks into attendance evaluation.

## 3. External Configuration Required
- To enable automated face matching & anti-spoofing liveness, obtain institutional approval/student consent and configure an approved biometric SDK endpoint in `FACE_VERIFICATION_PROVIDER`.

