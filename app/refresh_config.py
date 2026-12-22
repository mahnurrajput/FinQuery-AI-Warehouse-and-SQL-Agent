"""
refresh_config.py — Environment configuration for the MOLAP refresh job.

Used only by scripts/refresh_molap.py, the one component permitted to write to
the warehouse. It declares the privileged database role and nothing else: no
LLM keys, and not the application's read-only credentials.

Importing app.config here instead would make the refresh job fail when
GOOGLE_API_KEY is unset — a variable it never uses — and would pull the
read-only role into a process that has no use for it.

The privileged credentials are required, not optional. The job cannot do its
work without them, so an unset value is a configuration error caught at import
rather than a connection failure discovered part-way through a rebuild.
"""

from app.env import EnvReader

_env = EnvReader()

# --- Target database (same server and database as the app) ---
DB_HOST = _env.require("DB_HOST")
DB_PORT = _env.require("DB_PORT")
DB_NAME = _env.require("DB_NAME")

# --- Privileged connection — never used by the application ---
MOLAP_REFRESH_DB_USER = _env.require("MOLAP_REFRESH_DB_USER")
MOLAP_REFRESH_DB_PASSWORD = _env.require("MOLAP_REFRESH_DB_PASSWORD")

# --- Single point of failure: report every missing name at once ---
_env.validate()
