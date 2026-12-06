"""Modular face verification & liveness adapter with explicit institutional-approval safeguards."""

from dataclasses import dataclass
from typing import Optional

from app.core.config import get_settings


@dataclass
class BiometricVerificationResult:
    provider: str
    verified: bool
    liveness_passed: bool
    confidence: Optional[float]
    status: str  # "verified" | "service_unconfigured" | "enrollment_pending" | "consent_required" | "failed"
    message: str


def evaluate_biometric_verification(
    *,
    face_enrollment_status: str,
    has_enrolled_photo: bool,
    biometric_consent_given: bool,
    require_biometric: bool,
    live_photo_captured: bool = False,
    blink_detected: bool = False,
) -> BiometricVerificationResult:
    """
    Evaluate face & liveness verification via an approved biometric provider.
    - Scoped strictly to the authenticated student's enrolled photograph_ref.
    - Never claims blink detection or a basic webcam selfie alone proves liveness.
    - Never fabricates a match when the biometric provider is unconfigured.
    """
    settings = get_settings()
    provider = (settings.FACE_VERIFICATION_PROVIDER or "unconfigured").strip().lower()

    if not has_enrolled_photo or face_enrollment_status in ("Not enrolled", "Pending"):
        return BiometricVerificationResult(
            provider=provider,
            verified=False,
            liveness_passed=False,
            confidence=None,
            status="enrollment_pending",
            message="Face enrollment pending. Please contact the authorized administrator.",
        )

    if not biometric_consent_given:
        return BiometricVerificationResult(
            provider=provider,
            verified=False,
            liveness_passed=False,
            confidence=None,
            status="consent_required",
            message="Student biometric notice/consent is required; manual alternative is available.",
        )

    if provider == "unconfigured":
        return BiometricVerificationResult(
            provider="unconfigured",
            verified=False,
            liveness_passed=False,
            confidence=None,
            status="service_unconfigured",
            message="Face verification service is not configured.",
        )

    if not live_photo_captured or not blink_detected:
        return BiometricVerificationResult(
            provider=provider,
            verified=False,
            liveness_passed=False,
            confidence=None,
            status="failed",
            message="Blink-to-capture live face frame is required for biometric verification.",
        )

    # External approved biometric provider SDK hook (requires configured endpoint & credentials)
    return BiometricVerificationResult(
        provider=provider,
        verified=False,
        liveness_passed=False,
        confidence=None,
        status="service_unconfigured",
        message="Face verification service is not configured.",
    )
