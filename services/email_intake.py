"""Email intake service — polls IMAP for new tickets.

Connects to MXRoute IMAP, fetches unread messages, parses them into
tickets, and marks them as read. Runs as a background task.
"""

import asyncio
import email
import email.policy
import imaplib
import logging
import re
from datetime import datetime, timezone
from email.utils import parseaddr
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import config
from database import async_session
from models.ticket import Ticket, TicketAction, EmailIntake, AuditLog
from engine.classifiers.rule_engine import classify_ticket, detect_domain
from engine.planners.plan_generator import generate_plan
from services.pii_service import scrub_text

log = logging.getLogger("maven.email_intake")

# Known HR senders (tickets from these are likely lifecycle events)
HR_SENDERS = {
    "courtney phox", "morgan hardeman", "josephine sarmiento",
    "carolina alburez",
}

# Patterns for extracting structured data from ticket subjects
TERM_FORM_RE = re.compile(
    r"(\d{1,2}[./]\d{1,2}[./]\d{2,4})\s+(.+?)[-–—]\s*[Tt]erm\s*[Ff]orm",
)
NEW_HIRE_RE = re.compile(
    r"(\d{1,2}[./]\d{1,2}[./]\d{2,4})\s+(.+?)[-–—]\s*[Nn]ew\s*[Hh]ire",
)


def parse_email_message(raw_bytes: bytes) -> dict:
    """Parse a raw email into structured fields."""
    msg = email.message_from_bytes(raw_bytes, policy=email.policy.default)

    subject = msg.get("Subject", "No Subject")
    from_name, from_addr = parseaddr(msg.get("From", ""))
    to_name, to_addr = parseaddr(msg.get("To", ""))
    message_id = msg.get("Message-ID", "")
    date_str = msg.get("Date", "")

    # Extract body
    body_text = ""
    body_html = ""
    if msg.is_multipart():
        for part in msg.walk():
            ct = part.get_content_type()
            if ct == "text/plain" and not body_text:
                body_text = part.get_content()
            elif ct == "text/html" and not body_html:
                body_html = part.get_content()
    else:
        ct = msg.get_content_type()
        content = msg.get_content()
        if ct == "text/plain":
            body_text = content
        elif ct == "text/html":
            body_html = content

    # Clean up body text
    if body_text:
        # Remove email signatures (common patterns)
        for sig_marker in ["\n-- \n", "\n___", "\nSent from my", "\nBest regards,"]:
            idx = body_text.find(sig_marker)
            if idx > 0:
                body_text = body_text[:idx].strip()
                break

    return {
        "subject": subject,
        "from_name": from_name,
        "from_addr": from_addr.lower(),
        "to_addr": to_addr.lower(),
        "message_id": message_id,
        "body_text": body_text,
        "body_html": body_html,
        "date": date_str,
    }


def extract_metadata_from_subject(subject: str) -> dict:
    """Extract structured data from known ticket formats."""
    metadata = {}

    # Term form: "4.5.26 John Smith- Term Form"
    m = TERM_FORM_RE.search(subject)
    if m:
        metadata["effective_date"] = m.group(1)
        metadata["employee_name"] = m.group(2).strip()
        metadata["form_type"] = "termination"
        return metadata

    # New hire: "4.5.26 Jane Doe - New Hire Form"
    m = NEW_HIRE_RE.search(subject)
    if m:
        metadata["start_date"] = m.group(1)
        metadata["employee_name"] = m.group(2).strip()
        metadata["form_type"] = "new_hire"
        return metadata

    return metadata


async def process_email(parsed: dict) -> Optional[int]:
    """Create a ticket from a parsed email. Returns ticket ID or None."""
    async with async_session() as db:
        # Check for duplicate
        existing = await db.execute(
            select(EmailIntake).where(EmailIntake.message_id == parsed["message_id"])
        )
        if existing.scalar_one_or_none():
            log.info(f"Duplicate email skipped: {parsed['message_id']}")
            return None

        # Detect domain from content
        domain = detect_domain(parsed["subject"], parsed["body_text"] or "")

        # Determine department from sender
        sender_name = (parsed["from_name"] or "").lower()
        department = "HR" if sender_name in HR_SENDERS else None

        # PII scrub description
        sanitized = scrub_text(parsed["body_text"]) if parsed["body_text"] else None

        # Create ticket
        ticket = Ticket(
            title=parsed["subject"],
            description=parsed["body_text"],
            description_sanitized=sanitized,
            source="email",
            request_user=parsed["from_name"] or parsed["from_addr"],
            request_email=parsed["from_addr"],
            department=department,
            domain=domain,
        )
        db.add(ticket)
        await db.flush()

        # Classify
        classification = classify_ticket(
            ticket.title, ticket.description or ""
        )
        ticket.category = classification["category"]
        ticket.subcategory = classification.get("subcategory")
        ticket.confidence = classification.get("confidence")
        ticket.classification_method = classification["method"]
        ticket.risk_level = classification.get("risk_level", "LOW")
        ticket.status = "classified"

        # Log classification
        db.add(TicketAction(
            ticket_id=ticket.id,
            action_type="classify",
            actor="MAVEN",
            description=f"Auto-classified from email: {ticket.category}/{ticket.subcategory} via {ticket.classification_method}",
            result=f"confidence={ticket.confidence}, risk={ticket.risk_level}",
            status="executed",
            dry_run=False,
        ))

        # Generate plan
        plan = generate_plan(ticket.category, ticket.subcategory, ticket.domain)
        if plan:
            from models.ticket import ResolutionPlan
            db.add(ResolutionPlan(
                ticket_id=ticket.id,
                plan_json=plan["steps"],
                ai_reasoning=plan.get("reasoning"),
                approval_tier=plan.get("approval_tier", "none"),
                risk_level=plan.get("risk_level", ticket.risk_level),
                status="draft",
            ))
            ticket.status = "planned"

        # Store email record
        db.add(EmailIntake(
            message_id=parsed["message_id"],
            from_address=parsed["from_addr"],
            to_address=parsed["to_addr"],
            subject=parsed["subject"],
            body_text=parsed["body_text"],
            body_html=parsed["body_html"],
            ticket_id=ticket.id,
            processed=True,
            processed_at=datetime.now(timezone.utc),
        ))

        # Audit
        db.add(AuditLog(
            entity_type="ticket", entity_id=ticket.id,
            action="email_intake", actor="MAVEN",
            details={
                "from": parsed["from_addr"],
                "subject": parsed["subject"],
                "category": ticket.category,
            },
        ))

        await db.commit()
        log.info(f"Ticket #{ticket.id} created from email: {parsed['subject']} → {ticket.category}")
        return ticket.id


async def poll_inbox():
    """Poll IMAP inbox for new unread messages."""
    if not config.IMAP_USER or not config.IMAP_PASS:
        log.warning("IMAP credentials not configured — email intake disabled")
        return 0

    processed = 0
    mail = None
    try:
        mail = imaplib.IMAP4_SSL(config.IMAP_HOST, config.IMAP_PORT)
        mail.login(config.IMAP_USER, config.IMAP_PASS)
        mail.select("INBOX")

        # Search for unread messages
        status, data = mail.search(None, "UNSEEN")
        if status != "OK" or not data[0]:
            return 0

        msg_ids = data[0].split()
        log.info(f"Found {len(msg_ids)} unread email(s)")

        for msg_id in msg_ids:
            try:
                status, msg_data = mail.fetch(msg_id, "(RFC822)")
                if status != "OK":
                    continue
                raw = msg_data[0][1]
                parsed = parse_email_message(raw)

                # Skip auto-replies and bounces
                if parsed["from_addr"].startswith(("mailer-daemon@", "postmaster@")):
                    log.info(f"Skipping auto-reply from {parsed['from_addr']}")
                    mail.store(msg_id, "+FLAGS", "\\Seen")
                    continue

                # Skip our own outbound emails
                if parsed["from_addr"] == config.IMAP_USER:
                    mail.store(msg_id, "+FLAGS", "\\Seen")
                    continue

                ticket_id = await process_email(parsed)
                if ticket_id:
                    processed += 1

                # Mark as read
                mail.store(msg_id, "+FLAGS", "\\Seen")

            except Exception as e:
                log.error(f"Error processing email {msg_id}: {e}")
                try:
                    async with async_session() as db:
                        db.add(EmailIntake(
                            message_id=f"error-{msg_id.decode()}",
                            error=str(e)[:1000],
                            processed=False,
                        ))
                        await db.commit()
                except Exception as db_err:
                    log.error(f"Failed to log email error: {db_err}")

    except Exception as e:
        log.error(f"IMAP connection error: {e}")
    finally:
        if mail:
            try:
                mail.logout()
            except Exception:
                pass

    return processed


async def email_intake_loop():
    """Background loop that continuously polls for new emails."""
    log.info(f"Email intake started — polling every {config.EMAIL_POLL_INTERVAL}s")
    consecutive_errors = 0
    while True:
        try:
            count = await poll_inbox()
            if count > 0:
                log.info(f"Processed {count} email(s)")
            consecutive_errors = 0  # Reset on success
        except asyncio.CancelledError:
            log.info("Email intake loop cancelled — shutting down")
            return
        except Exception as e:
            consecutive_errors += 1
            log.error(f"Email intake loop error (attempt {consecutive_errors}): {e}")

        # Exponential backoff: base interval * 2^errors, capped at 5 minutes
        backoff = min(config.EMAIL_POLL_INTERVAL * (2 ** consecutive_errors), 300)
        delay = config.EMAIL_POLL_INTERVAL if consecutive_errors == 0 else backoff
        await asyncio.sleep(delay)
