"""MAVEN Configuration — loaded from environment variables."""

import logging
import os
from pathlib import Path

VERSION = "0.2.0"
APP_NAME = "MAVEN"
APP_FULL_NAME = "Managed Automated Virtual Engineering Network"

# --- Paths ---
BASE_DIR = Path(__file__).parent

# --- Server ---
HOST = os.getenv("MAVEN_HOST", "127.0.0.1")
PORT = int(os.getenv("MAVEN_PORT", "8400"))
DEBUG = os.getenv("MAVEN_DEBUG", "false").lower() == "true"

# --- Database ---
DB_HOST = os.getenv("MAVEN_DB_HOST", "localhost")
DB_PORT = int(os.getenv("MAVEN_DB_PORT", "5432"))
DB_NAME = os.getenv("MAVEN_DB_NAME", "maven")
DB_USER = os.getenv("MAVEN_DB_USER", "maven")
DB_PASS = os.getenv("MAVEN_DB_PASS", "")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql+asyncpg://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}",
)
DATABASE_URL_SYNC = os.getenv(
    "DATABASE_URL_SYNC",
    f"postgresql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}",
)

# --- Redis ---
REDIS_URL = os.getenv("MAVEN_REDIS_URL", "redis://localhost:6379/1")

# --- LLM ---
CLAUDE_API_KEY = os.getenv("CLAUDE_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
LLM_PRIMARY = os.getenv("LLM_PRIMARY", "claude")  # claude or openai
LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "30"))

# --- Email (MXRoute IMAP) ---
IMAP_HOST = os.getenv("MAVEN_IMAP_HOST", "chocobo.mxrouting.net")
IMAP_PORT = int(os.getenv("MAVEN_IMAP_PORT", "993"))
IMAP_USER = os.getenv("MAVEN_IMAP_USER", "")
IMAP_PASS = os.getenv("MAVEN_IMAP_PASS", "")
SMTP_HOST = os.getenv("MAVEN_SMTP_HOST", "chocobo.mxrouting.net")
SMTP_PORT = int(os.getenv("MAVEN_SMTP_PORT", "465"))

# --- Email polling ---
EMAIL_POLL_INTERVAL = int(os.getenv("EMAIL_POLL_INTERVAL", "30"))  # seconds

# --- Security ---
_secret = os.getenv("MAVEN_SECRET_KEY", "")
if not _secret:
    import secrets as _s
    _secret = _s.token_urlsafe(48)
    logging.getLogger("maven.config").warning("MAVEN_SECRET_KEY not set — generated ephemeral key (tokens won't survive restart)")
SECRET_KEY = _secret
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))  # 8 hours

# --- HIPAA / PII ---
PII_SCRUB_ENABLED = os.getenv("PII_SCRUB_ENABLED", "true").lower() == "true"

# --- Execution ---
DRY_RUN = os.getenv("MAVEN_DRY_RUN", "true").lower() == "true"
SHADOW_MODE = os.getenv("MAVEN_SHADOW_MODE", "true").lower() == "true"

# --- Bridge Agent ---
BRIDGE_WSS_URL = os.getenv("BRIDGE_WSS_URL", "")
BRIDGE_API_KEY = os.getenv("BRIDGE_API_KEY", "")

# --- ScreenConnect ---
SC_BASE_URL = os.getenv("SC_BASE_URL", "")
SC_API_KEY = os.getenv("SC_API_KEY", "")

# --- Domain config ---
DOMAINS = {
    "MDLAB": {
        "ad_domain": "mdlab.local",
        "exchange": "on-prem",
        "vpn": "FortiClient",
    },
    "CBI": {
        "ad_domain": "cbi.local",
        "exchange": "on-prem",
        "vpn": "Meraki+Duo",
    },
}
DEFAULT_DOMAIN = "MDLAB"

# --- Risk levels ---
RISK_AUTO_EXECUTE = "LOW"
RISK_TECH_APPROVAL = "MEDIUM"
RISK_MANAGER_APPROVAL = "HIGH"
RISK_BLOCKED = "BLOCKED"

# --- Timezone ---
TIMEZONE = "US/Eastern"
