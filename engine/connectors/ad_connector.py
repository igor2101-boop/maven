"""Active Directory connector — executes AD operations via Bridge Agent.

All methods return standardized results. In DRY_RUN mode, they log
the intended action without executing.

When Bridge Agent is connected, these commands are sent over WSS
and executed as PowerShell AD Module commands on-prem.
"""

import logging
from dataclasses import dataclass
from typing import Optional

import config

log = logging.getLogger("maven.connector.ad")


@dataclass
class ADResult:
    success: bool
    action: str
    target: str
    details: str
    dry_run: bool = True
    raw_output: Optional[str] = None


class ADConnector:
    """Active Directory operations via Bridge Agent."""

    def __init__(self):
        self.dry_run = config.DRY_RUN
        self.domain = config.DOMAINS.get(config.DEFAULT_DOMAIN, {}).get("ad_domain", "mdlab.local")

    async def unlock_account(self, username: str) -> ADResult:
        """Unlock a locked AD account."""
        log.info(f"AD unlock_account: {username} (dry_run={self.dry_run})")
        if self.dry_run:
            return ADResult(True, "unlock_account", username, f"[DRY RUN] Would unlock {username}@{self.domain}")
        # TODO: Send via Bridge Agent WSS
        # PowerShell: Unlock-ADAccount -Identity {username}
        return ADResult(False, "unlock_account", username, "Bridge Agent not connected", dry_run=False)

    async def reset_password(self, username: str, require_change: bool = True) -> ADResult:
        """Reset user password to a temporary value."""
        log.info(f"AD reset_password: {username} (dry_run={self.dry_run})")
        if self.dry_run:
            return ADResult(True, "reset_password", username, f"[DRY RUN] Would reset password for {username}@{self.domain}")
        # TODO: Send via Bridge Agent WSS
        # PowerShell: Set-ADAccountPassword -Identity {username} -Reset -NewPassword (ConvertTo-SecureString -AsPlainText "{temp}" -Force)
        # PowerShell: Set-ADUser -Identity {username} -ChangePasswordAtLogon $true
        return ADResult(False, "reset_password", username, "Bridge Agent not connected", dry_run=False)

    async def disable_account(self, username: str) -> ADResult:
        """Disable an AD account (termination step)."""
        log.info(f"AD disable_account: {username} (dry_run={self.dry_run})")
        if self.dry_run:
            return ADResult(True, "disable_account", username, f"[DRY RUN] Would disable {username}@{self.domain}")
        # PowerShell: Disable-ADAccount -Identity {username}
        return ADResult(False, "disable_account", username, "Bridge Agent not connected", dry_run=False)

    async def enable_account(self, username: str) -> ADResult:
        """Enable a disabled AD account (rollback)."""
        log.info(f"AD enable_account: {username} (dry_run={self.dry_run})")
        if self.dry_run:
            return ADResult(True, "enable_account", username, f"[DRY RUN] Would enable {username}@{self.domain}")
        return ADResult(False, "enable_account", username, "Bridge Agent not connected", dry_run=False)

    async def get_user_info(self, username: str) -> ADResult:
        """Get user details from AD."""
        log.info(f"AD get_user_info: {username}")
        if self.dry_run:
            return ADResult(True, "get_user_info", username, f"[DRY RUN] Would query {username}@{self.domain}")
        # PowerShell: Get-ADUser -Identity {username} -Properties *
        return ADResult(False, "get_user_info", username, "Bridge Agent not connected", dry_run=False)

    async def add_to_group(self, username: str, group: str) -> ADResult:
        """Add user to an AD group."""
        log.info(f"AD add_to_group: {username} -> {group} (dry_run={self.dry_run})")
        if self.dry_run:
            return ADResult(True, "add_to_group", username, f"[DRY RUN] Would add {username} to {group}")
        # PowerShell: Add-ADGroupMember -Identity {group} -Members {username}
        return ADResult(False, "add_to_group", username, "Bridge Agent not connected", dry_run=False)

    async def remove_from_group(self, username: str, group: str) -> ADResult:
        """Remove user from an AD group."""
        log.info(f"AD remove_from_group: {username} from {group} (dry_run={self.dry_run})")
        if self.dry_run:
            return ADResult(True, "remove_from_group", username, f"[DRY RUN] Would remove {username} from {group}")
        # PowerShell: Remove-ADGroupMember -Identity {group} -Members {username} -Confirm:$false
        return ADResult(False, "remove_from_group", username, "Bridge Agent not connected", dry_run=False)

    async def move_to_ou(self, username: str, target_ou: str) -> ADResult:
        """Move user to a different OU."""
        log.info(f"AD move_to_ou: {username} -> {target_ou} (dry_run={self.dry_run})")
        if self.dry_run:
            return ADResult(True, "move_to_ou", username, f"[DRY RUN] Would move {username} to {target_ou}")
        return ADResult(False, "move_to_ou", username, "Bridge Agent not connected", dry_run=False)

    async def create_user(self, username: str, first_name: str, last_name: str,
                          department: str, manager: str, **kwargs) -> ADResult:
        """Create a new AD user (onboarding)."""
        log.info(f"AD create_user: {username} (dry_run={self.dry_run})")
        if self.dry_run:
            return ADResult(True, "create_user", username,
                          f"[DRY RUN] Would create {first_name} {last_name} ({username}) in {department}")
        return ADResult(False, "create_user", username, "Bridge Agent not connected", dry_run=False)

    async def search_user(self, query: str) -> ADResult:
        """Search for users in AD."""
        log.info(f"AD search_user: {query}")
        if self.dry_run:
            return ADResult(True, "search_user", query, f"[DRY RUN] Would search AD for '{query}'")
        return ADResult(False, "search_user", query, "Bridge Agent not connected", dry_run=False)
