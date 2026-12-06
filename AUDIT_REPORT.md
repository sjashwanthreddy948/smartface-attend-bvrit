# Project Audit Report (`AUDIT_REPORT.md`)

**Project:** SmartFace Attend – BVRIT  
**Audit Date:** 2026-12-06 (IST)  
**Scope:** Full-stack inspection of `frontend/`, `backend/`, `api/`, `.gitignore`, environment templates, and test suite.

---

## Executive Summary
The core application (6 BVRIT campus geofences + 4 seminar halls, student CSV/Excel/PDF import, MediaPipe EAR blink-to-capture camera, HMAC-SHA256 rotating QR challenges, fresh GPS validation, random checkpoints, HOD Intelligence Dashboard, Review Centre, Analytics, and CSV/Excel exports) is implemented and passing **20/20** backend unit/integration tests. However, the audit identified **2 Critical**, **3 High**, and **3 Medium** issues that must be resolved for production readiness.

---

## Findings by Severity

### Critical
| ID | Area | Finding | Remediation |
|---|---|---|---|
| **C1** | Database & Persistence | No Supabase SQL migrations (`supabase/migrations/`), relational schema constraints, or Row Level Security (RLS) policies existed yet; without `DATABASE_URL` or `MONGODB_URI`, dev mode falls back to non-persistent `mongomock-motor`. | Create relational PostgreSQL migrations (`001_initial_schema.sql`, `002_rls_policies.sql`) for all 17 core tables with FKs, unique constraints, indexes, and strict RLS; keep `postgres_adapter.py` for zero-downtime compatibility until native SQL queries are cut over. |
| **C2** | Student Authentication | `REQUIRE_STUDENT_OTP` defaulted to `False` in `backend/app/core/config.py`, allowing direct roll-number login without email ownership verification. | Restore `REQUIRE_STUDENT_OTP: bool = True` as the secure default in `config.py` and `.env.example`; require `EMAIL_PROVIDER=smtp` (or `dev_console` in dev only) for production student verification. |

### High
| ID | Area | Finding | Remediation |
|---|---|---|---|
| **H1** | Backend Security Headers | `backend/app/main.py` did not attach HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control: no-store` on auth/sensitive endpoints). | Add security headers middleware in `backend/app/main.py`. |
| **H2** | CORS Hardening | `CORSMiddleware` used `allow_methods=["*"]` and `allow_headers=["*"]`. | Restrict to explicit HTTP methods and headers. |
| **H3** | Supabase Env Hygiene | `.env.example` templates lacked `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `DATABASE_URL`. | Update `backend/.env.example` and `frontend/.env.example` while ensuring `SUPABASE_SERVICE_ROLE_KEY` is never prefixed with `VITE_`. |

### Medium
| ID | Area | Finding | Remediation |
|---|---|---|---|
| **M1** | Serverless WebSockets | Vercel Python Serverless does not support persistent `WS /api/v1/ws/live-attendance` connections. | Document clearly in `VERCEL_DEPLOYMENT.md`; `LiveAttendancePage.tsx` uses REST polling/manual refresh fallback cleanly. |
| **M2** | External Integrations | Institutional SMTP (`EMAIL_PROVIDER`), biometric face/liveness SDK (`FACE_VERIFICATION_PROVIDER`), and physical BLE beacons are unconfigured. | Explicitly mark as `BLOCKED` on external credentials/hardware; never fabricate verification results. |
| **M3** | Frontend Chunk Size | Vite bundle (`1.22 MB` JS) triggers chunk size warning due to Leaflet + MediaPipe + Html5Qrcode. | Documented; non-blocking for production build (`tsc -b && vite build` passes with 0 errors). |
