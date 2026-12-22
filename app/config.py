"""
config.py — Centralized environment configuration for FinQuery.

Loads and validates all environment variables once at import time.
No other module should call os.getenv() directly — everything
flows through this file so there's a single source of truth and
a single point of failure if a variable is missing.

Validation collects every missing name and raises ConfigError once, so a
misconfigured deployment reports all of its problems in a single pass instead
of revealing them one restart at a time. main.py catches it and renders a
configuration page; see app/errors.py for why the class lives there.
"""

import os
from dotenv import load_dotenv

from app.errors import ConfigError

load_dotenv()

_missing: list[str] = []


def _require(key: str) -> str:
    """Record a required env var as missing, rather than failing on the first one."""
    value = os.getenv(key)
    if not value:
        _missing.append(key)
        return ""
    return value


# --- Read-only app connection (Streamlit + LangChain) ---
DB_HOST = _require("DB_HOST")
DB_PORT = _require("DB_PORT")
DB_NAME = _require("DB_NAME")
DB_USER = _require("DB_USER")
DB_PASSWORD = _require("DB_PASSWORD")

# --- Gemini ---
GOOGLE_API_KEY = _require("GOOGLE_API_KEY")
# --- Groq (optional fallback provider) ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# --- Privileged connection (MOLAP refresh only — used only by scripts/refresh_molap.py) ---
MOLAP_REFRESH_DB_USER = os.getenv("MOLAP_REFRESH_DB_USER")
MOLAP_REFRESH_DB_PASSWORD = os.getenv("MOLAP_REFRESH_DB_PASSWORD")

# --- Single point of failure: report every missing name at once ---
if _missing:
    raise ConfigError(_missing)
