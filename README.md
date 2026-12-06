# SmartFace Attend – BVRIT

Intelligent Geofenced Attendance and Proxy Detection Platform for **B V Raju Institute of Technology (BVRIT), Narsapur, Telangana, India**.

## Architecture Overview

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, Framer Motion, Lucide Icons, React Router, Leaflet
- **Backend:** Python, FastAPI, Pydantic, PyJWT, Motor (async MongoDB Atlas driver)
- **Database:** MongoDB Atlas (`MONGODB_URI`), with an explicit development-only in-memory fallback (`mongomock-motor`) when `APP_ENV=development` and `MONGODB_URI` is not yet configured.
- **Timezone Policy:** All database timestamps are stored in **UTC** and presented in **`Asia/Kolkata` (IST)**.

## External Integrations & Prerequisites

1. **MongoDB Atlas:** Set `MONGODB_URI` in `backend/.env` for persistent production storage.
2. **Institutional Email OTP / Magic-Link Adapter (Phase 4):** Student login strictly enforces `ROLLNUMBER@bvrit.ac.in`. Sending verification codes requires configuring `EMAIL_PROVIDER` and SMTP/API credentials approved by BVRIT IT.
3. **Licensed Satellite Tiles (Optional):** Set `VITE_SATELLITE_TILE_URL` and `VITE_SATELLITE_TILE_ATTRIBUTION` in `frontend/.env` to enable satellite imagery alongside OpenStreetMap.
4. **Indoor Seminar Hall Hardware (Future):** Ordinary GPS cannot reliably distinguish indoor seminar halls (`ELN Seminar Hall 1/2`, `Aryabhatta Seminar Hall 1/2`). Sub-zones are modeled with extensible placeholders for authorized BLE beacons or managed Wi-Fi BSSIDs.

## Local Setup

### 1. Backend (FastAPI)

```powershell
cd backend
copy .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Run backend tests:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### 2. Frontend (React + Vite)

```powershell
cd frontend
copy .env.example .env
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173`.

### Default Development Bootstrap Accounts

Defined in `backend/app/core/config.py` (override immediately via `backend/.env` before deployment):
- **HOD (AIML):** `hod.aiml@bvrit.ac.in` / `HodAiml@BVRIT2026!`
- **System Admin:** `sysadmin@bvrit.ac.in` / `Admin@BVRIT2026!`


## Production Deployment (Independent Frontend & Backend)

1. **Backend (FastAPI + Uvicorn):**
   - Set `APP_ENV=production`, a strong `JWT_SECRET_KEY`, `MONGODB_URI` (MongoDB Atlas), `CORS_ORIGINS` (your frontend origin), `COOKIE_SECURE=true`, `EMAIL_PROVIDER=smtp` (with BVRIT SMTP credentials), and override `BOOTSTRAP_ADMIN_PASSWORD` / `BOOTSTRAP_HOD_PASSWORD`.
   - Start with: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
2. **Frontend (React + Vite):**
   - Set `VITE_API_BASE_URL=https://<your-backend-domain>/api/v1` in `frontend/.env`.
   - Build static assets: `npm run build` (outputs to `frontend/dist/`).
   - Serve `frontend/dist/` via Vercel, Netlify, Cloudflare Pages, or Nginx with SPA fallback to `index.html`.
