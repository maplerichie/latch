import smtplib
from email.message import EmailMessage

import httpx

from app.config import get_settings


def verification_message(email: str, token: str) -> tuple[str, str, str]:
    settings = get_settings()
    return (
        "Verify your Latch account",
        settings.email_from or settings.smtp_from,
        f"Verify your email to receive your download credits:\n\n{settings.app_base_url}/verify?token={token}\n\n"
        "This link expires in 24 hours. If you did not create this account, ignore this email.",
    )


def send_verification_email(email: str, token: str) -> None:
    settings = get_settings()
    subject, sender, body = verification_message(email, token)
    if settings.resend_api_key:
        try:
            response = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                json={"from": sender, "to": [email], "subject": subject, "text": body},
                timeout=15,
            )
            response.raise_for_status()
        except httpx.HTTPError:
            raise RuntimeError("Resend email delivery failed") from None
        return
    if not settings.smtp_host:
        return
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = email
    message.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)
