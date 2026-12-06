# SmartFace Attend – BVRIT | API Documentation (v1)

Base path: `/api/v1` (Swagger UI available at `/docs` when running FastAPI).

## 1. Health
- `GET /api/v1/health` — Returns service health, `database_mode` (`atlas` or `in_memory_dev_fallback`), `email_provider` status, UTC & `Asia/Kolkata` server timestamps, and collection counts.

## 2. Authentication
- `POST /api/v1/auth/login` — Authenticates provisioned HOD or System Admin accounts; sets HTTP-only session cookie (`smartface_session`) and returns bearer token.
- `POST /api/v1/auth/logout` — Clears session cookie.
- `GET /api/v1/auth/me` — Returns current authenticated user profile.
- `POST /api/v1/auth/student/validate-email` — Validates strict `ROLLNUMBER@bvrit.ac.in` format, rejects non-`bvrit.ac.in` domains, checks registered student DB, and reports email OTP provider readiness.
- `POST /api/v1/auth/student/request-otp` — Rate-limited 6-digit OTP issuance for pre-registered `@bvrit.ac.in` students via configured email adapter.
- `POST /api/v1/auth/student/verify-otp` — Verifies hashed OTP and issues a student-scoped session.

## 5. Student Portal (Student Role Only)
- `GET /api/v1/student/profile` — Returns only the authenticated student's own record.
- `GET /api/v1/student/correction-requests` — Lists only the authenticated student's correction requests.
- `POST /api/v1/student/correction-requests` — Submits an attendance correction request for HOD review.

## 3. BVRIT Campus Geofences
- `GET /api/v1/geofences/buildings` — Lists all campus buildings with Leaflet `[lat, lng]` coordinates, GeoJSON `[lng, lat]` polygons, geometry validation (`has_self_intersection`, `overlapping_building_codes`), and indoor seminar halls.
- `POST /api/v1/geofences/buildings` — *(HOD/Admin)* Create a new campus building polygon (audit logged).
- `PATCH /api/v1/geofences/buildings/{building_id}` — *(HOD/Admin)* Update polygon vertices, color, enabled flag, `validation_status` (`Draft`, `Needs validation`, `Verified`, `Active`), or notes. Blocks activating self-intersecting polygons.
- `POST /api/v1/geofences/buildings/{building_id}/seminar-halls` — *(HOD/Admin)* Add an indoor seminar hall sub-zone.
- `DELETE /api/v1/geofences/seminar-halls/{hall_id}` — *(HOD/Admin)* Remove a seminar hall sub-zone.
- `POST /api/v1/geofences/test-coordinate` — Evaluates `[lat, lng]` and optional `accuracy_meters` against campus polygons and GPS accuracy thresholds (`35m` target, `75m` max).
- `GET /api/v1/geofences/export` — *(HOD/Admin)* Export all campus buildings in Leaflet + GeoJSON formats.
- `POST /api/v1/geofences/import` — *(HOD/Admin)* Import geofence JSON buildings.

## 4. Student Database & Import (HOD/Admin)
- `GET /api/v1/students` — Filterable list of registered students (`branch`, `academic_year`, `section`, `enrollment_status`, `search`).
- `POST /api/v1/students` — Register a single student with auto-generated/validated `rollnumber@bvrit.ac.in`.
- `PATCH /api/v1/students/{student_id}` — Update student details.
- `POST /api/v1/students/bulk-update` — Bulk update branch, year, section, or status.
- `POST /api/v1/students/import/preview` — Parse & validate `.csv` or `.xlsx` roster before committing.
- `POST /api/v1/students/import/commit` — Commit previewed batch and store rollback metadata.
- `GET /api/v1/students/import/history` — List import batches.
- `POST /api/v1/students/import/{batch_id}/rollback` — Roll back an import batch.
- `GET /api/v1/students/reports/quality` — Missing-information and missing-photograph reports.
- `POST /api/v1/students/{student_id}/photo` — Upload JPEG/PNG reference photo (max 2MB).
- `GET /api/v1/students/{student_id}/photo` — Retrieve protected student photograph.


## Student Portal & Attendance (Phases 4–5)
- `POST /api/v1/auth/student/request-otp` — Request 6-digit OTP for registered `@bvrit.ac.in` student email (rate-limited).
- `POST /api/v1/auth/student/verify-otp` — Verify OTP and issue student-scoped HTTP-only cookie + JWT.
- `GET /api/v1/student/profile` — Authenticated student's own profile.
- `GET /api/v1/student/sessions/active` — Active CRT sessions eligible for the student.
- `POST /api/v1/student/sessions/{session_id}/mark-attendance` — Server-verified geofenced attendance submission.
- `GET /api/v1/student/attendance-history` — Authenticated student's own attendance history.
- `GET /api/v1/student/correction-requests` & `POST /api/v1/student/correction-requests` — View/submit correction requests.

## CRT Sessions (Phase 5, HOD/Admin)
- `GET /api/v1/sessions` & `POST /api/v1/sessions` — List and create CRT sessions.
- `POST /api/v1/sessions/{session_id}/activate` — Activate a session.
- `POST /api/v1/sessions/{session_id}/close` — Close an active session.
- `POST /api/v1/sessions/{session_id}/reopen` — Audited reopen of a closed session.

## HOD Dashboard, Live Monitor, Review Centre & Reports (Phase 6, HOD/Admin)
- `WS /api/v1/ws/live-attendance` — Real-time WebSocket stream of attendance attempts and session updates.
- `GET /api/v1/dashboard/summary` — Live summary card metrics from MongoDB.
- `GET /api/v1/dashboard/live` — Active sessions, building-wise breakdown, and recent events.
- `GET /api/v1/dashboard/missing-students` — Roster vs accepted attendance comparison & repeated absence analysis.
- `GET /api/v1/dashboard/suspicious-events` — List explainable suspicious attempts.
- `POST /api/v1/dashboard/suspicious-events/{event_id}/review` — Record audited HOD review decision.
- `GET /api/v1/dashboard/suspicious-events/{event_id}/history` — Decision history for a case.
- `GET /api/v1/dashboard/correction-requests` & `POST /api/v1/dashboard/correction-requests/{req_id}/review` — Review student correction requests.
- `GET /api/v1/dashboard/analytics` — Daily/weekly/monthly, branch/year/section/building/session analytics.
- `GET /api/v1/dashboard/reports/export` — Export CSV or Excel (`.xlsx`) reports.
- `GET /api/v1/dashboard/audit-logs` — Immutable audit trail.
- `GET /api/v1/dashboard/settings` — Non-secret system & integration readiness settings.
