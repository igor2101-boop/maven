"""Rule-based ticket classifier — handles ~70% of tickets without LLM.

Each rule is a (pattern, category, subcategory, risk_level, confidence) tuple.
Rules are evaluated top-to-bottom; first match wins.
"""

import re
from typing import Optional


# --- Classification Rules ---
# Format: (compiled_regex_for_title_or_body, category, subcategory, risk_level, confidence)
RULES: list[tuple[re.Pattern, str, str, str, float]] = [
    # Account unlock
    (re.compile(r"(account|acct)\s*(is\s*)?(locked|lockout|lock\s*out)", re.I),
     "account_unlock", "ad_unlock", "LOW", 0.98),
    (re.compile(r"unlock\s*(my\s*)?(account|acct|user)", re.I),
     "account_unlock", "ad_unlock", "LOW", 0.98),
    (re.compile(r"locked\s*out", re.I),
     "account_unlock", "ad_unlock", "LOW", 0.95),

    # Password reset
    (re.compile(r"password\s*(reset|change|expired|forgot)", re.I),
     "password_reset", "ad_reset", "LOW", 0.98),
    (re.compile(r"(reset|change|forgot)\s*(my\s*)?password", re.I),
     "password_reset", "ad_reset", "LOW", 0.98),
    (re.compile(r"can'?t\s*(log\s*in|login|sign\s*in)", re.I),
     "password_reset", "ad_reset", "LOW", 0.85),

    # Quarantine / email release
    (re.compile(r"quarantine", re.I),
     "email_quarantine", "fortimail_release", "LOW", 0.97),
    (re.compile(r"release\s*(my\s*)?(email|message|mail)", re.I),
     "email_quarantine", "fortimail_release", "LOW", 0.95),
    (re.compile(r"blocked\s*(email|message)", re.I),
     "email_quarantine", "fortimail_release", "LOW", 0.90),
    (re.compile(r"spam\s*(filter|block)", re.I),
     "email_quarantine", "fortimail_release", "LOW", 0.88),

    # Termination
    (re.compile(r"term\s*form", re.I),
     "termination", "full_termination", "HIGH", 0.99),
    (re.compile(r"terminat(e|ion|ing)", re.I),
     "termination", "full_termination", "HIGH", 0.95),
    (re.compile(r"(last\s*day|separation|offboard)", re.I),
     "termination", "full_termination", "HIGH", 0.90),

    # New hire / onboarding
    (re.compile(r"new\s*hire\s*form", re.I),
     "onboarding", "new_hire", "MEDIUM", 0.99),
    (re.compile(r"new\s*(hire|employee|starter|user\s*setup)", re.I),
     "onboarding", "new_hire", "MEDIUM", 0.95),
    (re.compile(r"(onboard|on-board)", re.I),
     "onboarding", "new_hire", "MEDIUM", 0.92),

    # Mobile device
    (re.compile(r"(mobile|cell\s*phone|iphone|android)\s*(block|unblock|wipe|quarantine)", re.I),
     "mobile_device", "exchange_mobile", "MEDIUM", 0.95),
    (re.compile(r"(activesync|active\s*sync)", re.I),
     "mobile_device", "exchange_mobile", "MEDIUM", 0.90),

    # Outlook issues
    (re.compile(r"outlook\s*(crash|won'?t\s*open|not\s*(open|work|start)|freeze|hang|slow)", re.I),
     "outlook_issue", "crash_on_open", "LOW", 0.90),
    (re.compile(r"outlook", re.I),
     "outlook_issue", "general", "LOW", 0.70),

    # VPN issues
    (re.compile(r"(vpn|forticlient)\s*(not\s*(connect|work)|fail|error|issue|down)", re.I),
     "vpn_issue", "forticlient", "LOW", 0.90),
    (re.compile(r"(can'?t|cannot)\s*(connect|access)\s*(vpn|remote|network)", re.I),
     "vpn_issue", "forticlient", "LOW", 0.85),

    # GoTo phone
    (re.compile(r"goto\s*(number|phone|extension|roll|forward)", re.I),
     "goto_phone", "number_management", "MEDIUM", 0.95),
    (re.compile(r"(phone|extension)\s*(number|roll|forward|change)", re.I),
     "goto_phone", "number_management", "MEDIUM", 0.85),

    # Printer
    (re.compile(r"print(er|ing)\s*(not\s*work|issue|problem|error|jam|offline)", re.I),
     "printer_issue", "general", "LOW", 0.90),
    (re.compile(r"(can'?t|cannot)\s*print", re.I),
     "printer_issue", "general", "LOW", 0.88),

    # Drive mapping / file access
    (re.compile(r"(h:\s*drive|shared\s*drive|network\s*drive|map\s*drive|drive\s*map)", re.I),
     "drive_access", "network_drive", "LOW", 0.90),
    (re.compile(r"(can'?t|cannot)\s*access\s*(file|folder|share|drive)", re.I),
     "drive_access", "network_drive", "LOW", 0.85),

    # Group / permission changes
    (re.compile(r"(add|remove)\s*(to|from)\s*(group|distribution|security)", re.I),
     "group_change", "ad_group", "MEDIUM", 0.95),
    (re.compile(r"(access|permission)\s*(to|for)\s*\w+", re.I),
     "group_change", "ad_group", "MEDIUM", 0.75),

    # dMDL / rMDL / custom apps
    (re.compile(r"dmdl", re.I),
     "custom_app", "dmdl", "MEDIUM", 0.95),
    (re.compile(r"rmdl", re.I),
     "custom_app", "rmdl", "MEDIUM", 0.95),
    (re.compile(r"slar", re.I),
     "custom_app", "slar", "MEDIUM", 0.95),
    (re.compile(r"cats\s*(app|system|access)", re.I),
     "custom_app", "cats", "MEDIUM", 0.90),

    # Email forwarding
    (re.compile(r"(email|mail)\s*(forward|redirect)", re.I),
     "email_forwarding", "exchange_forward", "MEDIUM", 0.95),

    # Phishing
    (re.compile(r"phish(ing)?", re.I),
     "phishing_report", "forward_to_spam", "LOW", 0.95),
    (re.compile(r"suspicious\s*(email|message|link)", re.I),
     "phishing_report", "forward_to_spam", "LOW", 0.88),
]

# --- Domain detection ---
DOMAIN_PATTERNS = [
    (re.compile(r"\bcbi\b|montclair\s*breast", re.I), "CBI"),
    (re.compile(r"\b(lsi|tpi|wci|ca1|hospitality)\b", re.I), "HOSPITALITY"),
    (re.compile(r"\b(soho|axiom|sun\s*knowledge|offshore)\b", re.I), "OFFSHORE"),
]


def detect_domain(title: str, body: str) -> str:
    """Detect which domain a ticket belongs to."""
    text = f"{title} {body}"
    for pattern, domain in DOMAIN_PATTERNS:
        if pattern.search(text):
            return domain
    return "MDLAB"


def classify_ticket(title: str, body: str) -> dict:
    """Classify a ticket using rule-based matching.

    Returns dict with: category, subcategory, confidence, risk_level, method
    If no rule matches, returns category='unclassified' for LLM fallback.
    """
    text = f"{title} {body}"

    for pattern, category, subcategory, risk_level, confidence in RULES:
        if pattern.search(text):
            return {
                "category": category,
                "subcategory": subcategory,
                "confidence": confidence,
                "risk_level": risk_level,
                "method": "rule",
                "matched_pattern": pattern.pattern,
            }

    # No rule matched — needs LLM classification
    return {
        "category": "unclassified",
        "subcategory": None,
        "confidence": None,
        "risk_level": "MEDIUM",
        "method": "pending_llm",
    }
