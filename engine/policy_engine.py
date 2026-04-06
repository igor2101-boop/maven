"""Policy Engine — Zero Trust validation layer.

Deterministic rules that BLOCK or ESCALATE actions regardless of
AI confidence. This is the safety net.
"""

import logging
import os
import re
import threading
from dataclasses import dataclass
from typing import Optional
from datetime import datetime, timedelta, timezone

import config as _cfg

log = logging.getLogger("maven.policy")

# Escalation contacts (configurable)
ESCALATE_EXEC = os.environ.get("MAVEN_ESCALATE_EXEC", "IT Director")
ESCALATE_CBI = os.environ.get("MAVEN_ESCALATE_CBI", "CBI Admin")


@dataclass
class PolicyDecision:
    allowed: bool
    risk_level: str  # LOW, MEDIUM, HIGH, BLOCKED
    reason: str
    requires_approval: Optional[str] = None  # none, tech, manager
    escalate_to: Optional[str] = None


# Executive / privileged account patterns
EXEC_PATTERNS = [
    re.compile(r"^(ceo|cfo|cto|coo|vp|director|president)", re.I),
    re.compile(r"admin", re.I),
    re.compile(r"^svc-", re.I),  # service accounts
]

# CBI domain users
CBI_EMAIL_PATTERN = re.compile(r"@montclairbreastcenter\.com$", re.I)

# Actions that are always blocked for automated execution
BLOCKED_ACTIONS = {
    "ad_delete_account",
    "exchange_delete_mailbox",
    "domain_admin_change",
}

# High-risk actions requiring manager approval
HIGH_RISK_ACTIONS = {
    "ad_disable_account",       # termination
    "exchange_wipe_device",     # data loss risk
    "exchange_convert_shared",  # mailbox conversion
}

# Action frequency tracking (in-memory for now, Redis later)
_action_counts: dict[str, list[datetime]] = {}
_action_lock = threading.Lock()
ANOMALY_THRESHOLD = 10  # >10 same action per hour = halt
MAX_TRACKED_KEYS = 500  # Prevent unbounded memory growth


def check_policy(
    action: str,
    target_user: str,
    target_email: Optional[str] = None,
    domain: str = "MDLAB",
    actor: str = "MAVEN",
) -> PolicyDecision:
    """Validate an action against policy rules.

    Returns PolicyDecision with allowed=True/False and reasoning.
    """
    # 1. Always-blocked actions
    if action in BLOCKED_ACTIONS:
        return PolicyDecision(
            allowed=False, risk_level="BLOCKED",
            reason=f"Action '{action}' is permanently blocked for automated execution",
            escalate_to="admin",
        )

    # 2. Executive / privileged account protection
    for pattern in EXEC_PATTERNS:
        if pattern.search(target_user):
            return PolicyDecision(
                allowed=False, risk_level="BLOCKED",
                reason=f"Target '{target_user}' matches executive/privileged account pattern",
                escalate_to=ESCALATE_EXEC,
            )

    # 3. CBI domain routing check
    if target_email and CBI_EMAIL_PATTERN.search(target_email) and domain != "CBI":
        return PolicyDecision(
            allowed=False, risk_level="BLOCKED",
            reason="CBI user detected but domain is not CBI — route to CBI admin team",
            escalate_to=ESCALATE_CBI,
        )

    # 4. Self-service limits (user acting on their own account)
    # Implemented at route level — if request_user == target_user, limit actions

    # 5. Anomaly detection — frequency check
    now = datetime.now(timezone.utc)
    key = f"{action}:{actor}"
    with _action_lock:
        if key not in _action_counts:
            _action_counts[key] = []
        # Clean old entries
        _action_counts[key] = [t for t in _action_counts[key] if now - t < timedelta(hours=1)]
        _action_counts[key].append(now)
        count = len(_action_counts[key])
        # Evict stale keys to prevent memory leak
        if len(_action_counts) > MAX_TRACKED_KEYS:
            stale = [k for k, v in _action_counts.items() if not v]
            for k in stale:
                del _action_counts[k]

    if count > ANOMALY_THRESHOLD:
        return PolicyDecision(
            allowed=False, risk_level="BLOCKED",
            reason=f"Anomaly: {len(_action_counts[key])} '{action}' actions in 1 hour (threshold: {ANOMALY_THRESHOLD})",
            escalate_to="admin",
        )

    # 6. High-risk actions
    if action in HIGH_RISK_ACTIONS:
        return PolicyDecision(
            allowed=True, risk_level="HIGH",
            reason=f"High-risk action '{action}' requires manager + tech approval",
            requires_approval="manager",
        )

    # 7. Default: allowed
    return PolicyDecision(
        allowed=True, risk_level="LOW",
        reason="Action passes all policy checks",
        requires_approval="none",
    )
