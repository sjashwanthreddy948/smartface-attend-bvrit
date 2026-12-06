# Database Schema (`DATABASE_SCHEMA.md`)

All timestamps are stored in **UTC (`TIMESTAMPTZ`)** and converted to **`Asia/Kolkata` (IST)** for display.

## Relational Tables (`supabase/migrations/001_initial_schema.sql`)
1. `branches` — College branches (`code` UNIQUE, `name`).
2. `academic_years` — Academic year labels (`year_label` UNIQUE).
3. `sections` — `(branch_id, academic_year_id, name)` UNIQUE.
4. `users` — Staff/System accounts (`email` UNIQUE, `role` in `hod`, `admin`, `faculty`, `student`).
5. `hod_profiles` — HOD department metadata (`user_id` UNIQUE FK -> `users`).
6. `students` — PII-minimized student roster (`roll_number` UNIQUE, `college_email` UNIQUE matching `^[a-z0-9]+@bvrit\.ac\.in$`).
7. `student_face_profiles` — Protected biometric status, consent timestamp, and `photograph_ref` (`student_id` UNIQUE FK -> `students`).
8. `buildings` — Campus geofence polygons (`code` UNIQUE, `coordinates` JSONB, `validation_status`).
9. `geofence_zones` — Seminar halls & BLE beacon metadata (`building_id` FK -> `buildings`).
10. `attendance_sessions` — CRT sessions (`session_code` UNIQUE, `end_time > start_time` CHECK, `building_id` FK).
11. `qr_challenges` — Short-lived signed challenges (`challenge_id` UNIQUE, `expiry_seconds` 5–120).
12. `attendance_records` — Accepted/Pending/Failed/Excused attendance (`UNIQUE (student_id, session_id)`, `ON DELETE RESTRICT` preserves history).
13. `attendance_checkpoints` — Random QR checkpoint scans (`UNIQUE (student_id, challenge_id)` prevents replay).
14. `verification_attempts` — Full attempt telemetry for anomaly review.
15. `audit_logs` — Immutable audit trail (HOD read-only via RLS).
16. `system_settings` — Runtime configuration store.
17. `notification_logs` — OTP/alert delivery status logs (never stores OTPs).
18. `smartface_docs` — Active JSONB compatibility store used by `AsyncPostgresDatabase` during live cutover.
