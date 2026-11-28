"""Free email reminder sender using standard Gmail SMTP (no Google Cloud API needed)."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any, Optional

from app.config import REMINDER_TO_EMAIL, SMTP_APP_PASSWORD, SMTP_EMAIL


def is_smtp_configured() -> bool:
    return bool(SMTP_EMAIL and SMTP_APP_PASSWORD)


def send_reminder_email(
    subject: str,
    body: str,
    to_email: Optional[str] = None,
) -> dict[str, Any]:
    """Send a reminder email via Gmail SMTP using a free Google App Password."""
    if not is_smtp_configured():
        return {
            "error": (
                "Email reminders are not configured yet. Add SMTP_EMAIL and SMTP_APP_PASSWORD "
                "(from https://myaccount.google.com/apppasswords) in your .env file."
            )
        }

    recipient = (to_email or REMINDER_TO_EMAIL or SMTP_EMAIL).strip()
    msg = EmailMessage()
    msg["From"] = SMTP_EMAIL
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as server:
            server.login(SMTP_EMAIL, SMTP_APP_PASSWORD)
            server.send_message(msg)
        return {"status": "sent", "to": recipient, "subject": subject}
    except Exception as exc:
        return {"error": f"Failed to send email: {exc}"}
