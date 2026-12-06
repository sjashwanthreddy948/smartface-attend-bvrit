# Supabase Setup Guide (`SUPABASE_SETUP.md`)

## 1. Create Supabase Project
1. Sign in at https://supabase.com and create a project (e.g., `smartface-bvrit`).
2. Under **Project Settings → API**, note:
   - `Project URL` (`SUPABASE_URL` / `VITE_SUPABASE_URL`)
   - `anon` / `publishable` key (`VITE_SUPABASE_ANON_KEY` — safe for frontend)
   - `service_role` / `secret` key (`SUPABASE_SERVICE_ROLE_KEY` — **backend only**, never expose in `VITE_*`)
3. Under **Project Settings → Database → Connection string → URI**, select **Transaction pooler (port 6543)** and copy `DATABASE_URL` (`postgresql://postgres.<ref>:<password>@...pooler.supabase.com:6543/postgres`).

## 2. Run SQL Migrations
In **Supabase Dashboard → SQL Editor**, run in order:
1. `supabase/migrations/001_initial_schema.sql`
2. `supabase/migrations/002_rls_policies.sql`

## 3. Configure Environment Variables
- **Backend / Vercel:** Set `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `APP_ENV=production`, `JWT_SECRET_KEY`.
- **Frontend (optional Supabase Auth/Client):** `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`.

## 4. Verify Persistence
Open `GET /api/v1/health/db-diagnostic` and confirm:
```json
{
  "database_mode": "supabase_postgres",
  "persistent_storage": true,
  "supabase_postgres_configured": true
}
```
