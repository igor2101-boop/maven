"""Email notification service — sends updates to ticket requesters.

Uses SMTP via MXRoute to send from maven@meridiam.co.
"""

import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional

import config

log = logging.getLogger("maven.notify")


def send_notification(
    to_email: str,
    subject: str,
    body_text: str,
    body_html: Optional[str] = None,
    reply_to: Optional[str] = None,
) -> bool:
    """Send an email notification.

    Returns True on success, False on failure.
    """
    if not config.IMAP_USER or not config.IMAP_PASS:
        log.warning("SMTP credentials not configured — notification skipped")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = f"MAVEN Support <{config.IMAP_USER}>"
        msg["To"] = to_email
        msg["Subject"] = subject
        if reply_to:
            msg["Reply-To"] = reply_to

        msg.attach(MIMEText(body_text, "plain"))
        if body_html:
            msg.attach(MIMEText(body_html, "html"))

        with smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT) as server:
            server.login(config.IMAP_USER, config.IMAP_PASS)
            server.send_message(msg)

        log.info(f"Notification sent to {to_email}: {subject}")
        return True

    except Exception as e:
        log.error(f"Failed to send notification to {to_email}: {e}")
        return False


def send_ticket_created(to_email: str, ticket_id: int, title: str):
    """Notify user that their ticket was received."""
    subject = f"[MAVEN #{ticket_id}] Ticket Received: {title}"
    body = f"""Hello,

Your support request has been received and assigned ticket #{ticket_id}.

Subject: {title}

Our system is reviewing your request and will take action shortly.
You will receive updates as your ticket progresses.

— MAVEN (Automated IT Support)
"""
    return send_notification(to_email, subject, body)


def send_ticket_resolved(to_email: str, ticket_id: int, title: str, resolution: str):
    """Notify user that their ticket was resolved."""
    subject = f"[MAVEN #{ticket_id}] Resolved: {title}"
    body = f"""Hello,

Your support ticket #{ticket_id} has been resolved.

Subject: {title}

Resolution:
{resolution}

If you still need help, please reply to this email or submit a new request.

— MAVEN (Automated IT Support)
"""
    return send_notification(to_email, subject, body)


def send_ticket_needs_info(to_email: str, ticket_id: int, title: str, question: str):
    """Ask user for additional information."""
    subject = f"[MAVEN #{ticket_id}] Information Needed: {title}"
    body = f"""Hello,

Regarding your ticket #{ticket_id}: {title}

We need the following information to proceed:

{question}

Please reply to this email with the requested details.

— MAVEN (Automated IT Support)
"""
    return send_notification(to_email, subject, body)


def send_approval_request(
    to_email: str, ticket_id: int, title: str,
    plan_summary: str, approval_tier: str,
):
    """Notify tech/manager that approval is needed."""
    subject = f"[MAVEN #{ticket_id}] Approval Required ({approval_tier}): {title}"
    body = f"""Approval required for ticket #{ticket_id}.

Subject: {title}
Approval tier: {approval_tier}

Proposed actions:
{plan_summary}

Please log in to the MAVEN dashboard to approve or deny:
https://maven.meridiam.co/

— MAVEN (Automated IT Support)
"""
    return send_notification(to_email, subject, body)
