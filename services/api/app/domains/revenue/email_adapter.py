"""Transactional email adapter (Resend HTTP API) with strict draft-only safety default.

Never sends real emails when `EMAIL_PROVIDER=draft_only` (the default).
Uses deterministic Idempotency-Key headers and marks ambiguous network errors as
`delivery_unknown` so workers NEVER blindly resend.
"""

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from typing import Any

import httpx


def build_deterministic_reminder_email(
    *,
    invoice_number: str,
    brand_name: str,
    open_receivable_minor: int,
    currency: str,
    due_date: str | None,
    slot: str,
    sender_name: str,
) -> tuple[str, str]:
    """Deterministic reminder wording — never invents amounts, numbers, or threats."""
    amount_display = f"{currency} {open_receivable_minor / 100:,.2f}"
    due_text = due_date or "pending payment anchor"
    subject = f"Payment reminder: Invoice {invoice_number} ({amount_display})"
    if slot.startswith("due+"):
        intro = f"This is a friendly follow-up regarding Invoice {invoice_number} for {brand_name}, which was due on {due_text}."
    elif slot == "due_day":
        intro = f"This is a gentle reminder that Invoice {invoice_number} for {brand_name} is due today ({due_text})."
    else:
        intro = f"Sharing a quick heads-up that Invoice {invoice_number} for {brand_name} is coming due on {due_text}."

    body = (
        f"Hi,\n\n"
        f"{intro}\n\n"
        f"Current open balance: {amount_display}\n"
        f"Invoice reference: {invoice_number}\n\n"
        f"If payment has already been initiated, please share the bank reference/UTR so we can update our records.\n\n"
        f"Best regards,\n"
        f"{sender_name}"
    )
    return subject, body


def send_email_safe(
    *,
    provider: str,
    api_key: str,
    from_address: str,
    to_email: str,
    subject: str,
    body: str,
    idempotency_key: str,
    smtp_password: str = "",
    timeout: int = 20,
) -> dict[str, Any]:
    """Send via Brevo, Resend, or Gmail SMTP if configured; otherwise stay safely in `draft` mode."""
    if provider == "brevo":
        if not api_key or not from_address:
            return {"state": "draft", "provider_message_id": None, "note": "Missing EMAIL_API_KEY (Brevo) or EMAIL_FROM_ADDRESS."}
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(
                    "https://api.brevo.com/v3/smtp/email",
                    headers={"api-key": api_key, "Content-Type": "application/json", "Accept": "application/json"},
                    json={
                        "sender": {"email": from_address},
                        "to": [{"email": to_email}],
                        "subject": subject,
                        "textContent": body,
                    },
                )
        except httpx.TimeoutException:
            return {"state": "delivery_unknown", "provider_message_id": None, "note": "Brevo timeout; reconcile before retrying."}
        except httpx.HTTPError as exc:
            return {"state": "failed", "provider_message_id": None, "note": str(exc)}
        if resp.status_code in (200, 201, 202):
            return {
                "state": "sent",
                "provider_message_id": (resp.json() or {}).get("messageId"),
                "note": "Accepted by Brevo API (free tier: 300 emails/day).",
            }
        return {"state": "failed", "provider_message_id": None, "note": f"Brevo HTTP {resp.status_code}: {resp.text[:200]}"}

    if provider == "gmail_smtp":
        if not from_address or not smtp_password:
            return {"state": "draft", "provider_message_id": None, "note": "Missing EMAIL_FROM_ADDRESS or SMTP_PASSWORD."}
        msg = EmailMessage()
        msg["From"] = from_address
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ctx, timeout=timeout) as smtp:
                smtp.login(from_address, smtp_password)
                smtp.send_message(msg)
            return {"state": "sent", "provider_message_id": f"gmail:{idempotency_key[:24]}", "note": "Sent via Gmail SMTP."}
        except TimeoutError:
            return {"state": "delivery_unknown", "provider_message_id": None, "note": "SMTP timeout; reconcile before retrying."}
        except Exception as exc:
            return {"state": "failed", "provider_message_id": None, "note": f"Gmail SMTP error: {exc}"}

    if provider != "resend" or not api_key or not from_address:
        return {
            "state": "draft",
            "provider_message_id": None,
            "note": "EMAIL_PROVIDER=draft_only (or missing key/from address) — saved as draft, no email sent.",
        }

    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Idempotency-Key": idempotency_key,
                    "Content-Type": "application/json",
                },
                json={
                    "from": from_address,
                    "to": [to_email],
                    "subject": subject,
                    "text": body,
                },
            )
    except httpx.TimeoutException:
        # Ambiguous outcome — NEVER blindly resend!
        return {"state": "delivery_unknown", "provider_message_id": None, "note": "Network timeout; reconcile before retrying."}
    except httpx.HTTPError as exc:
        return {"state": "failed", "provider_message_id": None, "note": str(exc)}

    if resp.status_code in (200, 201):
        return {
            "state": "sent",
            "provider_message_id": (resp.json() or {}).get("id"),
            "note": "Accepted by Resend API (track webhook for delivered/bounced).",
        }
    return {"state": "failed", "provider_message_id": None, "note": f"Resend HTTP {resp.status_code}: {resp.text[:200]}"}
