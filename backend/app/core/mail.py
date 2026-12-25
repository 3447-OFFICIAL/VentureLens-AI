"""Optional outgoing email. Without SMTP_HOST, admins pass links on themselves."""

import logging
import smtplib
import ssl
from email.message import EmailMessage

from .config import settings

logger = logging.getLogger("venturelens.mail")


def send(to: str, subject: str, body: str) -> bool:
    if not settings.SMTP_HOST:
        return False
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = settings.MAIL_FROM, to, subject
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            server.starttls(context=ssl.create_default_context())
            if settings.SMTP_USER:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD or "")
            server.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        logger.exception("Email could not be sent")
        return False
