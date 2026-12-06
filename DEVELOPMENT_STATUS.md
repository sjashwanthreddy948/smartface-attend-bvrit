# Development Status – SmartFace Attend – BVRIT

Last Updated: 2026-12-05 (IST)

## Completed

### Phase 1: Project Foundation
- [x] Organized `backend/` (FastAPI, Pydantic, Motor, PyJWT) and `frontend/` (React, TypeScript, Vite, Tailwind CSS, Framer Motion, Lucide, React Router) structure.
- [x] Environment templates (`backend/.env.example`, `frontend/.env.example`) and `.gitignore`.
- [x] MongoDB Atlas connection manager with explicit development in-memory fallback (`mongomock-motor`) and upfront collection indexes.
- [x] Role-based access control (`hod`, `student`, `faculty` reserved, `admin`), PBKDF2-SHA256 password hashing, HTTP-only cookie + Bearer JWT sessions, and immutable `audit_logs`.
- [x] UTC storage with `Asia/Kolkata` (IST) presentation utilities.
- [x] Responsive HOD application shell (`AppShell.tsx`) and `OverviewPage.tsx` displaying live backend health (no fabricated statistics).

### Phase 2: BVRIT Campus Geofence Map
- [x] Exact provisional coordinates seeded for all 6 BVRIT blocks (`ELN`, `VISHWESHWARAYYA`, `APJ_ABDUL_KALAM`, `ARYABHATTA`, `BHASKARA`, `CIVIL`) with `Needs validation` status.
- [x] Seeded 4 indoor seminar hall sub-zones (`ELN Seminar Hall 1/2`, `Aryabhatta Seminar Hall 1/2`) with extensible BLE/Wi-Fi metadata placeholders.
- [x] Interactive Leaflet map (`CampusMap.tsx`) with distinct building colors, permanent labels, OpenStreetMap + configurable Satellite tile toggle, draggable vertex editing, add/delete vertex, add new building, and enable/disable controls.
- [x] Server-side ray-casting point-in-polygon, self-intersection & overlap detection, GeoJSON `[lng, lat]` conversion, GPS accuracy threshold evaluation, and JSON import/export.
- [x] Automated backend tests (`pytest -v`: 8 passed) and frontend production build (`tsc -b && vite build`).

### Phase 3: Student Database & Import
- [x] Student schema (`students`, `student_imports`, `student_import_previews`) with unique `roll_number` and `college_email` indexes.
- [x] CSV and Excel (`.xlsx` via `openpyxl`) import preview, duplicate roll-number detection, strict `rollnumber@bvrit.ac.in` email validation, and stripping of disallowed PII columns.
- [x] Import commit, history, and full batch rollback (`POST /api/v1/students/import/{batch_id}/rollback`).
- [x] Manual authorized student creation, bulk updates, missing-info & missing-photo quality reports, and protected JPEG/PNG photograph upload.
- [x] Frontend `StudentsPage.tsx` wired into HOD navigation.
- [x] Automated backend tests (`pytest -v`: 11 passed).

### Phase 4: Strict Student Authentication & Student Portal
- [x] Sliding-window rate limiting on login attempts and OTP requests (`rate_limit.py`).
- [x] Pluggable institutional email OTP adapter (`smtp`, `dev_console` in dev only, or `unconfigured` which refuses to fake delivery in production).
- [x] Hashed 6-digit OTP verification (`POST /api/v1/auth/student/request-otp`, `/verify-otp`) issuing student-scoped HTTP-only cookie + JWT sessions.
- [x] Student-scoped endpoints (`/api/v1/student/profile`, `/correction-requests`) with strict RBAC isolation from HOD endpoints.
- [x] Mobile-friendly `StudentShell.tsx` and portal pages (`Home`, `Mark Attendance`, `Attendance History`, `Profile`, `Help`).

### Phase 5: CRT Session Management & Attendance Engine
- [x] CRT session CRUD (`POST/GET /api/v1/sessions`), activate, close, and audited reopen (`POST /api/v1/sessions/{id}/reopen`).
- [x] Server-enforced attendance marking (`POST /api/v1/student/sessions/{id}/mark-attendance`) with UTC server timestamps, building polygon verification, GPS accuracy thresholds, and duplicate prevention.
- [x] Modular biometric face/liveness adapter (`biometric_adapter.py`) and explainable multi-signal anomaly engine (`anomaly_engine.py`).
- [x] HOD `SessionsPage.tsx` and Student `StudentMarkAttendancePage` / `StudentHistoryPage`.

### Phase 6: HOD Attendance Intelligence Dashboard, Analytics & Reports
- [x] Real-time WebSocket broadcaster (`realtime.py`, `WS /api/v1/ws/live-attendance`) and live snapshot (`GET /api/v1/dashboard/live`) wired to `LiveAttendancePage.tsx`.
- [x] HOD Summary Cards (`GET /api/v1/dashboard/summary`) wired to `OverviewPage.tsx` with real MongoDB counts (no fabricated statistics).
- [x] Missing Student Intelligence (`GET /api/v1/dashboard/missing-students`) with active-session `Pending` safeguard, closed-session `Absent` classification, provisional toggle, and repeated-absence analysis (`MissingStudentsPage.tsx`).
- [x] Explainable Suspicious Attempts view (`SuspiciousAttemptsPage.tsx`) and auditable HOD Review Centre (`ReviewCentrePage.tsx`) with decision history and student correction-request review.
- [x] Multi-dimensional Analytics (`AnalyticsPage.tsx`), CSV/Excel/Print Reporting Centre (`ReportsPage.tsx`), System Settings (`SettingsPage.tsx`), and Immutable Audit Logs (`AuditLogsPage.tsx`).

### Phase 7: End-to-End Verification & Deployment Readiness
- [x] Automated backend test suite covering auth, RBAC isolation, geofences, students/import, sessions/attendance, WebSocket, missing students, review centre, analytics, and CSV/Excel exports (`pytest -v`: 14 passed).
- [x] Frontend TypeScript & Vite production build (`tsc -b && vite build`).
- [x] Independent frontend/backend deployment documentation in `README.md` and `API_DOCS.md`.

## External Integrations Requiring Institutional Configuration
- **MongoDB Atlas:** Configure `MONGODB_URI` in `backend/.env` (`APP_ENV=production` refuses in-memory fallback).
- **Institutional Email OTP:** Configure `EMAIL_PROVIDER=smtp` and BVRIT SMTP credentials in `backend/.env`.
- **Biometric Face/Liveness:** Configure an approved biometric provider after institutional authorization and student consent.
- **Indoor Seminar Hall Proximity:** Deploy authorized BLE beacons or managed Wi-Fi BSSIDs for hall-level disambiguation.


## Updated Master Plan (Phases A–I)
- [x] **Phase A:** DB diagnostic endpoint (`/api/v1/health/db-diagnostic`), upfront indexes, and `backend/private_data/` added to `.gitignore`.
- [x] **Phase B:** PyMuPDF PDF extraction (`pdf_student_extractor.py`) + `/api/v1/students/import/pdf-preview` + idempotent commit & embedded photo mapping (`AIML_ID_CARDS_Proof.pdf` ready).
- [x] **Phase C:** Full 6-case student login test matrix verified.
- [x] **Phase D & E:** MediaPipe Face Landmarker + calibrated EAR blink-to-capture camera (`BlinkCaptureCamera.tsx`) and strict biometric adapter (`biometric_adapter.py`).
- [x] **Phase F & G:** HMAC-SHA256 signed rotating QR challenges (`SessionQrModal.tsx`), `Html5Qrcode` scanner, fresh GPS check, automatic blink camera launch, and random QR checkpoints (`qr_sessions.py`).
- [x] **Phase H & I:** Configurable seminar hall BLE beacon registry, updated HOD dashboard metrics, 18/18 passing backend tests, frontend build, and all required markdown reports.
