"""
executor.py — Module 2.5: runs a validated query and returns its rows.

Only ever called with SQL that has already passed app.agent.validator — this
module does not re-check anything. Relies on the statement_timeout set at the
database role level (SQL/06_security/create_readonly_role.sql, Module 1.2);
SQLAlchemy itself has no statement timeout of its own.

Returns the Postgres message itself (not SQLAlchemy's wrapper, which appends
the full SQL text): it names the offending column or table, which is what the
retry loop (Module 2.8) feeds back to the generator.

A timeout is reported separately (timed_out=True). It is terminal: rewriting
the query does not make the same aggregation faster, so retrying only makes
the user wait longer for the same failure.
"""

from dataclasses import dataclass

from sqlalchemy.exc import SQLAlchemyError

from app.db import run_query, DatabaseUnavailableError, QueryTimeoutError

_MAX_ERROR_CHARS = 500


@dataclass
class ExecResult:
    rows: list[dict] | None
    error: str | None
    timed_out: bool = False


def _short(message: str) -> str:
    message = " ".join(str(message).split())
    if len(message) > _MAX_ERROR_CHARS:
        message = message[:_MAX_ERROR_CHARS] + "..."
    return message


def execute(sql: str) -> ExecResult:
    """Run an already-validated SELECT and return its rows, or a structured error."""
    try:
        return ExecResult(rows=run_query(sql), error=None)
    except QueryTimeoutError as exc:
        return ExecResult(rows=None, error=_short(exc), timed_out=True)
    except DatabaseUnavailableError as exc:
        return ExecResult(rows=None, error=_short(exc))
    except SQLAlchemyError as exc:
        # Postgres' own message, without SQLAlchemy's appended SQL dump.
        return ExecResult(rows=None, error=_short(getattr(exc, "orig", None) or exc))
