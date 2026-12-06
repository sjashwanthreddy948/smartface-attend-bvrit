# Vercel Deployment Guide (`VERCEL_DEPLOYMENT.md`)

## Single-Project Deployment (Root `vercel.json`)
- **Root Directory:** `.`
- **Framework Preset:** `Vite`
- **Build & Routing:** Configured in `vercel.json` (`frontend/dist` static SPA + `/api/*` -> `api/index.py` FastAPI serverless function).
- **Required Vercel Environment Variables:**
  - `DATABASE_URL` = Supabase PostgreSQL Transaction Pooler URI (`port 6543`)
  - `SUPABASE_URL` = Supabase Project URL
  - `SUPABASE_SERVICE_ROLE_KEY` = Supabase server-side secret key (never prefix with `VITE_`)
  - `APP_ENV` = `production`
  - `JWT_SECRET_KEY` = Long random secret
  - `COOKIE_SECURE` = `true`
  - `REQUIRE_STUDENT_OTP` = `true` (with `EMAIL_PROVIDER=smtp` and BVRIT SMTP credentials)
- **Serverless Note:** Vercel Serverless Functions do not support persistent WebSockets (`WS /api/v1/ws/live-attendance`); `LiveAttendancePage.tsx` provides REST snapshot/refresh fallback. For persistent WebSockets, host `backend/` on Render/Railway using `backend/Dockerfile`.
