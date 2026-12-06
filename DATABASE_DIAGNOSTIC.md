# Database Diagnostic Report (`DATABASE_DIAGNOSTIC.md`)

## 1. Root Cause of Student Lookup & Restart Persistence Failures
- `backend/.env` currently contains the placeholder `MONGODB_URI="mongodb+srv://REPLACE_WITH_USER:..."` copied from `.env.example`.
- Because `settings.is_mongodb_configured` evaluates to `False` when `REPLACE_WITH` is present and `APP_ENV="development"`, `connect_to_mongo()` in `backend/app/db/mongodb.py` falls back to `AsyncMongoMockClient` (`in_memory_dev_fallback`).
- As a result:
  1. Every backend restart wipes the in-memory `students`, `attendance_sessions`, and `attendance_records` collections.
  2. Student login (`POST /api/v1/auth/student/request-otp`) fails with `Roll number ... is not registered` after a restart until records are re-imported into persistent MongoDB Atlas.
- `backend/private_data/AIML_ID_CARDS_Proof.pdf` was also not yet placed on disk in `backend/private_data/`.

## 2. Files Changed
- `backend/app/api/v1/health.py` — Added `GET /api/v1/health/db-diagnostic` reporting `database_mode`, `persistent_storage`, `database_name`, `students_indexes`, collection counts, and an explicit non-persistence warning when in-memory fallback is active (without exposing credentials).
- `backend/app/db/mongodb.py` — Added upfront unique/query indexes for `qr_challenges`, `qr_checkpoint_records`, and `ble_beacons` alongside `students.roll_number` and `students.college_email`.
- `.gitignore` — Added `backend/private_data/` so student ID-card PDFs are never committed.

## 3. External Configuration Required for Persistent MongoDB Atlas
1. Set a real Atlas connection string in `backend/.env`:
   ```env
   MONGODB_URI="mongodb+srv://<user>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority"
   MONGODB_DB_NAME="smartface_bvrit"
   ```
2. For production, set `APP_ENV="production"` (which refuses to start without a valid `MONGODB_URI`).
3. Verify persistence via `GET /api/v1/health/db-diagnostic` (`"persistent_storage": true`).

