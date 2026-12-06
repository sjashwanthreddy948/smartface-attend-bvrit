"""Security utilities: PBKDF2 password hashing, JWT tokens, and student email validation."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import re
import secrets
from typing import Any, Dict, Optional
import jwt

from app.core.config import get_settings

# Strict BVRIT student email pattern: ROLLNUMBER@bvrit.ac.in
# Typical BVRIT roll numbers are alphanumeric (e.g. 24211A6601)
STUDENT_EMAIL_REGEX = re.compile(r"^([A-Za-z0-9]{6,20})@bvrit\.ac\.in$", re.IGNORECASE)


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = secrets.token_hex(16)
    iterations = 310_000
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored PBKDF2-HMAC-SHA256 hash in constant time."""
    try:
        algorithm, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


def create_access_token(subject: str, role: str, extra_claims: Optional[Dict[str, Any]] = None) -> str:
    """Create a signed JWT session token with UTC expiration."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: Dict[str, Any] = {
        "sub": subject,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate a JWT session token. Returns None if invalid or expired."""
    settings = get_settings()
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None


def validate_bvrit_student_email(email: str) -> Optional[str]:
    """
    Validate that an email strictly matches ROLLNUMBER@bvrit.ac.in.
    Returns the uppercase roll number if valid, or None if invalid.
    Rejects Gmail, Yahoo, and all non-bvrit.ac.in domains.
    """
    if not email:
        return None
    cleaned = email.strip()
    match = STUDENT_EMAIL_REGEX.match(cleaned)
    if not match:
        return None
    return match.group(1).upper()
