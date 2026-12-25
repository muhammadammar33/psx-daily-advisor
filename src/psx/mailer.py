"""Send the daily email via SMTP (Gmail by default).

Configured entirely through environment variables / GitHub Secrets — no
credentials in the repo:
  EMAIL_TO       recipient (your address)
  SMTP_HOST      default smtp.gmail.com
  SMTP_PORT      default 587
  SMTP_USER      the sending account (e.g. you@gmail.com)
  SMTP_PASSWORD  a Gmail *App Password* (not your normal password)
If SMTP_USER/PASSWORD are missing, sending is skipped (the dashboard still
updates), so the pipeline never fails just because email isn't configured yet.
"""
from __future__ import annotations

import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart


def send_email(subject: str, html_body: str) -> bool:
    to = os.environ.get("EMAIL_TO", "").strip()
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "").strip()
    # Use `or` so an env var that exists but is EMPTY (common when an optional
    # GitHub secret is unset) falls back to the default instead of crashing.
    host = (os.environ.get("SMTP_HOST") or "smtp.gmail.com").strip()
    port = int((os.environ.get("SMTP_PORT") or "587").strip())

    if not (to and user and password):
        print("Email not configured (EMAIL_TO / SMTP_USER / SMTP_PASSWORD) — skipping send.")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = to
    msg.attach(MIMEText("Open the dashboard for the full report.", "plain"))
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(host, port, timeout=30) as server:
        server.starttls()
        server.login(user, password)
        server.sendmail(user, [to], msg.as_string())
    print(f"Email sent to {to}.")
    return True
