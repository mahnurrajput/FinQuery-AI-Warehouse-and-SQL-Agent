"""
errors.py — Exception types that must be importable without side effects.

ConfigError lives here, not in config.py, for one reason: config.py raises it
at import time, and a module that raises during import is removed from
sys.modules. main.py could therefore never import the class from config.py in
order to catch it. This module reads no environment and imports nothing, so it
always imports cleanly.
"""


class ConfigError(RuntimeError):
    """Raised once, at import time, listing every missing environment variable."""

    def __init__(self, missing: list[str]) -> None:
        self.missing = list(missing)
        names = ", ".join(self.missing)
        plural = "s" if len(self.missing) != 1 else ""
        super().__init__(f"Missing required environment variable{plural}: {names}")
