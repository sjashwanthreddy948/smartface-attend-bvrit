"""Explainable multi-signal anomaly detection engine for proxy and suspicious-attempt analysis."""

from dataclasses import dataclass
from typing import List, Optional

from app.models.attendance import SuspiciousReviewStatus


@dataclass
class AnomalyEvaluation:
    risk_score: int
    signals: List[str]
    review_status: SuspiciousReviewStatus
    reason_summary: str


def evaluate_attendance_anomalies(
    *,
    inside_geofence: bool,
    accuracy_meters: Optional[float],
    max_accuracy_threshold: float,
    target_accuracy_threshold: float,
    device_reused_by_other_student: bool,
    recent_failed_attempts: int,
    biometric_failed: bool,
) -> AnomalyEvaluation:
    """
    Compute an explainable risk score and review status.
    Never treats a single weak signal as automatic proof of proxy attendance.
    """
    score = 0
    signals: List[str] = []

    if not inside_geofence:
        score += 45
        signals.append("Location outside authorized building geofence")

    if accuracy_meters is not None:
        if accuracy_meters > max_accuracy_threshold:
            score += 20
            signals.append(
                f"Low GPS accuracy ({accuracy_meters:.1f}m > {max_accuracy_threshold:.0f}m max threshold)"
            )
        elif accuracy_meters > target_accuracy_threshold:
            score += 8
            signals.append(
                f"Moderate GPS accuracy ({accuracy_meters:.1f}m > {target_accuracy_threshold:.0f}m target)"
            )

    if device_reused_by_other_student:
        score += 40
        signals.append("Device identifier reused across multiple student accounts in this session")

    if recent_failed_attempts >= 2:
        score += 15
        signals.append(f"Repeated verification failures ({recent_failed_attempts} prior failed attempts)")

    if biometric_failed:
        score += 35
        signals.append("Biometric/liveness verification did not pass")

    score = min(100, score)

    if score >= 60:
        status = SuspiciousReviewStatus.HIGH_PRIORITY
    elif score >= 20:
        status = SuspiciousReviewStatus.NEEDS_REVIEW
    else:
        status = SuspiciousReviewStatus.NORMAL

    summary = "; ".join(signals) if signals else "All checked signals within normal parameters."
    return AnomalyEvaluation(
        risk_score=score,
        signals=signals,
        review_status=status,
        reason_summary=summary,
    )
