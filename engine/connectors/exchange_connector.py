"""Exchange connector — mailbox operations via Bridge Agent.

Handles: shared mailbox conversion, forwarding, mobile device management.
Executed as PowerShell Exchange Management Shell commands on-prem.
"""

import logging
from dataclasses import dataclass
from typing import Optional

import config

log = logging.getLogger("maven.connector.exchange")


@dataclass
class ExchangeResult:
    success: bool
    action: str
    target: str
    details: str
    dry_run: bool = True


class ExchangeConnector:

    def __init__(self):
        self.dry_run = config.DRY_RUN

    async def convert_to_shared(self, mailbox: str) -> ExchangeResult:
        """Convert user mailbox to shared (termination step)."""
        log.info(f"Exchange convert_to_shared: {mailbox} (dry_run={self.dry_run})")
        if self.dry_run:
            return ExchangeResult(True, "convert_to_shared", mailbox, f"[DRY RUN] Would convert {mailbox} to shared")
        # PowerShell: Set-Mailbox -Identity {mailbox} -Type Shared
        return ExchangeResult(False, "convert_to_shared", mailbox, "Bridge Agent not connected")

    async def set_forwarding(self, mailbox: str, forward_to: str) -> ExchangeResult:
        """Set email forwarding on a mailbox."""
        log.info(f"Exchange set_forwarding: {mailbox} -> {forward_to}")
        if self.dry_run:
            return ExchangeResult(True, "set_forwarding", mailbox, f"[DRY RUN] Would forward {mailbox} to {forward_to}")
        # PowerShell: Set-Mailbox -Identity {mailbox} -ForwardingAddress {forward_to}
        return ExchangeResult(False, "set_forwarding", mailbox, "Bridge Agent not connected")

    async def remove_forwarding(self, mailbox: str) -> ExchangeResult:
        """Remove email forwarding (rollback)."""
        if self.dry_run:
            return ExchangeResult(True, "remove_forwarding", mailbox, f"[DRY RUN] Would remove forwarding from {mailbox}")
        return ExchangeResult(False, "remove_forwarding", mailbox, "Bridge Agent not connected")

    async def list_mobile_devices(self, mailbox: str) -> ExchangeResult:
        """List mobile device partnerships."""
        if self.dry_run:
            return ExchangeResult(True, "list_mobile_devices", mailbox, f"[DRY RUN] Would list devices for {mailbox}")
        # PowerShell: Get-MobileDeviceStatistics -Mailbox {mailbox}
        return ExchangeResult(False, "list_mobile_devices", mailbox, "Bridge Agent not connected")

    async def unblock_device(self, mailbox: str, device_id: str) -> ExchangeResult:
        """Allow a blocked mobile device."""
        if self.dry_run:
            return ExchangeResult(True, "unblock_device", mailbox, f"[DRY RUN] Would unblock device {device_id}")
        # PowerShell: Set-CASMailbox -Identity {mailbox} -ActiveSyncAllowedDeviceIDs @{Add='{device_id}'}
        return ExchangeResult(False, "unblock_device", mailbox, "Bridge Agent not connected")

    async def wipe_device(self, mailbox: str, device_id: str) -> ExchangeResult:
        """Remote wipe a mobile device (termination)."""
        if self.dry_run:
            return ExchangeResult(True, "wipe_device", mailbox, f"[DRY RUN] Would wipe device {device_id}")
        return ExchangeResult(False, "wipe_device", mailbox, "Bridge Agent not connected")

    async def remove_all_devices(self, mailbox: str) -> ExchangeResult:
        """Remove all mobile device partnerships (termination)."""
        if self.dry_run:
            return ExchangeResult(True, "remove_all_devices", mailbox, f"[DRY RUN] Would remove all devices for {mailbox}")
        return ExchangeResult(False, "remove_all_devices", mailbox, "Bridge Agent not connected")
