# Production Verification Checklist (`PRODUCTION_VERIFICATION.md`)

| Check | Status | Notes |
|---|---|---|
| Automated Backend Suite (`21 tests`) | **PASS** | Verified locally via `pytest`. |
| Frontend TypeScript & Vite Build | **PASS** | Verified locally via `tsc -b && vite build`. |
| Security Headers & CORS | **PASS** | Verified via `test_security_headers_and_otp_default_enforcement`. |
| Supabase SQL Migrations & RLS | **PARTIAL** | SQL files authored; requires applying in live Supabase SQL Editor with `DATABASE_URL`. |
| Live Vercel HTTPS & Persistence | **BLOCKED** | Requires pushing final commits (`git push origin main`) and setting `DATABASE_URL` / `APP_ENV=production` in Vercel. |
| Institutional Email OTP & Biometric SDK | **BLOCKED** | Requires BVRIT SMTP credentials and approved biometric SDK provider. |
