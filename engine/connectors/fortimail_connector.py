"""FortiMail connector — quarantine management.

Handles: search quarantine, release emails, whitelist senders.
"""

import logging
from dataclasses import dataclass

import config

log = logging.getLogger("maven.connector.fortimail")


@dataclass
class FortiMailResult:
    success: bool
    action: str
    target: str
    details: str
    dry_run: bool = True


class FortiMailConnector:

    def __init__(self):
        self.dry_run = config.DRY_RUN

    async def search_quarantine(self, email: str) -> FortiMailResult:
        """Search quarantine for messages held for a user."""
        log.info(f"FortiMail search_quarantine: {email}")
        if self.dry_run:
            return FortiMailResult(True, "search_quarantine", email, f"[DRY RUN] Would search quarantine for {email}")
        # TODO: FortiMail REST API - GET /api/v1/PPolicy/quarantine
        return FortiMailResult(False, "search_quarantine", email, "FortiMail not connected")

    async def release_message(self, message_id: str) -> FortiMailResult:
        """Release a quarantined message."""
        log.info(f"FortiMail release: {message_id}")
        if self.dry_run:
            return FortiMailResult(True, "release_message", message_id, f"[DRY RUN] Would release message {message_id}")
        # TODO: FortiMail REST API - POST /api/v1/PPolicy/quarantine/release
        return FortiMailResult(False, "release_message", message_id, "FortiMail not connected")

    async def whitelist_sender(self, sender: str, recipient: str) -> FortiMailResult:
        """Add sender to whitelist for a recipient."""
        log.info(f"FortiMail whitelist: {sender} for {recipient}")
        if self.dry_run:
            return FortiMailResult(True, "whitelist_sender", sender, f"[DRY RUN] Would whitelist {sender} for {recipient}")
        return FortiMailResult(False, "whitelist_sender", sender, "FortiMail not connected")
