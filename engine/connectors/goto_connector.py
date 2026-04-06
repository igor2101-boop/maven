"""GoTo Admin connector — phone system management.

Handles: number rolls, forwarding, license assignment.
"""

import logging
from dataclasses import dataclass

import config

log = logging.getLogger("maven.connector.goto")


@dataclass
class GoToResult:
    success: bool
    action: str
    target: str
    details: str
    dry_run: bool = True


class GoToConnector:

    def __init__(self):
        self.dry_run = config.DRY_RUN

    async def get_user(self, username: str) -> GoToResult:
        """Get user's GoTo configuration."""
        if self.dry_run:
            return GoToResult(True, "get_user", username, f"[DRY RUN] Would look up GoTo config for {username}")
        # TODO: GoTo Admin API - GET /admin/rest/v1/accounts/{accountKey}/users
        return GoToResult(False, "get_user", username, "GoTo API not connected")

    async def update_number(self, extension: str, new_number: str) -> GoToResult:
        """Update phone number assignment."""
        if self.dry_run:
            return GoToResult(True, "update_number", extension, f"[DRY RUN] Would update ext {extension} to {new_number}")
        return GoToResult(False, "update_number", extension, "GoTo API not connected")

    async def set_forwarding(self, extension: str, forward_to: str) -> GoToResult:
        """Set call forwarding."""
        if self.dry_run:
            return GoToResult(True, "set_forwarding", extension, f"[DRY RUN] Would forward ext {extension} to {forward_to}")
        return GoToResult(False, "set_forwarding", extension, "GoTo API not connected")

    async def assign_license(self, username: str, extension: str) -> GoToResult:
        """Assign GoTo license to user (onboarding)."""
        if self.dry_run:
            return GoToResult(True, "assign_license", username, f"[DRY RUN] Would assign license + ext {extension} to {username}")
        return GoToResult(False, "assign_license", username, "GoTo API not connected")

    async def remove_license(self, username: str) -> GoToResult:
        """Remove GoTo license (termination)."""
        if self.dry_run:
            return GoToResult(True, "remove_license", username, f"[DRY RUN] Would remove GoTo license from {username}")
        return GoToResult(False, "remove_license", username, "GoTo API not connected")
