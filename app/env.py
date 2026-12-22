"""
env.py — Shared environment loading and validation.

The single place that calls load_dotenv() and os.getenv(). Every configuration
module builds on this one, so the collect-all-then-raise-once behaviour exists
in exactly one implementation rather than being copied per component.

Each component declares only the variables it genuinely needs:

    app/config.py          the Streamlit application — read-only DB role + LLM keys
    app/refresh_config.py  scripts/refresh_molap.py — privileged DB role only

Keeping those sets apart means the refresh job does not fail for want of a
GOOGLE_API_KEY it never uses, and the application is never handed privileged
database credentials it must not have.
"""

import os

from dotenv import load_dotenv

from app.errors import ConfigError

# Read .env once, at first import of any configuration module. Values already
# present in the real environment win — python-dotenv does not override them,
# which is what lets Azure Container Apps inject configuration with no file.
load_dotenv()


class EnvReader:
    """Reads environment variables, collecting missing names instead of failing on the first.

    Call require() / optional() for every variable the component needs, then
    validate() exactly once. validate() raises a single ConfigError naming
    everything that is absent, so a misconfigured deployment reports all of its
    problems in one pass rather than one restart at a time.
    """

    def __init__(self) -> None:
        self._missing: list[str] = []

    def require(self, key: str) -> str:
        """Return the variable's value, recording it as missing if unset or empty."""
        value = os.getenv(key)
        if not value:
            self._missing.append(key)
            return ""
        return value

    def optional(self, key: str) -> str | None:
        """Return the variable's value, or None. Never affects validation."""
        return os.getenv(key)

    def optional_int(self, key: str, default: int | None = None) -> int | None:
        """Return the variable parsed as an int, or default when unset.

        A value that is present but not a number is a configuration mistake, not
        an absent setting, so it is reported through the same ConfigError path
        rather than being silently ignored.
        """
        raw = os.getenv(key)
        if raw is None or raw.strip() == "":
            return default
        try:
            return int(raw)
        except ValueError:
            self._missing.append(f"{key} (must be a whole number, got {raw!r})")
            return default

    def validate(self) -> None:
        """Raise ConfigError once if any required variable was missing."""
        if self._missing:
            raise ConfigError(self._missing)
