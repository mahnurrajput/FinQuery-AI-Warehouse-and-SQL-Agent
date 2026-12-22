"""
config.py — Environment configuration for the Streamlit application.

Covers exactly what the running app needs: the read-only database role and the
LLM provider keys. No module should call os.getenv() directly — everything
flows through app/env.py so there is a single source of truth.

Validation collects every missing name and raises ConfigError once, so a
misconfigured deployment reports all of its problems in a single pass instead
of revealing them one restart at a time. main.py catches it and renders a
configuration page; see app/errors.py for why the class lives there.

The privileged MOLAP refresh credentials are deliberately NOT here. They belong
to one script and are declared in app/refresh_config.py, so the application
process is never handed credentials that can write to the warehouse
(constraint 3.2).
"""

from app.env import EnvReader

_env = EnvReader()

# --- Read-only app connection (Streamlit + LangChain) ---
DB_HOST = _env.require("DB_HOST")
DB_PORT = _env.require("DB_PORT")
DB_NAME = _env.require("DB_NAME")
DB_USER = _env.require("DB_USER")
DB_PASSWORD = _env.require("DB_PASSWORD")

# --- Gemini ---
GOOGLE_API_KEY = _env.require("GOOGLE_API_KEY")
# --- Groq (optional fallback provider) ---
GROQ_API_KEY = _env.optional("GROQ_API_KEY")

# --- Cost control (Module 4.5) ---
# Maximum provider calls per UTC day, counted across all browser sessions.
# Unset means no cap. See app/llm_fallback.py for how it is enforced.
DAILY_LLM_CALL_CAP = _env.optional_int("DAILY_LLM_CALL_CAP")

# --- Single point of failure: report every missing name at once ---
_env.validate()
