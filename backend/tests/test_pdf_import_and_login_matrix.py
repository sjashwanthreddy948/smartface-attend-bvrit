"""Phase B & C tests: PDF student extraction, idempotent import, and full student login matrix."""

from datetime import datetime, timedelta, timezone
import io
import pymupdf as fitz

from app.core.config import get_settings
from app.core.rate_limit import login_attempt_limiter, otp_request_limiter
from app.db.mongodb import get_database


def _login_hod(client):
    settings = get_settings()
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": settings.BOOTSTRAP_HOD_EMAIL, "password": settings.BOOTSTRAP_HOD_PASSWORD},
    )
    assert resp.status_code == 200


def _build_synthetic_id_pdf() -> bytes:
    """Create a 2-page PDF mimicking AIML_ID_CARDS_Proof.pdf with embedded photo + missing photo + duplicate."""
    doc = fitz.open()
    page1 = doc.new_page()
    # Row 1: 24211A6601 with photo
    page1.insert_text((30, 80), "1")
    page1.insert_text((70, 80), "24211A6601")
    page1.insert_text((170, 80), "ADLA MOUNIKA")
    page1.insert_text((360, 80), "02/11/2006")
    page1.insert_text((440, 80), "9948413183")

    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 40), False)
    pix.set_rect(pix.irect, (40, 90, 180))
    page1.insert_image(fitz.Rect(520, 60, 560, 100), stream=pix.tobytes("png"))

    # Row 2: 24211A6602 without photo
    page1.insert_text((30, 160), "2")
    page1.insert_text((70, 160), "24211A6602")
    page1.insert_text((170, 160), "ARUMALLA BHUVANA")
    page1.insert_text((360, 160), "-")

    # Page 2: duplicate 24211A6601 + new 24211A6603
    page2 = doc.new_page()
    page2.insert_text((30, 80), "3")
    page2.insert_text((70, 80), "24211A6601")
    page2.insert_text((170, 80), "ADLA MOUNIKA")

    page2.insert_text((30, 160), "4")
    page2.insert_text((70, 160), "24211A6603")
    page2.insert_text((170, 160), "ATLURI SIVA SAI")

    out = doc.tobytes()
    doc.close()
    return out


def test_pdf_extraction_idempotent_import_and_db_diagnostic(client):
    _login_hod(client)

    pdf_bytes = _build_synthetic_id_pdf()
    prev = client.post(
        "/api/v1/students/import/pdf-preview",
        files={"file": ("AIML_ID_CARDS_Proof.pdf", pdf_bytes, "application/pdf")},
    )
    assert prev.status_code == 200
    pdata = prev.json()
    assert pdata["total_pages_processed"] == 2
    assert pdata["successfully_extracted"] == 3
    assert "24211A6601" in pdata["duplicate_roll_numbers"]
    assert "24211A6602" in pdata["missing_photographs"]

    # Commit batch
    comm = client.post("/api/v1/students/import/commit", json={"preview_id": pdata["preview_id"]})
    assert comm.status_code == 200
    assert comm.json()["inserted_count"] == 3

    # Verify student lookup & PII minimization
    students = client.get("/api/v1/students").json()
    s1 = next(s for s in students if s["roll_number"] == "24211A6601")
    s2 = next(s for s in students if s["roll_number"] == "24211A6602")
    assert s1["college_email"] == "24211a6601@bvrit.ac.in"
    assert s1["photograph_ref"] == "pdf_24211A6601.png"
    assert s2["photograph_ref"] is None
    assert s2["face_enrollment_status"] == "Pending"

    # Idempotent re-import updates cleanly without creating duplicates
    prev2 = client.post(
        "/api/v1/students/import/pdf-preview",
        files={"file": ("AIML_ID_CARDS_Proof.pdf", pdf_bytes, "application/pdf")},
    ).json()
    comm2 = client.post(
        "/api/v1/students/import/commit",
        json={"preview_id": prev2["preview_id"], "update_existing": True},
    )
    assert comm2.status_code == 200
    assert comm2.json()["inserted_count"] == 0
    assert comm2.json()["updated_count"] == 3

    # DB diagnostic check
    diag = client.get("/api/v1/health/db-diagnostic").json()
    assert diag["collections"]["students"] >= 3
    assert "roll_number_1" in diag["students_indexes"]


def test_student_login_full_matrix(client, monkeypatch):
    _login_hod(client)
    settings = get_settings()
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "dev_console")

    # Register an Active student and a Suspended student
    client.post(
        "/api/v1/students",
        json={
            "roll_number": "24211A6681",
            "full_name": "Active Login Student",
            "branch": "AIML",
            "academic_year": "3",
            "section": "B",
            "enrollment_status": "Active",
        },
    )
    client.post(
        "/api/v1/students",
        json={
            "roll_number": "24211A6682",
            "full_name": "Disabled Login Student",
            "branch": "AIML",
            "academic_year": "3",
            "section": "B",
            "enrollment_status": "Suspended",
        },
    )

    # 1. Incorrect email domain (Gmail)
    r_gmail = client.post("/api/v1/auth/student/request-otp", json={"email": "24211a6681@gmail.com"})
    assert r_gmail.status_code == 422

    # 2. Non-existing student
    r_missing = client.post("/api/v1/auth/student/request-otp", json={"email": "24211a6699@bvrit.ac.in"})
    assert r_missing.status_code == 403

    # 3. Disabled account
    r_disabled = client.post("/api/v1/auth/student/request-otp", json={"email": "24211a6682@bvrit.ac.in"})
    assert r_disabled.status_code == 403

    # 4. Incorrect OTP
    otp_request_limiter.reset()
    login_attempt_limiter.reset()
    r_req = client.post("/api/v1/auth/student/request-otp", json={"email": "24211a6681@bvrit.ac.in"})
    assert r_req.status_code == 200
    real_otp = r_req.json()["dev_otp_preview"]
    wrong_otp = "000000" if real_otp != "000000" else "999999"
    r_bad_otp = client.post(
        "/api/v1/auth/student/verify-otp",
        json={"email": "24211a6681@bvrit.ac.in", "otp": wrong_otp},
    )
    assert r_bad_otp.status_code == 401

    # 5. Existing active student with valid OTP
    r_ok = client.post(
        "/api/v1/auth/student/verify-otp",
        json={"email": "24211a6681@bvrit.ac.in", "otp": real_otp},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["user"]["email"] == "24211a6681@bvrit.ac.in"

    # 6. Expired OTP
    otp_request_limiter.reset()
    r_req2 = client.post("/api/v1/auth/student/request-otp", json={"email": "24211a6681@bvrit.ac.in"})
    assert r_req2.status_code == 200
    exp_otp = r_req2.json()["dev_otp_preview"]

    import asyncio
    db = get_database()
    asyncio.run(
        db["otp_challenges"].update_many(
            {"roll_number": "24211A6681", "used": False},
            {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}},
        )
    )
    r_exp = client.post(
        "/api/v1/auth/student/verify-otp",
        json={"email": "24211a6681@bvrit.ac.in", "otp": exp_otp},
    )
    assert r_exp.status_code == 401
