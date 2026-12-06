# Database Migration Report (`DATABASE_MIGRATION_REPORT.md`)

## Migration Strategy
- **Previous State:** FastAPI backend used Motor (`AsyncIOMotorDatabase`) with `mongomock-motor` in-memory fallback when `MONGODB_URI` was unset.
- **Migrated State:**
  1. Implemented `AsyncPostgresDatabase` (`backend/app/db/postgres_adapter.py`) backed by Supabase PostgreSQL (`pg8000` over SSL) storing documents in `smartface_docs (collection, doc_id, data JSONB)`.
  2. Authored full relational PostgreSQL schema (`supabase/migrations/001_initial_schema.sql`) and Row Level Security policies (`supabase/migrations/002_rls_policies.sql`) covering all 17 domain tables.
  3. Updated `backend/app/db/mongodb.py` and `backend/app/core/config.py` so `DATABASE_URL` / `SUPABASE_DB_URL` takes precedence as the primary production database (`database_mode: "supabase_postgres"`).

## Verification Status
- Adapter unit tests (`test_postgres_adapter.py`): **PASSED** (ObjectId/UTC datetime roundtrip, `$or`, `$in`, `$ne`, `$regex`, `$set`, `$inc`).
- Live Supabase SQL execution & RLS verification against a live Supabase project: **BLOCKED** until `DATABASE_URL` / `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` are supplied by the project owner.
