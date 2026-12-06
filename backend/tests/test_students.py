"""Tests for Phase 3 student database, CSV/Excel import, rollback, quality report, and photo upload."""

import io
from openpyxl import Workbook
from app.core.config import get_settings


def _login_hod(client):
    settings = get_settings()
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": settings.BOOTSTRAP_HOD_EMAIL, "password": settings.BOOTSTRAP_HOD_PASSWORD},
    )
    assert resp.status_code == 200


def test_manual_student_creation_and_duplicate_rejection(client):
    _login_hod(client)

    resp = client.post(
        "/api/v1/students",
        json={
            "roll_number": "24211A6601",
            "full_name": "Test Student One",
            "branch": "AIML",
            "academic_year": "2",
            "section": "A",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["college_email"] == "24211a6601@bvrit.ac.in"
    assert data["face_enrollment_status"] == "Not enrolled"

    # Duplicate roll number rejected
    dup = client.post(
        "/api/v1/students",
        json={
            "roll_number": "24211A6601",
            "full_name": "Duplicate Student",
            "branch": "AIML",
            "academic_year": "2",
            "section": "A",
        },
    )
    assert dup.status_code == 409


def test_csv_import_preview_strips_pii_commits_and_rolls_back(client):
    _login_hod(client)

    csv_content = (
        "roll_number,full_name,college_email,branch,academic_year,section,home_address,blood_group\n"
        "24211A6602,Student Two,24211a6602@bvrit.ac.in,AIML,2,A,Hyderabad,O+\n"
        "24211A6602,Student Two Dup,24211a6602@bvrit.ac.in,AIML,2,A,Hyderabad,O+\n"
        "24211A6603,Bad Email Student,student3@gmail.com,AIML,2,A,Hyderabad,A+\n"
    ).encode("utf-8")

    prev = client.post(
        "/api/v1/students/import/preview",
        files={"file": ("aiml_test.csv", csv_content, "text/csv")},
    )
    assert prev.status_code == 200
    pdata = prev.json()
    assert pdata["total_rows"] == 3
    assert pdata["valid_new_rows"] == 1
    assert pdata["error_rows"] == 2
    assert set(pdata["disallowed_pii_columns"]) == {"blood_group", "home_address"}

    commit = client.post(
        "/api/v1/students/import/commit",
        json={"preview_id": pdata["preview_id"], "update_existing": False},
    )
    assert commit.status_code == 200
    batch = commit.json()
    assert batch["inserted_count"] == 1

    # Verify student now validates as registered
    val = client.post(
        "/api/v1/auth/student/validate-email",
        json={"email": "24211A6602@bvrit.ac.in"},
    )
    assert val.status_code == 200
    assert val.json()["registered"] is True

    # Rollback batch
    rb = client.post(f"/api/v1/students/import/{batch['id']}/rollback")
    assert rb.status_code == 200
    assert rb.json()["rolled_back"] is True

    val_after = client.post(
        "/api/v1/auth/student/validate-email",
        json={"email": "24211A6602@bvrit.ac.in"},
    )
    assert val_after.json()["registered"] is False


def test_excel_import_and_quality_and_photo_upload(client):
    _login_hod(client)

    wb = Workbook()
    ws = wb.active
    ws.append(["roll_number", "full_name", "branch", "academic_year", "section"])
    ws.append(["24211A6604", "Excel Student Four", "AIML", "2", "B"])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    prev = client.post(
        "/api/v1/students/import/preview",
        files={
            "file": (
                "aiml.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert prev.status_code == 200
    assert prev.json()["valid_new_rows"] == 1

    commit = client.post(
        "/api/v1/students/import/commit",
        json={"preview_id": prev.json()["preview_id"], "update_existing": False},
    )
    assert commit.status_code == 200

    q = client.get("/api/v1/students/reports/quality")
    assert q.status_code == 200
    assert q.json()["missing_photo_count"] >= 1

    # Upload a minimal valid PNG header
    students = client.get("/api/v1/students?search=24211A6604").json()
    sid = students[0]["id"]

    bad_upload = client.post(
        f"/api/v1/students/{sid}/photo",
        files={"file": ("bad.txt", b"not an image", "text/plain")},
    )
    assert bad_upload.status_code == 422

    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    good_upload = client.post(
        f"/api/v1/students/{sid}/photo",
        files={"file": ("photo.png", png_bytes, "image/png")},
    )
    assert good_upload.status_code == 200
    assert good_upload.json()["photograph_ref"] is not None
    assert good_upload.json()["face_enrollment_status"] == "Pending"
