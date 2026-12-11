"""SMTP email delivery helpers (configured for Mailpit in local/Docker demo)."""

import smtplib
from email.message import EmailMessage
from typing import Optional, Tuple

from app.config import get_settings


def send_email(to_email: str, subject: str, body: str) -> None:
    """Send a plain-text email via configured SMTP server (e.g. Mailpit on port 1025)."""
    settings = get_settings()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.MAIL_FROM
    msg["To"] = to_email
    msg.set_content(body)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
        if settings.SMTP_USE_TLS:
            server.starttls()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)


def build_exam_start_email(
    center_name: str,
    center_code: str,
    paper_code: str,
    paper_title: str,
    assignment_code: Optional[str],
    request_code: str,
    scheduled_release_iso: str,
    approvals_count: int,
    required_approvals: int,
    authorized: bool,
    compact_token_b64u: Optional[str] = None,
    compact_token_bytes: Optional[int] = None,
    token_error: Optional[str] = None,
) -> Tuple[str, str]:
    """Build subject and body for exam-start notification emails."""
    if authorized:
        subject = (
            f"[Ghost Paper] Exam Start Time Reached — {paper_code} Authorized ({center_code})"
        )
        if compact_token_b64u:
            size_label = f" ({compact_token_bytes} bytes)" if compact_token_bytes else ""
            token_section = (
                f"Compact CBOR Release Token{size_label}:\n"
                f"{compact_token_b64u}\n\n"
                f"You may use this token to decrypt the paper offline or retrieve it online.\n\n"
            )
        elif token_error:
            token_section = (
                f"Compact CBOR Release Token could not be issued automatically: {token_error}\n\n"
            )
        else:
            token_section = (
                "The required number of trustees have authorized this release. "
                "You may now authorize release and retrieve/decrypt the examination paper.\n\n"
            )

        body = (
            f"Hello {center_name} ({center_code}),\n\n"
            f"The scheduled examination start time has been reached.\n\n"
            f"Paper: {paper_code} — {paper_title}\n"
            f"Assignment: {assignment_code or 'N/A'}\n"
            f"Release Request: {request_code}\n"
            f"Scheduled Start (UTC): {scheduled_release_iso}\n"
            f"Trustee Authorizations: {approvals_count} / {required_approvals} verified\n\n"
            f"{token_section}"
            f"— Ghost Paper Examination Authority\n"
        )
    else:
        subject = (
            f"[Ghost Paper] Missing Trustee Authorization — {paper_code} ({center_code})"
        )
        body = (
            f"Hello {center_name} ({center_code}),\n\n"
            f"The scheduled examination start time has been reached, however the required number "
            f"of trustees have NOT authorized this release yet.\n\n"
            f"Paper: {paper_code} — {paper_title}\n"
            f"Assignment: {assignment_code or 'N/A'}\n"
            f"Release Request: {request_code}\n"
            f"Scheduled Start (UTC): {scheduled_release_iso}\n"
            f"Trustee Authorizations: {approvals_count} / {required_approvals} verified\n\n"
            f"Release and decryption of this examination paper remain blocked until at least "
            f"{required_approvals} trustees submit valid Ed25519 authorizations.\n\n"
            f"— Ghost Paper Examination Authority\n"
        )
    return subject, body
