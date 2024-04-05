import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from app.core.config import settings


def send_email(to: str, subject: str, html_body: str) -> None:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = settings.EMAILS_FROM
    msg["To"] = to

    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.sendmail(settings.EMAILS_FROM, to, msg.as_string())
    except Exception as e:
        # log and continue — don't crash the request
        print(f"[EMAIL ERROR] {e}")


def send_verification_email(to: str, token: str) -> None:
    link = f"{settings.FRONTEND_URL}/verify-email?token={token}"
    html = f"""
    <h2>Verify your email</h2>
    <p>Click the link below to verify your account:</p>
    <a href="{link}" style="background:#4F46E5;color:white;padding:10px 20px;border-radius:5px;text-decoration:none;">
        Verify Email
    </a>
    <p>This link expires in 24 hours.</p>
    """
    send_email(to, "Verify your email address", html)


def send_password_reset_email(to: str, token: str) -> None:
    link = f"{settings.FRONTEND_URL}/reset-password?token={token}"
    html = f"""
    <h2>Reset your password</h2>
    <p>Click the link below to reset your password:</p>
    <a href="{link}" style="background:#DC2626;color:white;padding:10px 20px;border-radius:5px;text-decoration:none;">
        Reset Password
    </a>
    <p>This link expires in 1 hour. If you didn't request this, ignore this email.</p>
    """
    send_email(to, "Password reset request", html)
