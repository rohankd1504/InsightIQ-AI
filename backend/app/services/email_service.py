import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.config import settings

logger = logging.getLogger(__name__)


def send_password_reset_email(to_email: str, reset_url: str, expire_minutes: int) -> None:
    """Send a password reset link via SMTP. Never logs the reset URL or token."""
    if not settings.is_smtp_configured:
        raise RuntimeError("SMTP is not configured (set SMTP_HOST and SMTP_FROM_EMAIL).")

    msg = EmailMessage()
    msg["Subject"] = f"{settings.APP_NAME} — Password Reset Request"
    msg["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
    msg["To"] = to_email

    msg.set_content(
        f"Hello,\n\n"
        f"We received a request to reset your {settings.APP_NAME} password.\n\n"
        f"Reset your password using this single-use link (expires in {expire_minutes} minutes):\n"
        f"{reset_url}\n\n"
        f"If you did not request this, you can safely ignore this email — your password will remain unchanged.\n"
    )

    msg.add_alternative(
        f"""\
        <html>
          <body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #111827;">
            <h2>{settings.APP_NAME} — Password Reset</h2>
            <p>We received a request to reset your password.</p>
            <p>Click the button below to choose a new password (minimum 12 characters). This link is single-use and expires in <strong>{expire_minutes} minutes</strong>.</p>
            <p style="margin: 24px 0;">
              <a href="{reset_url}" style="background: #4f46e5; color: #ffffff; padding: 12px 20px; border-radius: 8px; text-decoration: none; font-weight: 600;">
                Reset Password
              </a>
            </p>
            <p style="font-size: 12px; color: #6b7280;">If you did not request this reset, you can safely ignore this email.</p>
          </body>
        </html>
        """,
        subtype="html",
    )

    context = ssl.create_default_context()
    try:
        if settings.SMTP_USE_SSL:
            with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, context=context, timeout=15) as server:
                if settings.SMTP_USERNAME:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.send_message(msg)
        else:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
                server.ehlo()
                if settings.SMTP_USE_TLS:
                    server.starttls(context=context)
                    server.ehlo()
                if settings.SMTP_USERNAME:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.send_message(msg)
        logger.info("Password reset email dispatched via SMTP.")
    except Exception as exc:
        logger.error("SMTP password reset delivery failed: %s", exc.__class__.__name__)
        raise
