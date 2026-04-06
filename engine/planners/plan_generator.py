"""Resolution plan generator — creates step-by-step execution plans.

For rule-matched tickets, uses predefined workflow templates.
For LLM-classified tickets, will call AI to generate plans (TODO).
"""

from typing import Optional


# --- Workflow Templates ---
WORKFLOWS: dict[str, dict] = {
    "account_unlock": {
        "approval_tier": "none",
        "risk_level": "LOW",
        "reasoning": "Standard account unlock — low risk, high frequency",
        "steps": [
            {"step": 1, "action": "verify_identity", "target": "request_user", "description": "Verify employee ID matches AD record", "connector": "ad", "rollback": None},
            {"step": 2, "action": "ad_unlock_account", "target": "username", "description": "Unlock Active Directory account", "connector": "ad", "rollback": None},
            {"step": 3, "action": "notify_user", "target": "request_email", "description": "Notify user that account is unlocked", "connector": "email", "rollback": None},
            {"step": 4, "action": "resolve_ticket", "target": "ticket", "description": "Update ticket status to resolved", "connector": "internal", "rollback": None},
        ],
    },
    "password_reset": {
        "approval_tier": "none",
        "risk_level": "LOW",
        "reasoning": "Standard password reset — low risk, requires identity verification",
        "steps": [
            {"step": 1, "action": "verify_identity", "target": "request_user", "description": "Verify employee ID matches AD record", "connector": "ad", "rollback": None},
            {"step": 2, "action": "ad_reset_password", "target": "username", "description": "Reset password to temporary value", "connector": "ad", "rollback": None},
            {"step": 3, "action": "notify_manager", "target": "manager_email", "description": "Send temporary password to user's manager (NOT to user email)", "connector": "email", "rollback": None},
            {"step": 4, "action": "resolve_ticket", "target": "ticket", "description": "Update ticket with resolution (no credentials in notes)", "connector": "internal", "rollback": None},
        ],
    },
    "email_quarantine": {
        "approval_tier": "none",
        "risk_level": "LOW",
        "reasoning": "Quarantine release — low risk, common request",
        "steps": [
            {"step": 1, "action": "fortimail_search_quarantine", "target": "request_email", "description": "Search FortiMail quarantine for user's held messages", "connector": "fortimail", "rollback": None},
            {"step": 2, "action": "fortimail_release", "target": "message_ids", "description": "Release quarantined email(s)", "connector": "fortimail", "rollback": None},
            {"step": 3, "action": "notify_user", "target": "request_email", "description": "Notify user that email has been released", "connector": "email", "rollback": None},
            {"step": 4, "action": "resolve_ticket", "target": "ticket", "description": "Update ticket status to resolved", "connector": "internal", "rollback": None},
        ],
    },
    "termination": {
        "approval_tier": "manager",
        "risk_level": "HIGH",
        "reasoning": "Termination — high risk, requires manager + tech approval, 13-step checklist",
        "steps": [
            {"step": 1, "action": "verify_term_form", "target": "ticket", "description": "Verify termination form has all required fields", "connector": "internal", "rollback": None},
            {"step": 2, "action": "ad_disable_account", "target": "username", "description": "Disable AD account", "connector": "ad", "rollback": "ad_enable_account"},
            {"step": 3, "action": "ad_reset_password", "target": "username", "description": "Reset password to random value", "connector": "ad", "rollback": None},
            {"step": 4, "action": "exchange_convert_shared", "target": "mailbox", "description": "Convert mailbox to shared", "connector": "exchange", "rollback": "exchange_convert_regular"},
            {"step": 5, "action": "exchange_set_forwarding", "target": "mailbox", "description": "Set email forwarding to manager", "connector": "exchange", "rollback": "exchange_remove_forwarding"},
            {"step": 6, "action": "exchange_remove_mobile", "target": "mailbox", "description": "Remove all mobile device partnerships", "connector": "exchange", "rollback": None},
            {"step": 7, "action": "ad_remove_groups", "target": "username", "description": "Remove from all security and distribution groups", "connector": "ad", "rollback": "ad_restore_groups"},
            {"step": 8, "action": "ad_move_to_disabled_ou", "target": "username", "description": "Move to Disabled Users OU", "connector": "ad", "rollback": "ad_move_to_original_ou"},
            {"step": 9, "action": "goto_remove_license", "target": "extension", "description": "Remove GoTo license and forwarding", "connector": "goto", "rollback": "goto_restore_license"},
            {"step": 10, "action": "app_deactivate", "target": "dmdl", "description": "Deactivate dMDL account", "connector": "custom_app", "rollback": "app_activate"},
            {"step": 11, "action": "app_deactivate", "target": "rmdl", "description": "Deactivate rMDL account", "connector": "custom_app", "rollback": "app_activate"},
            {"step": 12, "action": "archive_home_drive", "target": "h_drive", "description": "Archive H: drive contents", "connector": "file_server", "rollback": None},
            {"step": 13, "action": "resolve_ticket", "target": "ticket", "description": "Document all actions in ticket resolution", "connector": "internal", "rollback": None},
        ],
    },
    "onboarding": {
        "approval_tier": "tech",
        "risk_level": "MEDIUM",
        "reasoning": "New hire provisioning — medium risk, multi-step setup",
        "steps": [
            {"step": 1, "action": "verify_new_hire_form", "target": "ticket", "description": "Verify new hire form has all required fields", "connector": "internal", "rollback": None},
            {"step": 2, "action": "ad_create_user", "target": "new_user", "description": "Create AD account with standard groups", "connector": "ad", "rollback": "ad_disable_account"},
            {"step": 3, "action": "ad_add_to_groups", "target": "username", "description": "Add to department-specific security groups", "connector": "ad", "rollback": "ad_remove_groups"},
            {"step": 4, "action": "exchange_create_mailbox", "target": "username", "description": "Create Exchange mailbox", "connector": "exchange", "rollback": None},
            {"step": 5, "action": "app_create_user", "target": "dmdl", "description": "Create dMDL account", "connector": "custom_app", "rollback": "app_deactivate"},
            {"step": 6, "action": "app_create_user", "target": "rmdl", "description": "Create rMDL account", "connector": "custom_app", "rollback": "app_deactivate"},
            {"step": 7, "action": "goto_assign_license", "target": "extension", "description": "Assign GoTo license and extension", "connector": "goto", "rollback": "goto_remove_license"},
            {"step": 8, "action": "notify_manager", "target": "manager_email", "description": "Send credentials and setup instructions to manager", "connector": "email", "rollback": None},
            {"step": 9, "action": "resolve_ticket", "target": "ticket", "description": "Document all provisioned accounts", "connector": "internal", "rollback": None},
        ],
    },
    "mobile_device": {
        "approval_tier": "tech",
        "risk_level": "MEDIUM",
        "reasoning": "Mobile device management — tech approval required",
        "steps": [
            {"step": 1, "action": "verify_identity", "target": "request_user", "description": "Verify employee ID", "connector": "ad", "rollback": None},
            {"step": 2, "action": "exchange_list_devices", "target": "username", "description": "List mobile device partnerships", "connector": "exchange", "rollback": None},
            {"step": 3, "action": "exchange_unblock_device", "target": "device_id", "description": "Allow/unblock mobile device", "connector": "exchange", "rollback": "exchange_block_device"},
            {"step": 4, "action": "resolve_ticket", "target": "ticket", "description": "Update ticket with device details", "connector": "internal", "rollback": None},
        ],
    },
    "goto_phone": {
        "approval_tier": "tech",
        "risk_level": "MEDIUM",
        "reasoning": "GoTo phone management — tech approval for number changes",
        "steps": [
            {"step": 1, "action": "goto_get_user", "target": "username", "description": "Look up current GoTo configuration", "connector": "goto", "rollback": None},
            {"step": 2, "action": "goto_update_number", "target": "extension", "description": "Update number assignment/forwarding", "connector": "goto", "rollback": "goto_restore_number"},
            {"step": 3, "action": "resolve_ticket", "target": "ticket", "description": "Document changes", "connector": "internal", "rollback": None},
        ],
    },
    "outlook_issue": {
        "approval_tier": "tech",
        "risk_level": "LOW",
        "reasoning": "Outlook troubleshooting — try Teams add-in removal first (most common cause)",
        "steps": [
            {"step": 1, "action": "remote_check_outlook", "target": "workstation", "description": "Check Outlook version and add-in status via WinRM", "connector": "winrm", "rollback": None},
            {"step": 2, "action": "remote_disable_teams_addin", "target": "workstation", "description": "Disable Microsoft Teams Meeting Add-in (most common fix)", "connector": "winrm", "rollback": "remote_enable_teams_addin"},
            {"step": 3, "action": "remote_restart_outlook", "target": "workstation", "description": "Restart Outlook process", "connector": "winrm", "rollback": None},
            {"step": 4, "action": "notify_user", "target": "request_email", "description": "Ask user to verify Outlook is working", "connector": "email", "rollback": None},
            {"step": 5, "action": "resolve_ticket", "target": "ticket", "description": "Document fix applied", "connector": "internal", "rollback": None},
        ],
    },
    "vpn_issue": {
        "approval_tier": "tech",
        "risk_level": "LOW",
        "reasoning": "VPN troubleshooting — check FortiClient version first",
        "steps": [
            {"step": 1, "action": "remote_check_forticlient", "target": "workstation", "description": "Check FortiClient version (must be 7.2.12)", "connector": "winrm", "rollback": None},
            {"step": 2, "action": "remote_reinstall_forticlient", "target": "workstation", "description": "Reinstall FortiClient from \\\\gbgitserv\\Software if wrong version", "connector": "winrm", "rollback": None},
            {"step": 3, "action": "resolve_ticket", "target": "ticket", "description": "Document fix", "connector": "internal", "rollback": None},
        ],
    },
    "email_forwarding": {
        "approval_tier": "tech",
        "risk_level": "MEDIUM",
        "reasoning": "Email forwarding changes require tech verification",
        "steps": [
            {"step": 1, "action": "exchange_get_forwarding", "target": "mailbox", "description": "Check current forwarding config", "connector": "exchange", "rollback": None},
            {"step": 2, "action": "exchange_set_forwarding", "target": "mailbox", "description": "Set/update email forwarding", "connector": "exchange", "rollback": "exchange_remove_forwarding"},
            {"step": 3, "action": "resolve_ticket", "target": "ticket", "description": "Document forwarding change", "connector": "internal", "rollback": None},
        ],
    },
    "phishing_report": {
        "approval_tier": "none",
        "risk_level": "LOW",
        "reasoning": "Forward phishing email to spam@genesisglobalgrp.com per policy",
        "steps": [
            {"step": 1, "action": "forward_to_spam_team", "target": "spam@genesisglobalgrp.com", "description": "Forward reported phishing email to security team", "connector": "email", "rollback": None},
            {"step": 2, "action": "notify_user", "target": "request_email", "description": "Thank user for reporting, advise to delete email", "connector": "email", "rollback": None},
            {"step": 3, "action": "resolve_ticket", "target": "ticket", "description": "Document phishing report", "connector": "internal", "rollback": None},
        ],
    },
    "group_change": {
        "approval_tier": "tech",
        "risk_level": "MEDIUM",
        "reasoning": "Group membership changes require tech approval",
        "steps": [
            {"step": 1, "action": "verify_identity", "target": "request_user", "description": "Verify requesting user's identity", "connector": "ad", "rollback": None},
            {"step": 2, "action": "ad_modify_group", "target": "group", "description": "Add/remove user from specified group", "connector": "ad", "rollback": "ad_reverse_group_change"},
            {"step": 3, "action": "resolve_ticket", "target": "ticket", "description": "Document group change", "connector": "internal", "rollback": None},
        ],
    },
    "drive_access": {
        "approval_tier": "tech",
        "risk_level": "LOW",
        "reasoning": "Drive mapping / file access troubleshooting",
        "steps": [
            {"step": 1, "action": "remote_check_drive_mapping", "target": "workstation", "description": "Check current drive mappings via WinRM", "connector": "winrm", "rollback": None},
            {"step": 2, "action": "remote_remap_drive", "target": "workstation", "description": "Re-map network drive", "connector": "winrm", "rollback": None},
            {"step": 3, "action": "resolve_ticket", "target": "ticket", "description": "Document fix", "connector": "internal", "rollback": None},
        ],
    },
    "printer_issue": {
        "approval_tier": "tech",
        "risk_level": "LOW",
        "reasoning": "Printer troubleshooting — try print spooler restart first",
        "steps": [
            {"step": 1, "action": "remote_restart_spooler", "target": "workstation", "description": "Restart print spooler service", "connector": "winrm", "rollback": None},
            {"step": 2, "action": "remote_check_printer", "target": "workstation", "description": "Verify printer is mapped and online", "connector": "winrm", "rollback": None},
            {"step": 3, "action": "resolve_ticket", "target": "ticket", "description": "Document fix", "connector": "internal", "rollback": None},
        ],
    },
}


def generate_plan(category: str, subcategory: Optional[str], domain: str) -> Optional[dict]:
    """Generate a resolution plan from workflow templates.

    Returns None if no template exists (needs LLM plan generation).
    """
    workflow = WORKFLOWS.get(category)
    if not workflow:
        return None

    return {
        "steps": workflow["steps"],
        "approval_tier": workflow["approval_tier"],
        "risk_level": workflow["risk_level"],
        "reasoning": workflow["reasoning"],
    }
