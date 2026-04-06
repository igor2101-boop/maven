"""ScreenConnect connector — remote session management.

Layer 2: scripted remote access with user visibility.
Layer 3: interactive remote desktop (tech takes control).

Uses ScreenConnect REST API for session management and command execution.
"""

import logging
from dataclasses import dataclass
from typing import Optional

import config

log = logging.getLogger("maven.connector.screenconnect")


@dataclass
class SCResult:
    success: bool
    action: str
    target: str
    details: str
    dry_run: bool = True
    session_id: Optional[str] = None


class ScreenConnectConnector:

    def __init__(self):
        self.dry_run = config.DRY_RUN
        self.base_url = config.SC_BASE_URL
        self.api_key = config.SC_API_KEY

    async def find_session(self, hostname: str) -> SCResult:
        """Find an active ScreenConnect session for a machine."""
        log.info(f"SC find_session: {hostname}")
        if self.dry_run:
            return SCResult(True, "find_session", hostname, f"[DRY RUN] Would search for SC session: {hostname}")
        # TODO: ScreenConnect API - GET /Services/PageService.ashx/GetSessions
        return SCResult(False, "find_session", hostname, "ScreenConnect not connected")

    async def run_command(self, session_id: str, command: str) -> SCResult:
        """Execute a command on a remote machine via ScreenConnect."""
        log.info(f"SC run_command on {session_id}: {command[:100]}...")
        if self.dry_run:
            return SCResult(True, "run_command", session_id,
                          f"[DRY RUN] Would execute via SC: {command[:200]}", session_id=session_id)
        # TODO: ScreenConnect API - POST /Services/PageService.ashx/AddSessionEvent (RunCommand)
        return SCResult(False, "run_command", session_id, "ScreenConnect not connected")

    async def get_machine_info(self, session_id: str) -> SCResult:
        """Get machine details from ScreenConnect session."""
        if self.dry_run:
            return SCResult(True, "get_machine_info", session_id, f"[DRY RUN] Would get info for session {session_id}")
        return SCResult(False, "get_machine_info", session_id, "ScreenConnect not connected")

    async def create_access_session(self, hostname: str, tech_name: str) -> SCResult:
        """Create an interactive remote session for a tech (Layer 3)."""
        log.info(f"SC create_access_session: {hostname} for {tech_name}")
        if self.dry_run:
            return SCResult(True, "create_access_session", hostname,
                          f"[DRY RUN] Would create interactive session for {tech_name} on {hostname}")
        return SCResult(False, "create_access_session", hostname, "ScreenConnect not connected")
