"""CSV and Excel (.xlsx) parsing and validation for BVRIT student roster imports."""

import csv
import io
import re
from typing import Dict, List, Tuple
from openpyxl import load_workbook

from app.core.security import validate_bvrit_student_email
from app.models.student import EnrollmentStatus, ImportPreviewRow, ImportRowIssue

ROLL_REGEX = re.compile(r"^[A-Za-z0-9]{6,20}$")

# Unnecessary personal information that must NOT be imported or retained
DISALLOWED_PII_COLUMNS = {
    "address",
    "home_address",
    "blood_group",
    "dob",
    "date_of_birth",
    "parent_phone",
    "father_phone",
    "mother_phone",
    "guardian_phone",
    "aadhaar",
    "aadhar",
    "pan",
}

HEADER_ALIASES = {
    "roll_number": "roll_number",
    "rollno": "roll_number",
    "roll_no": "roll_number",
    "htno": "roll_number",
    "full_name": "full_name",
    "name": "full_name",
    "student_name": "full_name",
    "college_email": "college_email",
    "email": "college_email",
    "branch": "branch",
    "department": "branch",
    "academic_year": "academic_year",
    "year": "academic_year",
    "section": "section",
    "sec": "section",
    "enrollment_status": "enrollment_status",
    "status": "enrollment_status",
}


def _normalize_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (h or "").strip().lower()).strip("_")


def parse_tabular_file(filename: str, content: bytes) -> Tuple[List[str], List[Dict[str, str]]]:
    """Parse CSV or XLSX bytes into (normalized_headers, list_of_row_dicts)."""
    lower = filename.lower()
    if lower.endswith(".csv"):
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        raw_headers = reader.fieldnames or []
        norm_headers = [_normalize_header(h) for h in raw_headers]
        rows: List[Dict[str, str]] = []
        for raw_row in reader:
            row_dict: Dict[str, str] = {}
            for raw_k, val in raw_row.items():
                if raw_k is None:
                    continue
                nk = _normalize_header(raw_k)
                canonical = HEADER_ALIASES.get(nk, nk)
                row_dict[canonical] = (val or "").strip()
            rows.append(row_dict)
        return norm_headers, rows

    if lower.endswith(".xlsx"):
        wb = load_workbook(filename=io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        raw_rows = list(ws.iter_rows(values_only=True))
        if not raw_rows:
            return [], []
        raw_headers = [str(c or "") for c in raw_rows[0]]
        norm_headers = [_normalize_header(h) for h in raw_headers]
        rows = []
        for r in raw_rows[1:]:
            if all(cell is None or str(cell).strip() == "" for cell in r):
                continue
            row_dict = {}
            for idx, cell in enumerate(r):
                if idx >= len(norm_headers):
                    continue
                nk = norm_headers[idx]
                canonical = HEADER_ALIASES.get(nk, nk)
                row_dict[canonical] = str(cell).strip() if cell is not None else ""
            rows.append(row_dict)
        return norm_headers, rows

    raise ValueError("Unsupported file format. Only .csv and .xlsx files are allowed.")


def validate_import_rows(
    norm_headers: List[str],
    rows: List[Dict[str, str]],
    existing_roll_numbers: set[str],
) -> Tuple[List[ImportPreviewRow], List[ImportRowIssue], List[str]]:
    """
    Validate parsed student rows against BVRIT rules:
    - Reject non-bvrit.ac.in emails or mismatched roll numbers
    - Detect duplicate roll numbers in file & DB
    - Detect missing required fields
    - Strip & report disallowed PII columns
    """
    disallowed = sorted({h for h in norm_headers if h in DISALLOWED_PII_COLUMNS})
    issues: List[ImportRowIssue] = []
    valid_rows: List[ImportPreviewRow] = []
    seen_in_file: set[str] = set()

    for idx, row in enumerate(rows, start=2):  # 1-based header, data starts at row 2
        roll = (row.get("roll_number") or "").strip().upper()
        name = (row.get("full_name") or "").strip()
        branch = (row.get("branch") or "").strip().upper()
        year = (row.get("academic_year") or "").strip()
        section = (row.get("section") or "").strip().upper()
        raw_email = (row.get("college_email") or "").strip().lower()
        status_raw = (row.get("enrollment_status") or EnrollmentStatus.ACTIVE.value).strip()

        if not roll or not ROLL_REGEX.match(roll):
            issues.append(
                ImportRowIssue(
                    row_number=idx,
                    roll_number=roll or None,
                    issue_type="missing_info",
                    message="Missing or invalid roll number (expected 6-20 alphanumeric characters).",
                )
            )
            continue

        if roll in seen_in_file:
            issues.append(
                ImportRowIssue(
                    row_number=idx,
                    roll_number=roll,
                    issue_type="duplicate_in_file",
                    message=f"Duplicate roll number '{roll}' within uploaded file.",
                )
            )
            continue
        seen_in_file.add(roll)

        if not name or not branch or not year or not section:
            issues.append(
                ImportRowIssue(
                    row_number=idx,
                    roll_number=roll,
                    issue_type="missing_info",
                    message="Missing required field(s): full_name, branch, academic_year, or section.",
                )
            )
            continue

        expected_email = f"{roll.lower()}@bvrit.ac.in"
        email_to_use = raw_email or expected_email
        extracted_roll = validate_bvrit_student_email(email_to_use)
        if not extracted_roll or extracted_roll != roll:
            issues.append(
                ImportRowIssue(
                    row_number=idx,
                    roll_number=roll,
                    issue_type="invalid_email",
                    message=f"Email '{email_to_use}' must strictly match '{expected_email}'.",
                )
            )
            continue

        valid_statuses = {s.value for s in EnrollmentStatus}
        normalized_status = status_raw if status_raw in valid_statuses else EnrollmentStatus.ACTIVE.value

        action = "update" if roll in existing_roll_numbers else "insert"
        if action == "update":
            issues.append(
                ImportRowIssue(
                    row_number=idx,
                    roll_number=roll,
                    issue_type="duplicate_in_db",
                    message=f"Roll number '{roll}' already exists in database (will update only if 'Update existing' is enabled).",
                )
            )

        valid_rows.append(
            ImportPreviewRow(
                row_number=idx,
                roll_number=roll,
                full_name=name,
                college_email=expected_email,
                branch=branch,
                academic_year=year,
                section=section,
                enrollment_status=normalized_status,
                action=action,
            )
        )

    return valid_rows, issues, disallowed
