"""API v1 router aggregating all versioned endpoints."""

from fastapi import APIRouter

from app.api.v1 import auth, dashboard, geofences, health, qr_sessions, sessions, student_portal, students

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(geofences.router)
api_router.include_router(students.router)
api_router.include_router(student_portal.router)
api_router.include_router(sessions.router)
api_router.include_router(qr_sessions.router)
api_router.include_router(dashboard.router)
