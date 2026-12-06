"""Institutional email provider adapter for student OTP verification."""

import asyncio
from email.message import EmailMessage
import smtplib
from dataclasses import dataclass
from typing import Optional

from app.core.config import get_settings


@dataclass
class EmailSendResult:
    sent: bool
    provider: str
    message: str
    dev_otp_preview: Optional[str] = None


def _send_smtp_sync(to_email: str, subject: str, body: str) -> None:
    settings = get_settings()
    msg = EmailMessage()
    msg["From"] = settings.EMAIL_FROM
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
        server.starttls()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)


async def send_student_otp_email(to_email: str, roll_number: str, otp_code: str) -> EmailSendResult:
    """
    Send a 6-digit OTP to a verified @bvrit.ac.in student email.
    Never simulates email delivery in production.
    """
    settings = get_settings()
    provider = (settings.EMAIL_PROVIDER or "unconfigured").strip().lower()

    if provider == "smtp":
        if not settings.SMTP_HOST:
            return EmailSendResult(
                sent=False,
                provider="smtp",
                message="SMTP_HOST is not configured.",
            )
        subject = "SmartFace Attend - BVRIT | Verification Code"
        body = (
            f"Hello {roll_number},\n\n"
            f"Your SmartFace Attend - BVRIT verification code is: {otp_code}\n"
            "This code expires in 10 minutes. Do not share it with anyone.\n"
        )
        await asyncio.to_thread(_send_smtp_sync, to_email, subject, body)
        return EmailSendResult(
            sent=True,
            provider="smtp",
            message=f"Verification code sent to {to_email}.",
        )

    if provider == "dev_console" and settings.APP_ENV == "development":
        return EmailSendResult(
            sent=True,
            provider="dev_console",
            message=f"Development-only OTP generated for {to_email} (not sent via external email).",
            dev_otp_preview=otp_code,
        )

    return EmailSendResult(
        sent=False,
        provider="unconfigured",
        message=(
            "Institutional email OTP provider is not configured. "
            "Set EMAIL_PROVIDER=smtp (with SMTP credentials) in backend/.env."
        ),
    )
