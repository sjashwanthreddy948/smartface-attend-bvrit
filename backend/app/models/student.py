"""Pydantic models for BVRIT student roster, CSV/Excel import, and data quality reports."""

from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field


class EnrollmentStatus(str, Enum):
    ACTIVE = "Active"
    INACTIVE = "Inactive"
    GRADUATED = "Graduated"
    SUSPENDED = "Suspended"


class FaceEnrollmentStatus(str, Enum):
    NOT_ENROLLED = "Not enrolled"
    PENDING = "Pending"
    COMPLETED = "Completed"
    ENROLLED = "Enrolled"
    FAILED = "Failed"
    VERIFICATION_FAILED = "Verification Failed"
    NEEDS_REENROLLMENT = "Needs re-enrollment"
    REQUIRES_REVIEW = "Requires Review"


class StudentCreate(BaseModel):
    roll_number: str = Field(..., min_length=6, max_length=20)
    full_name: str = Field(..., min_length=2, max_length=120)
    college_email: Optional[str] = Field(default=None, max_length=120)
    branch: str = Field(..., min_length=2, max_length=32)
    academic_year: str = Field(..., min_length=1, max_length=20)
    section: str = Field(..., min_length=1, max_length=16)
    enrollment_status: EnrollmentStatus = EnrollmentStatus.ACTIVE
    photograph_ref: Optional[str] = None
    face_enrollment_status: FaceEnrollmentStatus = FaceEnrollmentStatus.NOT_ENROLLED


class StudentUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    branch: Optional[str] = Field(default=None, min_length=2, max_length=32)
    academic_year: Optional[str] = Field(default=None, min_length=1, max_length=20)
    section: Optional[str] = Field(default=None, min_length=1, max_length=16)
    enrollment_status: Optional[EnrollmentStatus] = None
    face_enrollment_status: Optional[FaceEnrollmentStatus] = None


class StudentBulkUpdateRequest(BaseModel):
    student_ids: List[str] = Field(..., min_length=1)
    branch: Optional[str] = None
    academic_year: Optional[str] = None
    section: Optional[str] = None
    enrollment_status: Optional[EnrollmentStatus] = None


class StudentOut(BaseModel):
    id: str
    roll_number: str
    full_name: str
    college_email: str
    branch: str
    academic_year: str
    section: str
    enrollment_status: EnrollmentStatus
    photograph_ref: Optional[str] = None
    face_enrollment_status: FaceEnrollmentStatus
    created_at: datetime
    updated_at: datetime


class ImportRowIssue(BaseModel):
    row_number: int
    roll_number: Optional[str] = None
    issue_type: str
    message: str


class ImportPreviewRow(BaseModel):
    row_number: int
    roll_number: str
    full_name: str
    college_email: str
    branch: str
    academic_year: str
    section: str
    enrollment_status: str
    action: str  # "insert" | "update"


class ImportPreviewResponse(BaseModel):
    preview_id: str
    filename: str
    total_rows: int
    valid_new_rows: int
    valid_update_rows: int
    error_rows: int
    disallowed_pii_columns: List[str] = Field(default_factory=list)
    issues: List[ImportRowIssue] = Field(default_factory=list)
    preview_rows: List[ImportPreviewRow] = Field(default_factory=list)


class ImportCommitRequest(BaseModel):
    preview_id: str
    update_existing: bool = False


class ImportBatchOut(BaseModel):
    id: str
    filename: str
    inserted_count: int
    updated_count: int
    rolled_back: bool
    imported_by_email: str
    created_at: datetime
    rolled_back_at: Optional[datetime] = None


class DataQualityReport(BaseModel):
    total_students: int
    missing_info_count: int
    missing_photo_count: int
    missing_info_students: List[StudentOut]
    missing_photo_students: List[StudentOut]
