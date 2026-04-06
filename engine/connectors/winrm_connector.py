"""WinRM connector — remote PowerShell execution on workstations.

Layer 1 remote access: silent background execution.
Runs PowerShell commands via WinRM (port 5985/5986) through Bridge Agent.
"""

import logging
import re
from dataclasses import dataclass

import config

log = logging.getLogger("maven.connector.winrm")

# Strict validation patterns to prevent command injection
_HOSTNAME_RE = re.compile(r'^[a-zA-Z0-9._-]{1,253}$')
_DRIVE_LETTER_RE = re.compile(r'^[A-Za-z]$')
_UNC_PATH_RE = re.compile(r'^\\\\[a-zA-Z0-9._-]+\\[a-zA-Z0-9._$/\\-]+$')
_ADAPTER_RE = re.compile(r'^[a-zA-Z0-9 _-]{1,50}$')


def _validate_hostname(hostname: str) -> str:
    if not _HOSTNAME_RE.match(hostname):
        raise ValueError(f"Invalid hostname: {hostname!r}")
    return hostname


def _validate_drive_letter(letter: str) -> str:
    if not _DRIVE_LETTER_RE.match(letter):
        raise ValueError(f"Invalid drive letter: {letter!r}")
    return letter


def _validate_unc_path(path: str) -> str:
    if not _UNC_PATH_RE.match(path):
        raise ValueError(f"Invalid UNC path: {path!r}")
    return path


def _validate_adapter(adapter: str) -> str:
    if not _ADAPTER_RE.match(adapter):
        raise ValueError(f"Invalid adapter name: {adapter!r}")
    return adapter


@dataclass
class WinRMResult:
    success: bool
    action: str
    target: str
    details: str
    dry_run: bool = True
    stdout: str = ""
    stderr: str = ""


class WinRMConnector:

    def __init__(self):
        self.dry_run = config.DRY_RUN

    async def execute_command(self, hostname: str, command: str) -> WinRMResult:
        """Execute a PowerShell command on a remote workstation."""
        hostname = _validate_hostname(hostname)
        log.info(f"WinRM execute on {hostname}: {command[:100]}... (dry_run={self.dry_run})")
        if self.dry_run:
            return WinRMResult(True, "execute_command", hostname,
                             f"[DRY RUN] Would execute on {hostname}: {command[:200]}")
        # TODO: Send via Bridge Agent WSS → pywinrm on-prem
        return WinRMResult(False, "execute_command", hostname, "Bridge Agent not connected")

    async def restart_spooler(self, hostname: str) -> WinRMResult:
        """Restart print spooler service."""
        return await self.execute_command(hostname, "Restart-Service -Name Spooler -Force")

    async def disable_teams_addin(self, hostname: str) -> WinRMResult:
        """Disable Microsoft Teams Meeting Add-in for Outlook."""
        cmd = (
            'Get-ChildItem "HKLM:\\SOFTWARE\\Microsoft\\Office\\Outlook\\Addins" '
            '-Recurse | Where-Object { $_.PSChildName -like "*TeamsAddin*" } | '
            'Set-ItemProperty -Name LoadBehavior -Value 0'
        )
        return await self.execute_command(hostname, cmd)

    async def check_forticlient_version(self, hostname: str) -> WinRMResult:
        """Check installed FortiClient version."""
        cmd = (
            'Get-ItemProperty "HKLM:\\SOFTWARE\\Fortinet\\FortiClient" '
            '-Name Version -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Version'
        )
        return await self.execute_command(hostname, cmd)

    async def remap_drive(self, hostname: str, drive_letter: str = "H", unc_path: str = "") -> WinRMResult:
        """Re-map a network drive."""
        drive_letter = _validate_drive_letter(drive_letter)
        unc_path = _validate_unc_path(unc_path)
        cmd = f'Remove-PSDrive -Name {drive_letter} -Force -ErrorAction SilentlyContinue; New-PSDrive -Name {drive_letter} -PSProvider FileSystem -Root "{unc_path}" -Persist'
        return await self.execute_command(hostname, cmd)

    async def disable_ipv6(self, hostname: str, adapter: str = "Wi-Fi") -> WinRMResult:
        """Disable IPv6 on network adapter (dMDL fix)."""
        adapter = _validate_adapter(adapter)
        cmd = f'Disable-NetAdapterBinding -Name "{adapter}" -ComponentID ms_tcpip6'
        return await self.execute_command(hostname, cmd)

    async def restart_outlook(self, hostname: str) -> WinRMResult:
        """Kill and restart Outlook."""
        cmd = 'Stop-Process -Name OUTLOOK -Force -ErrorAction SilentlyContinue; Start-Sleep 2; Start-Process "outlook.exe"'
        return await self.execute_command(hostname, cmd)
