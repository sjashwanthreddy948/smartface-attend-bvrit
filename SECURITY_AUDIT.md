# Security & Privacy Audit (`SECURITY_AUDIT.md`)

## Controls Verified
1. **Authentication & RBAC:** Student login strictly enforces `ROLLNUMBER@bvrit.ac.in`, active enrollment status, hashed 6-digit OTPs, and sliding-window rate limiting (`otp_request_limiter`, `login_attempt_limiter`, `qr_scan_limiter`). Students are blocked from all `/dashboard/*`, `/sessions/*`, `/students/*`, and `/ws/live-attendance` endpoints.
2. **Signed QR Challenges:** HMAC-SHA256 signed with `JWT_SECRET_KEY`, short expiration (default 10s), single-use per student (`qr_checkpoint_records` unique `(student_id, challenge_id)`), and zero passwords or student PII inside QR payloads.
3. **PII & Biometric Minimization:** PDF/CSV/Excel imports strip home addresses, DOB, blood groups, and parent mobile numbers. Raw blink-captured browser frames are not stored indefinitely in MongoDB. Unconfigured biometric providers never return fake success.
4. **Repository Hygiene:** `.gitignore` excludes `.env`, `backend/.env`, `frontend/.env`, `backend/uploads/`, `backend/data/`, and `backend/private_data/`.
5. **Audit Trail:** Login attempts, geofence edits, student imports/rollbacks/year-syncs, QR generation, BLE registration, review decisions, and report exports are written to immutable `audit_logs`.

