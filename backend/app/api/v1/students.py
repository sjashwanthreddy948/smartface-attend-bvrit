"""Student database, CSV/Excel import with preview & rollback, quality reports, and photo upload APIs."""

from datetime import datetime, timezone
import os
from pathlib import Path
import secrets
from typing import List, Optional
import uuid
from bson import ObjectId
from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_db, require_roles
from app.core.exceptions import AppError
from app.core.security import validate_bvrit_student_email
from app.models.student import (
    DataQualityReport,
    EnrollmentStatus,
    FaceEnrollmentStatus,
    ImportBatchOut,
    ImportCommitRequest,
    ImportPreviewResponse,
    StudentBulkUpdateRequest,
    StudentCreate,
    StudentOut,
    StudentUpdate,
)
from app.models.user import UserRole
from app.services.audit_service import record_audit_log
from app.services.pdf_student_extractor import extract_students_from_pdf_bytes
from app.services.student_import import (
    ROLL_REGEX,
    parse_tabular_file,
    validate_import_rows,
)

router = APIRouter(prefix="/students", tags=["students"])

UPLOAD_DIR = (
    Path("/tmp/smartface_uploads/student_photos")
    if os.environ.get("VERCEL")
    else Path(__file__).resolve().parents[3] / "uploads" / "student_photos"
)
MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_PHOTO_BYTES = 2 * 1024 * 1024


def _serialize_student(doc: dict) -> StudentOut:
    return StudentOut(
        id=str(doc["_id"]),
        roll_number=doc["roll_number"],
        full_name=doc["full_name"],
        college_email=doc["college_email"],
        branch=doc["branch"],
        academic_year=doc["academic_year"],
        section=doc["section"],
        enrollment_status=EnrollmentStatus(doc.get("enrollment_status", EnrollmentStatus.ACTIVE.value)),
        photograph_ref=doc.get("photograph_ref"),
        face_enrollment_status=FaceEnrollmentStatus(
            doc.get("face_enrollment_status", FaceEnrollmentStatus.NOT_ENROLLED.value)
        ),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


@router.get("", response_model=List[StudentOut])
async def list_students(
    branch: Optional[str] = Query(default=None),
    academic_year: Optional[str] = Query(default=None),
    section: Optional[str] = Query(default=None),
    enrollment_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> List[StudentOut]:
    """List registered students with optional filters (HOD/Admin only)."""
    query: dict = {}
    if branch:
        query["branch"] = branch.strip().upper()
    if academic_year:
        query["academic_year"] = academic_year.strip()
    if section:
        query["section"] = section.strip().upper()
    if enrollment_status:
        query["enrollment_status"] = enrollment_status.strip()
    if search:
        s = search.strip()
        query["$or"] = [
            {"roll_number": {"$regex": s, "$options": "i"}},
            {"full_name": {"$regex": s, "$options": "i"}},
        ]

    docs = await db["students"].find(query).sort("roll_number", 1).to_list(length=2000)
    return [_serialize_student(d) for d in docs]


@router.post("", response_model=StudentOut, status_code=201)
async def create_student(
    payload: StudentCreate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> StudentOut:
    """Manually register a single student (HOD/Admin only)."""
    roll = payload.roll_number.strip().upper()
    if not ROLL_REGEX.match(roll):
        raise AppError(422, "INVALID_ROLL_NUMBER", "Roll number must be 6-20 alphanumeric characters.")

    expected_email = f"{roll.lower()}@bvrit.ac.in"
    if payload.college_email:
        extracted = validate_bvrit_student_email(payload.college_email)
        if not extracted or extracted != roll:
            raise AppError(422, "INVALID_EMAIL", f"College email must strictly match '{expected_email}'.")

    existing = await db["students"].find_one({"roll_number": roll})
    if existing:
        raise AppError(409, "DUPLICATE_ROLL_NUMBER", f"Student '{roll}' is already registered.")

    now = datetime.now(timezone.utc)
    doc = {
        "roll_number": roll,
        "full_name": payload.full_name.strip(),
        "college_email": expected_email,
        "branch": payload.branch.strip().upper(),
        "academic_year": payload.academic_year.strip(),
        "section": payload.section.strip().upper(),
        "enrollment_status": payload.enrollment_status.value,
        "photograph_ref": payload.photograph_ref,
        "face_enrollment_status": payload.face_enrollment_status.value,
        "created_at": now,
        "updated_at": now,
    }
    res = await db["students"].insert_one(doc)
    doc["_id"] = res.inserted_id

    await record_audit_log(
        db,
        action="STUDENT_CREATED",
        resource_type="student",
        resource_id=str(res.inserted_id),
        actor=actor,
        details={"roll_number": roll, "branch": doc["branch"]},
    )
    return _serialize_student(doc)


@router.patch("/{student_id}", response_model=StudentOut)
async def update_student(
    student_id: str,
    payload: StudentUpdate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> StudentOut:
    """Update a student's details (HOD/Admin only)."""
    try:
        oid = ObjectId(student_id)
    except Exception:
        raise AppError(400, "INVALID_ID", "Invalid student ID.")

    existing = await db["students"].find_one({"_id": oid})
    if not existing:
        raise AppError(404, "STUDENT_NOT_FOUND", "Student not found.")

    updates: dict = {"updated_at": datetime.now(timezone.utc)}
    if payload.full_name is not None:
        updates["full_name"] = payload.full_name.strip()
    if payload.branch is not None:
        updates["branch"] = payload.branch.strip().upper()
    if payload.academic_year is not None:
        updates["academic_year"] = payload.academic_year.strip()
    if payload.section is not None:
        updates["section"] = payload.section.strip().upper()
    if payload.enrollment_status is not None:
        updates["enrollment_status"] = payload.enrollment_status.value
    if payload.face_enrollment_status is not None:
        updates["face_enrollment_status"] = payload.face_enrollment_status.value

    await db["students"].update_one({"_id": oid}, {"$set": updates})
    updated = await db["students"].find_one({"_id": oid})

    await record_audit_log(
        db,
        action="STUDENT_UPDATED",
        resource_type="student",
        resource_id=student_id,
        actor=actor,
        details={"roll_number": existing["roll_number"], "fields": list(updates.keys())},
    )
    return _serialize_student(updated)


@router.post("/bulk-update")
async def bulk_update_students(
    payload: StudentBulkUpdateRequest,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> dict:
    """Bulk update branch, academic year, section, or enrollment status (HOD/Admin only)."""
    oids: List[ObjectId] = []
    for sid in payload.student_ids:
        try:
            oids.append(ObjectId(sid))
        except Exception:
            raise AppError(400, "INVALID_ID", f"Invalid student ID: {sid}")

    updates: dict = {"updated_at": datetime.now(timezone.utc)}
    if payload.branch is not None:
        updates["branch"] = payload.branch.strip().upper()
    if payload.academic_year is not None:
        updates["academic_year"] = payload.academic_year.strip()
    if payload.section is not None:
        updates["section"] = payload.section.strip().upper()
    if payload.enrollment_status is not None:
        updates["enrollment_status"] = payload.enrollment_status.value

    res = await db["students"].update_many({"_id": {"$in": oids}}, {"$set": updates})
    await record_audit_log(
        db,
        action="STUDENTS_BULK_UPDATED",
        resource_type="student",
        actor=actor,
        details={"count": res.modified_count, "fields": list(updates.keys())},
    )
    return {"modified_count": res.modified_count}


@router.post("/import/preview", response_model=ImportPreviewResponse)
async def preview_student_import(
    file: UploadFile = File(...),
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> ImportPreviewResponse:
    """Parse and validate a CSV or Excel (.xlsx) student roster before committing."""
    filename = file.filename or "upload.csv"
    content = await file.read()
    if len(content) > MAX_IMPORT_BYTES:
        raise AppError(413, "FILE_TOO_LARGE", "Import file exceeds 5 MB limit.")

    try:
        headers, rows = parse_tabular_file(filename, content)
    except ValueError as exc:
        raise AppError(422, "UNSUPPORTED_FILE", str(exc))

    existing_docs = await db["students"].find({}, {"roll_number": 1}).to_list(length=10000)
    existing_rolls = {d["roll_number"] for d in existing_docs}

    valid_rows, issues, disallowed = validate_import_rows(headers, rows, existing_rolls)
    preview_id = str(uuid.uuid4())

    await db["student_import_previews"].insert_one(
        {
            "preview_id": preview_id,
            "filename": filename,
            "created_by": actor["email"],
            "valid_rows": [r.model_dump() for r in valid_rows],
            "created_at": datetime.now(timezone.utc),
        }
    )

    new_count = sum(1 for r in valid_rows if r.action == "insert")
    upd_count = sum(1 for r in valid_rows if r.action == "update")
    err_count = len(rows) - len(valid_rows)

    return ImportPreviewResponse(
        preview_id=preview_id,
        filename=filename,
        total_rows=len(rows),
        valid_new_rows=new_count,
        valid_update_rows=upd_count,
        error_rows=err_count,
        disallowed_pii_columns=disallowed,
        issues=issues,
        preview_rows=valid_rows[:200],
    )


@router.post("/import/pdf-preview")
async def preview_pdf_student_import(
    file: Optional[UploadFile] = File(default=None),
    use_local_private_pdf: bool = Query(default=False),
    default_branch: str = Query(default="AIML"),
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> dict:
    """
    Parse an institutional student ID proof PDF (uploaded or backend/private_data/AIML_ID_CARDS_Proof.pdf),
    extract only permitted attendance fields + embedded photos, and stage an idempotent import preview.
    """
    if use_local_private_pdf:
        pdf_path = Path(__file__).resolve().parents[3] / "private_data" / "AIML_ID_CARDS_Proof.pdf"
        if not pdf_path.is_file():
            raise AppError(
                404,
                "PDF_NOT_FOUND",
                "backend/private_data/AIML_ID_CARDS_Proof.pdf was not found on the server.",
            )
        content = pdf_path.read_bytes()
        filename = pdf_path.name
    elif file is not None:
        filename = file.filename or "students.pdf"
        if not filename.lower().endswith(".pdf"):
            raise AppError(400, "INVALID_FILE_TYPE", "Only .pdf files are supported for PDF extraction.")
        content = await file.read()
    else:
        raise AppError(400, "MISSING_PDF", "Provide a PDF upload or set use_local_private_pdf=true.")

    if len(content) > 50 * 1024 * 1024:
        raise AppError(413, "FILE_TOO_LARGE", "PDF file exceeds 50 MB limit.")

    extracted = extract_students_from_pdf_bytes(content, default_branch=default_branch, extract_photos=True)
    preview_id = secrets.token_hex(12)

    existing_rolls = {
        d["roll_number"]
        async for d in db["students"].find({}, {"roll_number": 1})
    }

    staged_rows = []
    for r in extracted["records"]:
        action = "update" if r["roll_number"] in existing_rolls else "insert"
        staged_rows.append({**r, "action": action})

    await db["student_import_previews"].insert_one(
        {
            "preview_id": preview_id,
            "filename": filename,
            "valid_rows": staged_rows,
            "created_at": datetime.now(timezone.utc),
        }
    )

    return {
        "preview_id": preview_id,
        "filename": filename,
        "total_pages_processed": extracted["total_pages_processed"],
        "total_records_found": extracted["total_records_found"],
        "successfully_extracted": extracted["successfully_extracted"],
        "duplicate_roll_numbers": extracted["duplicate_roll_numbers"],
        "missing_photographs": extracted["missing_photographs"],
        "unreadable_records": extracted["unreadable_records"],
        "manual_verification_list": extracted["manual_verification_list"],
        "preview_rows": staged_rows[:200],
    }


@router.post("/import/commit", response_model=ImportBatchOut)
async def commit_student_import(
    payload: ImportCommitRequest,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> ImportBatchOut:
    """Commit a previously previewed student import batch and store rollback metadata."""
    preview = await db["student_import_previews"].find_one({"preview_id": payload.preview_id})
    if not preview:
        raise AppError(404, "PREVIEW_NOT_FOUND", "Import preview not found or already committed.")

    now = datetime.now(timezone.utc)
    inserted_ids: List[str] = []
    previous_snapshots: List[dict] = []
    updated_count = 0

    existing_by_roll = {
        d["roll_number"]: d
        async for d in db["students"].find({})
    }
    docs_to_insert: List[dict] = []

    for row in preview["valid_rows"]:
        existing = existing_by_roll.get(row["roll_number"])
        if existing:
            if not payload.update_existing:
                continue
            previous_snapshots.append(
                {
                    "_id": str(existing["_id"]),
                    "full_name": existing["full_name"],
                    "branch": existing["branch"],
                    "academic_year": existing["academic_year"],
                    "section": existing["section"],
                    "enrollment_status": existing["enrollment_status"],
                }
            )
            update_fields = {
                "full_name": row["full_name"],
                "branch": row["branch"],
                "academic_year": row["academic_year"],
                "section": row["section"],
                "enrollment_status": row["enrollment_status"],
                "updated_at": now,
            }
            if row.get("photograph_ref") and not existing.get("photograph_ref"):
                update_fields["photograph_ref"] = row["photograph_ref"]
                update_fields["face_enrollment_status"] = row.get(
                    "face_enrollment_status", FaceEnrollmentStatus.PENDING.value
                )
            await db["students"].update_one(
                {"_id": existing["_id"]},
                {"$set": update_fields},
            )
            updated_count += 1
        else:
            docs_to_insert.append(
                {
                    "roll_number": row["roll_number"],
                    "full_name": row["full_name"],
                    "college_email": row["college_email"],
                    "branch": row["branch"],
                    "academic_year": row["academic_year"],
                    "section": row["section"],
                    "enrollment_status": row["enrollment_status"],
                    "photograph_ref": row.get("photograph_ref"),
                    "face_enrollment_status": row.get(
                        "face_enrollment_status", FaceEnrollmentStatus.NOT_ENROLLED.value
                    ),
                    "created_at": now,
                    "updated_at": now,
                }
            )

    if docs_to_insert:
        res_many = await db["students"].insert_many(docs_to_insert)
        ids_list = getattr(res_many, "inserted_ids", res_many)
        inserted_ids.extend(str(x) for x in ids_list)

    batch_doc = {
        "filename": preview["filename"],
        "inserted_ids": inserted_ids,
        "previous_snapshots": previous_snapshots,
        "inserted_count": len(inserted_ids),
        "updated_count": updated_count,
        "rolled_back": False,
        "imported_by_email": actor["email"],
        "created_at": now,
        "rolled_back_at": None,
    }
    batch_res = await db["student_imports"].insert_one(batch_doc)
    await db["student_import_previews"].delete_one({"preview_id": payload.preview_id})

    await record_audit_log(
        db,
        action="STUDENT_IMPORT_COMMITTED",
        resource_type="student_import",
        resource_id=str(batch_res.inserted_id),
        actor=actor,
        details={
            "filename": preview["filename"],
            "inserted": len(inserted_ids),
            "updated": updated_count,
        },
    )

    return ImportBatchOut(
        id=str(batch_res.inserted_id),
        filename=batch_doc["filename"],
        inserted_count=batch_doc["inserted_count"],
        updated_count=batch_doc["updated_count"],
        rolled_back=False,
        imported_by_email=actor["email"],
        created_at=now,
        rolled_back_at=None,
    )


@router.get("/import/history", response_model=List[ImportBatchOut])
async def list_import_history(
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> List[ImportBatchOut]:
    """List student import batches with rollback status (HOD/Admin only)."""
    docs = await db["student_imports"].find({}).sort("created_at", -1).to_list(length=50)
    return [
        ImportBatchOut(
            id=str(d["_id"]),
            filename=d["filename"],
            inserted_count=d["inserted_count"],
            updated_count=d["updated_count"],
            rolled_back=d.get("rolled_back", False),
            imported_by_email=d["imported_by_email"],
            created_at=d["created_at"],
            rolled_back_at=d.get("rolled_back_at"),
        )
        for d in docs
    ]


@router.post("/import/{batch_id}/rollback", response_model=ImportBatchOut)
async def rollback_import_batch(
    batch_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> ImportBatchOut:
    """Roll back an import batch: remove inserted students and restore updated snapshots."""
    try:
        oid = ObjectId(batch_id)
    except Exception:
        raise AppError(400, "INVALID_ID", "Invalid import batch ID.")

    batch = await db["student_imports"].find_one({"_id": oid})
    if not batch:
        raise AppError(404, "BATCH_NOT_FOUND", "Import batch not found.")
    if batch.get("rolled_back"):
        raise AppError(409, "ALREADY_ROLLED_BACK", "This import batch has already been rolled back.")

    inserted_oids = [ObjectId(sid) for sid in batch.get("inserted_ids", [])]
    if inserted_oids:
        await db["students"].delete_many({"_id": {"$in": inserted_oids}})

    now = datetime.now(timezone.utc)
    for snap in batch.get("previous_snapshots", []):
        await db["students"].update_one(
            {"_id": ObjectId(snap["_id"])},
            {
                "$set": {
                    "full_name": snap["full_name"],
                    "branch": snap["branch"],
                    "academic_year": snap["academic_year"],
                    "section": snap["section"],
                    "enrollment_status": snap["enrollment_status"],
                    "updated_at": now,
                }
            },
        )

    await db["student_imports"].update_one(
        {"_id": oid},
        {"$set": {"rolled_back": True, "rolled_back_at": now}},
    )

    await record_audit_log(
        db,
        action="STUDENT_IMPORT_ROLLED_BACK",
        resource_type="student_import",
        resource_id=batch_id,
        actor=actor,
        details={"filename": batch["filename"]},
    )

    updated = await db["student_imports"].find_one({"_id": oid})
    return ImportBatchOut(
        id=str(updated["_id"]),
        filename=updated["filename"],
        inserted_count=updated["inserted_count"],
        updated_count=updated["updated_count"],
        rolled_back=True,
        imported_by_email=updated["imported_by_email"],
        created_at=updated["created_at"],
        rolled_back_at=updated["rolled_back_at"],
    )


@router.get("/reports/quality", response_model=DataQualityReport)
async def student_data_quality_report(
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> DataQualityReport:
    """Return missing-information and missing-photograph reports from real student records."""
    docs = await db["students"].find({}).sort("roll_number", 1).to_list(length=5000)
    missing_info: List[StudentOut] = []
    missing_photo: List[StudentOut] = []

    for d in docs:
        s = _serialize_student(d)
        if not s.full_name or not s.branch or not s.academic_year or not s.section:
            missing_info.append(s)
        if not s.photograph_ref:
            missing_photo.append(s)

    return DataQualityReport(
        total_students=len(docs),
        missing_info_count=len(missing_info),
        missing_photo_count=len(missing_photo),
        missing_info_students=missing_info,
        missing_photo_students=missing_photo,
    )


@router.post("/{student_id}/photo", response_model=StudentOut)
async def upload_student_photo(
    student_id: str,
    file: UploadFile = File(...),
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> StudentOut:
    """Securely upload a student reference photograph (JPEG/PNG only, max 2MB)."""
    try:
        oid = ObjectId(student_id)
    except Exception:
        raise AppError(400, "INVALID_ID", "Invalid student ID.")

    student = await db["students"].find_one({"_id": oid})
    if not student:
        raise AppError(404, "STUDENT_NOT_FOUND", "Student not found.")

    data = await file.read()
    if len(data) > MAX_PHOTO_BYTES:
        raise AppError(413, "FILE_TOO_LARGE", "Photograph exceeds 2 MB limit.")

    # Verify magic bytes (PNG or JPEG only)
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = "png"
    elif data.startswith(b"\xff\xd8\xff"):
        ext = "jpg"
    else:
        raise AppError(422, "INVALID_IMAGE", "Only valid JPEG or PNG images are accepted.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{student['roll_number']}_{student_id}.{ext}"
    dest = UPLOAD_DIR / filename
    dest.write_bytes(data)

    now = datetime.now(timezone.utc)
    new_face_status = student.get("face_enrollment_status", FaceEnrollmentStatus.NOT_ENROLLED.value)
    if new_face_status == FaceEnrollmentStatus.NOT_ENROLLED.value:
        new_face_status = FaceEnrollmentStatus.PENDING.value

    await db["students"].update_one(
        {"_id": oid},
        {
            "$set": {
                "photograph_ref": filename,
                "face_enrollment_status": new_face_status,
                "updated_at": now,
            }
        },
    )

    await record_audit_log(
        db,
        action="STUDENT_PHOTO_UPLOADED",
        resource_type="student",
        resource_id=student_id,
        actor=actor,
        details={"roll_number": student["roll_number"]},
    )

    updated = await db["students"].find_one({"_id": oid})
    return _serialize_student(updated)


@router.get("/{student_id}/photo")
async def get_student_photo(
    student_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    _actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> FileResponse:
    """Serve a student's reference photograph to authorized HOD/Admin users only."""
    try:
        oid = ObjectId(student_id)
    except Exception:
        raise AppError(400, "INVALID_ID", "Invalid student ID.")

    student = await db["students"].find_one({"_id": oid})
    if not student or not student.get("photograph_ref"):
        raise AppError(404, "PHOTO_NOT_FOUND", "Student photograph not found.")

    path = UPLOAD_DIR / student["photograph_ref"]
    if not path.is_file():
        raise AppError(404, "PHOTO_FILE_MISSING", "Photograph file not found on server.")

    return FileResponse(path)


@router.post("/sync-academic-years")
async def sync_academic_years_from_roll_numbers(
    db: AsyncIOMotorDatabase = Depends(get_db),
    actor: dict = Depends(require_roles(UserRole.HOD, UserRole.ADMIN)),
) -> dict:
    """
    Automatically compute and update each student's current academic year from the
    2-digit admission year prefix in their BVRIT roll number (e.g., 24... -> 2024 batch),
    rolling over every June (Asia/Kolkata). Batches beyond 4th year are marked Graduated.
    """
    from zoneinfo import ZoneInfo

    now_utc = datetime.now(timezone.utc)
    ist_now = now_utc.astimezone(ZoneInfo("Asia/Kolkata"))

    students = await db["students"].find({}).to_list(length=5000)
    updated_count = 0
    graduated_count = 0

    for stu in students:
        roll = stu.get("roll_number", "")
        if len(roll) < 2 or not roll[:2].isdigit():
            continue
        admission_year = 2000 + int(roll[:2])
        # Academic year advances in June (month >= 6)
        year_num = (ist_now.year - admission_year + 1) if ist_now.month >= 6 else (ist_now.year - admission_year)
        if year_num < 1:
            year_num = 1

        if year_num > 4:
            if stu.get("enrollment_status") != EnrollmentStatus.GRADUATED.value:
                await db["students"].update_one(
                    {"_id": stu["_id"]},
                    {"$set": {"enrollment_status": EnrollmentStatus.GRADUATED.value, "updated_at": now_utc}},
                )
                graduated_count += 1
        else:
            new_year = str(year_num)
            if stu.get("academic_year") != new_year:
                await db["students"].update_one(
                    {"_id": stu["_id"]},
                    {"$set": {"academic_year": new_year, "updated_at": now_utc}},
                )
                updated_count += 1

    await record_audit_log(
        db,
        action="STUDENTS_ACADEMIC_YEAR_SYNCED",
        resource_type="student",
        actor=actor,
        details={"updated_count": updated_count, "graduated_count": graduated_count, "ist_date": ist_now.strftime("%Y-%m-%d")},
    )
    return {
        "updated_count": updated_count,
        "graduated_count": graduated_count,
        "ist_date": ist_now.strftime("%Y-%m-%d"),
    }
