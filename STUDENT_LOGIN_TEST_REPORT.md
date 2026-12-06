# Student Login Test Report (`STUDENT_LOGIN_TEST_REPORT.md`)

## 1. Root Cause
- Student login itself in `backend/app/api/v1/auth.py` strictly enforces `ROLLNUMBER@bvrit.ac.in`, active enrollment status, rate limiting, and hashed OTP verification, but failed for users when the in-memory fallback DB (`mongomock-motor`) reset on backend restarts or before students were imported.

## 2. Files Changed
- `backend/tests/test_pdf_import_and_login_matrix.py` — Added `test_student_login_full_matrix` testing all 6 required authentication scenarios against the FastAPI backend.

## 3. Tests Executed & Actual Results
Executed: `backend\.venv\Scripts\python.exe -m pytest backend\tests\test_pdf_import_and_login_matrix.py -v` (`test_student_login_full_matrix`): **PASSED**
- Incorrect email domain (`@gmail.com`): **422** rejected.
- Non-existing student (`24211a6699@bvrit.ac.in`): **403** rejected (`Public registration is disabled`).
- Disabled/Suspended student (`24211a6682@bvrit.ac.in`): **403** rejected (`Student enrollment status is not Active`).
- Incorrect OTP: **401** rejected.
- Existing active student (`24211a6681@bvrit.ac.in`) with valid OTP: **200** authenticated.
- Expired OTP: **401** rejected.

## 4. External Configuration Required
- Set `EMAIL_PROVIDER="smtp"` and BVRIT SMTP credentials in `backend/.env` for production OTP delivery.

