import logging
import smtplib
from collections.abc import Callable
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger(__name__)


def dispatch_password_reset_email(
    recipient_email: str,
    raw_token: str,
    notifier: Callable[[str, str, str], None] | None = None,
) -> None:
    """Send password reset instructions via SMTP or dev logger/test hook."""
    frontend_base = settings.FRONTEND_URL.rstrip("/")
    reset_url = f"{frontend_base}/reset-password?token={raw_token}"

    if notifier is not None:
        notifier(recipient_email, raw_token, reset_url)
        return

    if settings.SMTP_HOST.strip():
        msg = EmailMessage()
        msg["Subject"] = "Reset your Lecture-to-Life password"
        msg["From"] = settings.SMTP_FROM_EMAIL
        msg["To"] = recipient_email
        msg.set_content(
            "You requested a password reset for your Lecture-to-Life account.\n\n"
            f"Reset your password using this link (expires in {settings.PASSWORD_RESET_EXPIRE_MINUTES} minutes):\n"
            f"{reset_url}\n\n"
            "If you did not request this, you can safely ignore this email."
        )
        with smtplib.SMTP(settings.SMTP_HOST.strip(), settings.SMTP_PORT, timeout=10) as smtp:
            if settings.SMTP_USE_TLS:
                smtp.starttls()
            if settings.SMTP_USER.strip():
                smtp.login(settings.SMTP_USER.strip(), settings.SMTP_PASSWORD)
            smtp.send_message(msg)
        return

    if settings.ENVIRONMENT.lower() in {"development", "test"}:
        logger.info(
            "Password reset requested for %s (SMTP not configured). Dev reset link: %s",
            recipient_email,
            reset_url,
        )
    else:
        logger.warning(
            "Password reset requested for %s, but SMTP_HOST is not configured.",
            recipient_email,
        )
