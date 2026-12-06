"""Pydantic models for CRT attendance sessions, attendance records, and verification attempts."""

from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


class SessionStatus(str, Enum):
    SCHEDULED = "Scheduled"
    ACTIVE = "Active"
    CLOSED = "Closed"


class AttendanceStatus(str, Enum):
    PRESENT = "Present"
    PENDING = "Pending"
    FAILED = "Failed"
    EXCUSED = "Excused"
    ABSENT = "Absent"


class SuspiciousReviewStatus(str, Enum):
    NORMAL = "Normal"
    NEEDS_REVIEW = "Needs review"
    HIGH_PRIORITY = "High priority review"
    REVIEWED = "Reviewed"
    CLEARED = "Cleared"
    CONFIRMED_VIOLATION = "Confirmed policy violation"


class SessionCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=140)
    branch: str = Field(..., min_length=2, max_length=32)
    academic_year: str = Field(..., min_length=1, max_length=20)
    sections: List[str] = Field(default_factory=list)
    building_id: str
    seminar_hall_id: Optional[str] = None
    start_time: datetime
    end_time: datetime
    attendance_window_minutes: Optional[int] = Field(default=None, ge=1, le=600)
    require_biometric: bool = False
    auto_activate: bool = True


class SessionReopenRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=300)


class SessionOut(BaseModel):
    id: str
    session_code: str
    title: str
    branch: str
    academic_year: str
    sections: List[str]
    building_id: str
    building_name: str
    seminar_hall_id: Optional[str] = None
    seminar_hall_name: Optional[str] = None
    start_time: datetime
    end_time: datetime
    attendance_window_minutes: Optional[int] = None
    require_biometric: bool
    status: SessionStatus
    present_count: int = 0
    pending_count: int = 0
    failed_count: int = 0
    created_at: datetime
    updated_at: datetime


class MarkAttendanceRequest(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)
    accuracy_meters: Optional[float] = Field(default=None, ge=0.0, le=500000.0)
    device_location_timestamp: Optional[datetime] = None
    device_fingerprint: Optional[str] = Field(default=None, max_length=128)
    biometric_consent_given: bool = False
    live_photo_captured: bool = False
    blink_detected: bool = False


class AttendanceRecordOut(BaseModel):
    id: str
    session_id: str
    session_code: str
    session_title: str
    student_id: str
    roll_number: str
    student_name: str
    building_id: str
    building_name: str
    status: AttendanceStatus
    lat: float
    lng: float
    accuracy_meters: Optional[float] = None
    inside_geofence: bool
    biometric_status: str
    risk_score: int
    signals: List[str] = Field(default_factory=list)
    message: str
    timestamp: datetime


class StudentActiveSessionOut(BaseModel):
    id: str
    session_code: str
    title: str
    branch: str
    academic_year: str
    sections: List[str]
    building_id: str
    building_name: str
    seminar_hall_name: Optional[str] = None
    start_time: datetime
    end_time: datetime
    require_biometric: bool
    my_attendance_status: Optional[AttendanceStatus] = None
