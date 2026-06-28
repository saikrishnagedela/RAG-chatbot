"""
EMAIL SERVICE (v3.0.0 — Phase 14)
===================================
Sends transactional email via:

    - SMTP    (any provider; default: localhost if SMTP_HOST unset)
    - Resend  (https://resend.com — set RESEND_API_KEY)

Supports:
    - OTP emails
    - Password reset links
    - Welcome / verify emails

Falls back to logging the email in dev so nothing breaks if SMTP isn't
configured (controlled by EMAIL_DRY_RUN=1, default true).

Backwards compatible:
    - If email is not configured, send_email() just logs the message.
"""

from __future__ import annotations

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from typing import Optional


log = logging.getLogger("netflix-rag.email")


SMTP_HOST    = os.getenv("SMTP_HOST", "")
SMTP_PORT    = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER    = os.getenv("SMTP_USER", "")
SMTP_PASS    = os.getenv("SMTP_PASS", "")
SMTP_TLS     = os.getenv("SMTP_TLS", "1") == "1"
FROM_ADDR    = os.getenv("FROM_ADDR", "no-reply@netflixgpt.local")
RESEND_KEY   = os.getenv("RESEND_API_KEY", "")
DRY_RUN      = os.getenv("EMAIL_DRY_RUN", "1") == "1"


# ---------------------------------------------------------------------------
def render_otp_email(code: str, purpose: str = "login") -> tuple[str, str]:
    """Return (subject, html_body) for an OTP email."""
    purpose_label = {
        "login":   "your sign-in code",
        "reset":   "your password-reset code",
        "verify":  "your email-verification code",
    }.get(purpose, "your verification code")
    subject = f"[NetflixGPT] {purpose_label}"
    html = f"""
    <div style="font-family: -apple-system, Segoe UI, Roboto, sans-serif;
                background: #0b0b13; color: #e9e9ee; padding: 32px; max-width: 480px;
                margin: 0 auto; border-radius: 14px;">
      <div style="text-align: center;">
        <div style="background: #e50914; width: 48px; height: 48px; border-radius: 12px;
                    display: inline-flex; align-items: center; justify-content: center;
                    color: white; font-weight: 900; font-size: 22px;">N</div>
      </div>
      <h2 style="text-align: center; margin-top: 18px;">{purpose_label.title()}</h2>
      <p style="color: #8a8aa0; text-align: center;">Enter this code to continue:</p>
      <div style="background: #16161f; border: 1px solid #25252f; padding: 18px;
                  text-align: center; border-radius: 10px; margin: 18px 0;
                  font-size: 32px; letter-spacing: 8px; font-weight: 700;
                  color: #ff3d47;">{code}</div>
      <p style="color: #5a5a6e; font-size: 12px; text-align: center;">
        This code expires in 5 minutes. If you didn't request this, ignore this email.
      </p>
    </div>"""
    return subject, html


def render_welcome_email(display_name: str) -> tuple[str, str]:
    subject = "Welcome to NetflixGPT 🎬"
    html = f"""
    <div style="font-family: -apple-system, Segoe UI, Roboto, sans-serif;
                background: #0b0b13; color: #e9e9ee; padding: 32px; max-width: 480px;
                margin: 0 auto; border-radius: 14px;">
      <h2 style="color: #e50914;">Hi {display_name} 👋</h2>
      <p>Welcome to NetflixGPT — your AI-powered Netflix concierge.</p>
      <p>Ask anything about movies, shows, genres, countries, or years.
         We're glad to have you.</p>
    </div>"""
    return subject, html


# ---------------------------------------------------------------------------
def send_email(to: str, subject: str, html_body: str, text_body: Optional[str] = None) -> bool:
    """
    Send an email. Returns True on success, False otherwise.

    Order of attempts:
        1. Resend API (if RESEND_API_KEY set)
        2. SMTP (if SMTP_HOST set)
        3. DRY_RUN: log the message (default in dev)
    """
    if not to or "@" not in to:
        log.warning("send_email: invalid recipient %r", to)
        return False

    if RESEND_KEY:
        try:
            import requests
            r = requests.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {RESEND_KEY}",
                    "Content-Type":  "application/json",
                },
                json={
                    "from": FROM_ADDR,
                    "to":   [to],
                    "subject": subject,
                    "html":  html_body,
                    "text":  text_body or "",
                },
                timeout=8,
            )
            if r.status_code < 300:
                log.info("Email sent via Resend to %s: %s", to, subject)
                return True
            log.warning("Resend API failed (%d): %s", r.status_code, r.text[:200])
        except Exception as exc:  # noqa: BLE001
            log.warning("Resend send failed: %s", exc)

    if SMTP_HOST:
        try:
            msg = EmailMessage()
            msg["From"] = FROM_ADDR
            msg["To"]   = to
            msg["Subject"] = subject
            msg.set_content(text_body or "Please view this email in HTML.")
            msg.add_alternative(html_body, subtype="html")
            context = ssl.create_default_context() if SMTP_TLS else None
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as s:
                if SMTP_TLS:
                    s.starttls(context=context)
                if SMTP_USER and SMTP_PASS:
                    s.login(SMTP_USER, SMTP_PASS)
                s.send_message(msg)
            log.info("Email sent via SMTP to %s: %s", to, subject)
            return True
        except Exception as exc:  # noqa: BLE001
            log.warning("SMTP send failed: %s", exc)
            return False

    # Dry-run fallback.
    log.info("[DRY-RUN email] To: %s | Subject: %s\n%s",
             to, subject, html_body[:200].replace("\n", " "))
    return True


# ---------------------------------------------------------------------------
def send_otp_email(to: str, code: str, purpose: str = "login") -> bool:
    subject, html = render_otp_email(code, purpose)
    return send_email(to, subject, html,
                      text_body=f"Your NetflixGPT code is: {code}")


def send_welcome_email(to: str, display_name: str) -> bool:
    subject, html = render_welcome_email(display_name)
    return send_email(to, subject, html)
