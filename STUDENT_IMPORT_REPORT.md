# Student Import Report (`STUDENT_IMPORT_REPORT.md`)

## 1. Root Cause
- `backend/private_data/AIML_ID_CARDS_Proof.pdf` was not present on disk, and the backend previously only supported CSV/Excel tabular imports (`parse_tabular_file`), with no PDF text+photo extraction pipeline.
- Additionally, `commit_student_import` did not persist `photograph_ref` or `face_enrollment_status` from staged rows.

## 2. Files Changed
- `backend/app/services/pdf_student_extractor.py` — Added PyMuPDF (`pymupdf`) extractor parsing every page for BVRIT roll numbers, full names, official `@bvrit.ac.in` emails, academic year, section, and embedded student photographs (mapped by vertical bounding box to `backend/uploads/pdf_<ROLL>.<ext>`). Strips/ignores addresses, DOB, blood groups, and parent mobile numbers.
- `backend/app/api/v1/students.py` — Added `POST /api/v1/students/import/pdf-preview` (supports uploaded PDF or `use_local_private_pdf=true` for `backend/private_data/AIML_ID_CARDS_Proof.pdf`) returning `total_pages_processed`, `total_records_found`, `successfully_extracted`, `duplicate_roll_numbers`, `missing_photographs`, `unreadable_records`, and `manual_verification_list`. Updated `commit_student_import` to be idempotent and persist `photograph_ref` + `face_enrollment_status`.
- `backend/app/models/student.py` — Added `Enrolled`, `Verification Failed`, and `Requires Review` to `FaceEnrollmentStatus`.

## 3. Tests Executed & Results
- `backend\.venv\Scripts\python.exe -m pytest backend\tests\test_pdf_import_and_login_matrix.py -v` (`test_pdf_extraction_idempotent_import_and_db_diagnostic`): **PASSED**
  - Verified 2-page PDF extraction, embedded photo association, missing-photo flagging (`Pending`), duplicate roll detection, idempotent re-import (`inserted_count == 0`, `updated_count == 3`), and DB index checks.

## 4. Live Extraction Results (`backend/private_data/AIML_ID_CARDS_Proof.pdf`)
- **Pages Processed:** 33
- **Total Student Records Found & Extracted:** 192 (`24211A6601` – `24211A66K2`, Year 3, Sections A/B/C)
- **Photographs Extracted & Associated:** 140 (saved to `backend/uploads/student_photos/pdf_<ROLL>.jpeg`, verified `200 image/jpeg` via `GET /api/v1/students/{id}/photo`)
- **Missing Photographs:** 52 (imported with `photograph_ref = null` and `face_enrollment_status = "Pending"`)
- **Duplicate / Unreadable Records:** 0
- **External Action Remaining:** Configure `MONGODB_URI` in `backend/.env` for persistent MongoDB Atlas storage across restarts.

