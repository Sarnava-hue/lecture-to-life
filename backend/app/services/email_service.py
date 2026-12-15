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
    """Send password reset instructions via SMTP or an injected notifier."""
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
        _deliver(msg)
        return

    logger.warning("Recovery email skipped because SMTP is not configured.")


def _deliver(msg: EmailMessage) -> None:
    if not settings.SMTP_HOST.strip():
        raise OSError("Mail service is not configured")
    with smtplib.SMTP(settings.SMTP_HOST.strip(), settings.SMTP_PORT, timeout=10) as smtp:
        if settings.SMTP_USE_TLS:
            smtp.starttls()
        if settings.SMTP_USER.strip():
            smtp.login(settings.SMTP_USER.strip(), settings.SMTP_PASSWORD)
        smtp.send_message(msg)


def send_account_message(address: str, code: str | None = None) -> None:
    message = EmailMessage()
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = address
    if code:
        message["Subject"] = "Confirm your Lecture to Life email"
        message.set_content(f"Enter this code in Settings within 15 minutes.\n\n{code}\n\n"
                            "If you did not request this, ignore this message.")
    else:
        message["Subject"] = "Your Lecture to Life sign-in address changed"
        message.set_content("Your sign-in address was changed. If this was unexpected, contact your administrator.")
    _deliver(message)
