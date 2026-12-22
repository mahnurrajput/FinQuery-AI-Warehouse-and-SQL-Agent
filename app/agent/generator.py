"""
generator.py — Module 2.3: natural language question -> PostgreSQL query.

Moved from app/sql_generator.py (Appendix B). Builds a prompt from the schema
context, the rules, the few-shot examples and (from Stage 2 on) what the
schema explorer found, calls the model through the fallback logic, and
returns the SQL, a CANNOT_ANSWER reason, or an error when every model failed.
Does not execute anything. Execution happens after the validator (Module 2.4)
and executor (Module 2.5).

Retry prompts are worded differently depending on what kind of failure the
previous attempt hit (error_kind) — a validator rejection, a database error,
and a verifier rejection are different problems and deserve different
instructions back to the model, not one generic "it failed, try again".
"""

import re
from dataclasses import dataclass
from typing import Literal

from langchain_core.prompts import PromptTemplate

from app.errors import LLMQuotaExceededError
from app.llm_fallback import invoke_with_fallback
from app.schema_context import SCHEMA_CONTEXT, RULES, format_examples

# Prefix the model uses when it cannot answer
_CANNOT_PREFIX = "CANNOT_ANSWER:"

# Maximum characters of an error message kept in the result
_MAX_ERROR_CHARS = 300

# Prompt
_PROMPT = PromptTemplate.from_template(
    """You write PostgreSQL queries for the FinQuery data warehouse.

{schema}

{schema_notes}

{rules}

Examples:

{examples}

{error_context}Question: {question}
SQL:"""
)


# Result type
@dataclass
class SQLResult:
    sql: str | None            # the query, when the model could write one
    cannot_answer: str | None  # the reason, when the model said it cannot answer
    raw: str                   # the model's unedited output, for debugging
    error: str | None = None   # set when every model call failed (no output at all)
    quota_exceeded: bool = False  # the daily call cap stopped the request, not a provider fault


# Helpers
def _clean(raw: str) -> str:
    """Remove markdown code fences and surrounding whitespace."""
    text = raw.strip()
    text = re.sub(r"^```(?:sql)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _short_error(exc: Exception) -> str:
    """Return the exception type and a shortened message."""
    message = str(exc).strip().replace("\n", " ")
    if len(message) > _MAX_ERROR_CHARS:
        message = message[:_MAX_ERROR_CHARS] + "..."
    return f"{type(exc).__name__}: {message}"


def _error_context(
    previous_sql: str | None,
    error: str | None,
    error_kind: Literal["validator", "database", "verifier"] | None,
) -> str:
    """Word the retry preamble according to what actually went wrong —
    a rejected query, a failed query, and a query that ran but answered
    the wrong question each need a different instruction back to the model."""
    if not previous_sql or not error:
        return ""

    if error_kind == "validator":
        return (
            "Your previous query was rejected before it ran, for safety reasons.\n"
            f"Previous SQL:\n{previous_sql}\n"
            f"Rejection reason: {error}\n"
            "Write a corrected query that avoids this problem.\n\n"
        )
    if error_kind == "verifier":
        return (
            "Your previous query ran successfully, but its results do not answer "
            "the question that was asked.\n"
            f"Previous SQL:\n{previous_sql}\n"
            f"Why it was rejected: {error}\n"
            "Write a different query that actually answers the question.\n\n"
        )
    # "database", or unspecified — the historical generic case
    return (
        "Your previous query failed when it ran.\n"
        f"Previous SQL:\n{previous_sql}\n"
        f"Database error: {error}\n"
        "Write a corrected query.\n\n"
    )


# Public API
def generate_sql(
    question: str,
    schema_notes: str = "",
    previous_sql: str | None = None,
    error: str | None = None,
    error_kind: Literal["validator", "database", "verifier"] | None = None,
    status_placeholder=None,
) -> SQLResult:
    """
    Turn a question into SQL.

    schema_notes comes from the schema explorer (Module 2.2, Stage 2) — real
    column values the model looked up at runtime. Empty string until then.

    previous_sql, error and error_kind are used by the retry loop (Module 2.8):
    when an attempt fails, pass it back so the model can correct it, worded
    according to what kind of failure it was.

    If every model in the fallback list fails, the result has error set and
    sql / cannot_answer are None. The caller decides what to do with that.
    """
    try:
        raw = invoke_with_fallback(
            _PROMPT,
            {
                "schema": SCHEMA_CONTEXT,
                "schema_notes": schema_notes,
                "rules": RULES,
                "examples": format_examples(),
                "error_context": _error_context(previous_sql, error, error_kind),
                "question": question,
            },
            status_placeholder=status_placeholder,
        )
    except LLMQuotaExceededError as exc:
        # Not a provider fault: the app stopped itself. Flagged separately so
        # the UI can say so plainly instead of reporting a model failure.
        return SQLResult(
            sql=None,
            cannot_answer=None,
            raw="",
            error=_short_error(exc),
            quota_exceeded=True,
        )

    except Exception as exc:
        # invoke_with_fallback already logged each failed attempt.
        # Return the failure instead of crashing the caller.
        return SQLResult(
            sql=None,
            cannot_answer=None,
            raw="",
            error=_short_error(exc),
        )

    text = _clean(raw)
    if text.upper().startswith(_CANNOT_PREFIX):
        reason = text[len(_CANNOT_PREFIX):].strip()
        return SQLResult(sql=None, cannot_answer=reason, raw=raw)

    return SQLResult(sql=text, cannot_answer=None, raw=raw)
