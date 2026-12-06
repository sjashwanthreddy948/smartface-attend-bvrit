"""PDF extraction service for AIML_ID_CARDS_Proof.pdf (PII-minimized, with embedded photo association)."""

from datetime import datetime, timezone
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from app.models.student import EnrollmentStatus, FaceEnrollmentStatus

ROLL_PATTERN = re.compile(r"\b(2\d{4}[A-Z]\d{2}[0-9A-Z]{2})\b", re.IGNORECASE)
def _get_upload_dir() -> Path:
    if os.environ.get("VERCEL"):
        p = Path("/tmp/smartface_uploads/student_photos")
    else:
        p = Path(__file__).resolve().parents[2] / "uploads" / "student_photos"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _compute_academic_year_from_roll(roll_number: str) -> str:
    if len(roll_number) >= 2 and roll_number[:2].isdigit():
        ist_now = datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Kolkata"))
        admission_year = 2000 + int(roll_number[:2])
        yr = (ist_now.year - admission_year + 1) if ist_now.month >= 6 else (ist_now.year - admission_year)
        return str(max(1, min(4, yr)))
    return "3"


def _assign_section_from_index(idx: int) -> str:
    """Default BVRIT AIML 2024 batch section mapping (1-65: A, 66-129: B, 130+: C)."""
    if idx <= 65:
        return "A"
    if idx <= 129:
        return "B"
    return "C"


def _clean_name_tokens(tokens: List[str]) -> str:
    """Join and normalize extracted name tokens, filtering obvious non-name symbols."""
    joined = " ".join(t.strip() for t in tokens if t.strip() and t.strip() != "-")
    joined = re.sub(r"\s+", " ", joined).strip()
    return joined


def extract_students_from_pdf_bytes(
    pdf_bytes: bytes,
    *,
    default_branch: str = "AIML",
    extract_photos: bool = True,
) -> Dict[str, Any]:
    """
    Parse every page of an institutional student ID proof PDF.
    Extracts ONLY: roll_number, full_name, college_email, branch, academic_year, section,
    photograph_ref, enrollment_status, face_enrollment_status.
    Strips/ignores addresses, DOB, blood groups, and parent mobile numbers.
    """
    import pymupdf as fitz  # PyMuPDF

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total_pages = len(doc)

    extracted: List[Dict[str, Any]] = []
    seen_rolls: set[str] = set()
    duplicate_rolls: List[str] = []
    missing_photographs: List[str] = []
    unreadable_records: List[Dict[str, Any]] = []
    manual_verification_list: List[Dict[str, Any]] = []

    record_seq = 0

    for page_idx in range(total_pages):
        page = doc[page_idx]
        words = page.get_text("words")  # (x0, y0, x1, y1, word, block_no, line_no, word_no)

        # Locate all roll numbers on this page and their y-centers
        roll_hits: List[Dict[str, Any]] = []
        for w in words:
            m = ROLL_PATTERN.search(w[4])
            if m:
                roll = m.group(1).upper()
                roll_hits.append(
                    {
                        "roll_number": roll,
                        "x0": w[0],
                        "y0": w[1],
                        "x1": w[2],
                        "y1": w[3],
                        "y_mid": (w[1] + w[3]) / 2.0,
                    }
                )

        roll_hits.sort(key=lambda r: r["y_mid"])

        # Collect embedded student photograph images (skip tiny border/spacer images < 20x20pt)
        page_images: List[Dict[str, Any]] = []
        if extract_photos:
            for img_info in page.get_images(full=True):
                xref = img_info[0]
                rects = page.get_image_rects(xref)
                for rect in rects:
                    if rect.width >= 20.0 and rect.height >= 20.0:
                        page_images.append(
                            {
                                "xref": xref,
                                "y0": rect.y0,
                                "y1": rect.y1,
                                "y_mid": (rect.y0 + rect.y1) / 2.0,
                            }
                        )

        for idx, hit in enumerate(roll_hits):
            roll = hit["roll_number"]
            record_seq += 1

            # Define vertical band for this row
            prev_mid = roll_hits[idx - 1]["y_mid"] if idx > 0 else 0.0
            next_mid = roll_hits[idx + 1]["y_mid"] if idx + 1 < len(roll_hits) else page.rect.height
            band_top = (prev_mid + hit["y_mid"]) / 2.0 if idx > 0 else max(0.0, hit["y0"] - 25.0)
            band_bottom = (hit["y_mid"] + next_mid) / 2.0 if idx + 1 < len(roll_hits) else min(page.rect.height, hit["y1"] + 60.0)

            # Extract Student Name column words (to the right of roll number, within name column x-range)
            # In table layouts, name sits just right of roll_number (hit["x1"] < x0 < hit["x1"] + 150)
            name_words = [
                w
                for w in words
                if band_top <= ((w[1] + w[3]) / 2.0) <= band_bottom
                and hit["x1"] + 2.0 <= w[0] <= hit["x1"] + 165.0
                and not ROLL_PATTERN.search(w[4])
                and w[4] not in ("-", "O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-")
                and not re.match(r"^\d{2}/\d{2}/\d{4}$", w[4])
            ]
            name_words.sort(key=lambda w: (round(w[1], 1), w[0]))
            full_name = _clean_name_tokens([w[4] for w in name_words])

            if roll in seen_rolls:
                duplicate_rolls.append(roll)
                manual_verification_list.append(
                    {"page": page_idx + 1, "roll_number": roll, "reason": "Duplicate roll number in PDF"}
                )
                continue
            seen_rolls.add(roll)

            if not full_name or len(full_name) < 2:
                unreadable_records.append(
                    {"page": page_idx + 1, "roll_number": roll, "reason": "Student name could not be parsed cleanly"}
                )
                manual_verification_list.append(
                    {"page": page_idx + 1, "roll_number": roll, "reason": "Missing/unreadable student name"}
                )
                continue

            # Associate embedded photograph in this row band
            photo_ref: Optional[str] = None
            if extract_photos and page_images:
                matching_imgs = [
                    im for im in page_images if band_top <= im["y_mid"] <= band_bottom
                ]
                if matching_imgs:
                    chosen = matching_imgs[0]
                    try:
                        img_data = doc.extract_image(chosen["xref"])
                        ext = img_data.get("ext", "jpg").lower()
                        if ext not in ("jpg", "jpeg", "png"):
                            ext = "jpg"
                        filename = f"pdf_{roll}.{ext}"
                        (_get_upload_dir() / filename).write_bytes(img_data["image"])
                        photo_ref = filename
                    except Exception:
                        photo_ref = None

            if not photo_ref:
                missing_photographs.append(roll)

            extracted.append(
                {
                    "roll_number": roll,
                    "full_name": full_name.upper(),
                    "college_email": f"{roll.lower()}@bvrit.ac.in",
                    "branch": default_branch.strip().upper(),
                    "academic_year": _compute_academic_year_from_roll(roll),
                    "section": _assign_section_from_index(record_seq),
                    "enrollment_status": EnrollmentStatus.ACTIVE.value,
                    "photograph_ref": photo_ref,
                    "face_enrollment_status": FaceEnrollmentStatus.PENDING.value,
                }
            )

    doc.close()

    return {
        "total_pages_processed": total_pages,
        "total_records_found": len(extracted) + len(duplicate_rolls) + len(unreadable_records),
        "successfully_extracted": len(extracted),
        "duplicate_roll_numbers": duplicate_rolls,
        "missing_photographs": missing_photographs,
        "unreadable_records": unreadable_records,
        "manual_verification_list": manual_verification_list,
        "records": extracted,
    }

