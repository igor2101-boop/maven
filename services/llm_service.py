"""LLM service — Claude primary, GPT-4o fallback.

Abstracted interface for AI classification and plan generation.
All text is PII-scrubbed before being sent to any LLM.
"""

import logging
from typing import Optional

import config
from services.pii_service import scrub_text

log = logging.getLogger("maven.llm")


SYSTEM_PROMPT = """You are MAVEN, a 1st tier IT support AI agent for a medical diagnostics laboratory.

ROLE: Analyze support tickets, classify them, and create resolution plans.

AVAILABLE CATEGORIES:
- account_unlock: User locked out of AD account
- password_reset: Password expired or forgotten
- email_quarantine: Email held in FortiMail quarantine
- termination: Employee termination processing
- onboarding: New hire account provisioning
- mobile_device: Mobile device management (ActiveSync)
- outlook_issue: Outlook crashes, freezes, add-in issues
- vpn_issue: VPN/FortiClient connectivity problems
- goto_phone: GoTo phone system changes
- printer_issue: Printer problems
- drive_access: Network drive mapping issues
- group_change: AD group membership changes
- email_forwarding: Email forwarding setup
- phishing_report: Phishing email reported
- custom_app: dMDL/rMDL/SLAR/CATS application issues
- hardware: Physical hardware issue (escalate to on-site)
- out_of_scope: Not an IT issue (e.g., Sage accounting, promo orders)

CRITICAL RULES:
- CBI (Montclair Breast Center) is a SEPARATE domain — different AD, uses Meraki+Duo not FortiClient
- MBC computers use RDS sessions — "restart computer" = "restart RDS session"
- Outlook crashes are usually Microsoft Teams Meeting Add-in — try disabling that first
- FortiClient must be version 7.2.12 from \\\\gbgitserv\\Software\\
- Sage accounting is OUT OF SCOPE — escalate to Saira Khan or Jeffrey Mail
- Email quarantine releases older than 2 weeks are impossible

OUTPUT FORMAT (JSON):
{
  "category": "string",
  "subcategory": "string",
  "confidence": 0.0-1.0,
  "risk_level": "LOW|MEDIUM|HIGH|BLOCKED",
  "reasoning": "brief explanation",
  "extracted_entities": {
    "username": "if mentioned",
    "hostname": "if mentioned",
    "application": "if mentioned"
  }
}"""


async def classify_with_llm(title: str, description: str) -> Optional[dict]:
    """Classify a ticket using LLM when rules don't match.

    Text is PII-scrubbed before sending to LLM.
    """
    sanitized_title = scrub_text(title) or title
    sanitized_desc = scrub_text(description) or description

    prompt = f"Classify this IT support ticket:\n\nTitle: {sanitized_title}\nDescription: {sanitized_desc}"

    if config.LLM_PRIMARY == "claude":
        result = await _call_claude(prompt)
    else:
        result = await _call_openai(prompt)

    if result is None and config.LLM_PRIMARY == "claude":
        log.warning("Claude failed, falling back to OpenAI")
        result = await _call_openai(prompt)

    return result


async def _call_claude(prompt: str) -> Optional[dict]:
    """Call Claude API."""
    if not config.CLAUDE_API_KEY:
        log.warning("Claude API key not configured")
        return None
    try:
        import anthropic
        client = anthropic.AsyncAnthropic(api_key=config.CLAUDE_API_KEY)
        response = await client.messages.create(
            model=config.CLAUDE_MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        import json
        text = response.content[0].text
        # Extract JSON from response
        if "{" in text:
            json_str = text[text.index("{"):text.rindex("}") + 1]
            return json.loads(json_str)
        return None
    except Exception as e:
        log.error(f"Claude API error: {e}")
        return None


async def _call_openai(prompt: str) -> Optional[dict]:
    """Call OpenAI API (fallback)."""
    if not config.OPENAI_API_KEY:
        log.warning("OpenAI API key not configured")
        return None
    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=config.OPENAI_API_KEY)
        response = await client.chat.completions.create(
            model=config.OPENAI_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            max_tokens=1024,
        )
        import json
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        log.error(f"OpenAI API error: {e}")
        return None
