"""PII/PHI scrubbing service — HIPAA compliance.

Uses Microsoft Presidio to detect and redact PII before text goes to
any external LLM API or is stored in sanitized fields.
"""

import logging
from typing import Optional

import config

log = logging.getLogger("maven.pii")

# Lazy-loaded Presidio instances (heavy imports)
_analyzer = None
_anonymizer = None


def _init_presidio():
    global _analyzer, _anonymizer
    if _analyzer is not None:
        return
    try:
        from presidio_analyzer import AnalyzerEngine
        from presidio_anonymizer import AnonymizerEngine
        _analyzer = AnalyzerEngine()
        _anonymizer = AnonymizerEngine()
        log.info("Presidio PII scrubber initialized")
    except ImportError:
        log.warning("Presidio not installed — PII scrubbing disabled")
    except Exception as e:
        log.error(f"Presidio init failed: {e} — PII scrubbing disabled")


# Entity types relevant to HIPAA / medical lab context
HIPAA_ENTITIES = [
    "PERSON",           # Patient / employee names
    "PHONE_NUMBER",     # Phone numbers
    "EMAIL_ADDRESS",    # Email addresses (keep internal, scrub external)
    "US_SSN",           # Social Security Numbers
    "US_DRIVER_LICENSE", # Driver's license
    "MEDICAL_LICENSE",  # Medical license numbers
    "DATE_TIME",        # Dates of birth, appointment dates
    "LOCATION",         # Addresses
    "CREDIT_CARD",      # Payment info
    "US_BANK_NUMBER",   # Bank account numbers
    "IP_ADDRESS",       # IP addresses (debatable — keep for IT context)
]

# Patterns we should NOT scrub (IT-relevant, not PHI)
WHITELIST_PATTERNS = [
    # Internal email domains
    "@mdlab.com", "@genesisglobalgrp.com", "@montclairbreastcenter.com",
    # Hostnames
    "gbgitserv", "mdlfileserv", "gbgprint",
]


def scrub_text(text: Optional[str], entities: Optional[list[str]] = None) -> Optional[str]:
    """Scrub PII/PHI from text.

    Returns sanitized text with PII replaced by entity type tags.
    Example: "John Smith called from 555-1234" -> "<PERSON> called from <PHONE_NUMBER>"
    """
    if not text or not config.PII_SCRUB_ENABLED:
        return text

    _init_presidio()

    if _analyzer is None:
        # Presidio not available — fail closed: redact entire text
        log.error("PII scrub requested but Presidio not available — redacting entire text")
        return "[REDACTED — PII scrubber unavailable]"

    try:
        entities_to_detect = entities or HIPAA_ENTITIES
        results = _analyzer.analyze(
            text=text,
            entities=entities_to_detect,
            language="en",
        )
        # Filter out whitelisted patterns
        filtered_results = [
            r for r in results
            if not any(wp in text[r.start:r.end] for wp in WHITELIST_PATTERNS)
        ]
        if not filtered_results:
            return text
        anonymized = _anonymizer.anonymize(text=text, analyzer_results=filtered_results)
        return anonymized.text
    except Exception as e:
        log.error(f"PII scrub failed: {e} — redacting entire text")
        return "[REDACTED — PII scrub error]"
