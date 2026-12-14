
import smtplib
from email.message import EmailMessage

from app.core.config import (
    SMTP_HOST,
    SMTP_PORT,
    SMTP_EMAIL,
    SMTP_PASSWORD,
)


def send_email(to_email: str, subject: str, body: str):
    if not all([SMTP_HOST, SMTP_EMAIL, SMTP_PASSWORD]):
        raise RuntimeError("SMTP configuration is missing in .env")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = SMTP_EMAIL
    msg["To"] = to_email
    msg.set_content(body)

    if SMTP_PORT == 465:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as server:
            server.login(SMTP_EMAIL, SMTP_PASSWORD)
            server.send_message(msg)
    else:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_EMAIL, SMTP_PASSWORD)
            server.send_message(msg)


def send_otp_email(to_email: str, otp: str, purpose: str = "verification"):
    subject = "Your Snip verification code"

    body = f"""
Hello,

Your Snip {purpose} OTP is: {otp}

This OTP expires in 10 minutes and can only be used once.

If you did not request this, please ignore this email.

Regards,
Snip Team
"""

    send_email(to_email, subject, body)


def send_invitation_email(
    to_email: str,
    invitation_link: str,
    role: str,
    expiry_hours: int
):
    subject = "You are invited to join Snip"

    body = f"""
Hello,

You have been invited to join your team on Snip.

Your assigned role is: {role}

Click the link below to accept your invitation and set your password:

{invitation_link}

This link expires in {expiry_hours} hours and can only be used once.

If you were not expecting this invitation, please ignore this email.

Regards,
Snip Team
"""

    send_email(to_email, subject, body)


def send_password_reset_email(to_email: str, reset_link: str):
    subject = "Reset your Snip password"

    body = f"""
Hello,

We received a request to reset your Snip password.

Click the link below to set a new password:

{reset_link}

This link expires in 30 minutes and can only be used once.

If you did not request this, please ignore this email.

Regards,
Snip Team
"""

    send_email(to_email, subject, body)
