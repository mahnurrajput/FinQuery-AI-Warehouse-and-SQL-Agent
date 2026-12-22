"""
llm_fallback.py — Multi-provider fallback strategy for LLM calls.

Tries a prioritized list of (provider, model) entries in order. If one is slow,
rate-limited or unavailable, it falls through to the next. Each attempt logs one
short line; full tracebacks are off unless SHOW_TRACEBACKS is True.
"""

import json
import logging
import sys
import tempfile
import threading
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_core.prompts import PromptTemplate

from app.config import DAILY_LLM_CALL_CAP, GOOGLE_API_KEY, GROQ_API_KEY
from app.errors import LLMQuotaExceededError


# Debug settings
LOG_LEVEL = logging.DEBUG      # logging.INFO hides the per-attempt debug output
SHOW_TRACEBACKS = False        # True prints full tracebacks for failed attempts
MAX_ERROR_CHARS = 200          # long provider error messages are cut to this length


# Logging: send everything from this module to the terminal
logger = logging.getLogger("finquery.llm")
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stderr)
    _handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    logger.addHandler(_handler)
    logger.setLevel(LOG_LEVEL)
    logger.propagate = False  # avoid duplicate lines if root logging is also configured


# Models
# (provider, model) pairs, tried in this order. Trimmed to three in Module 4.5:
# six models at a 25s per-attempt timeout gave a 150-second worst case, which is
# far longer than any user waits and longer than the agent's own retry loop can
# afford when it repeats this call.
#
# gemini-2.5-flash is first: the fastest reliable model in testing.
# Groq is second so a Gemini-wide outage or daily-quota exhaustion is survivable
#   — a second entry from the same provider would fail for the same reason.
# gemini-3.5-flash is third, covering a fault specific to the first model.
#
# All three IDs verified against the live ListModels API on 2026-12-23.
MODEL_FALLBACK_ORDER = [
    ("gemini", "gemini-2.5-flash"),
    ("groq", "openai/gpt-oss-120b"),
    ("gemini", "gemini-3.5-flash"),
]

# Gemini models that ignore the temperature setting. Passing it only creates library warnings.
_FIXED_SAMPLING_MODELS = {"gemini-3.5-flash-lite"}

_SLOW_RESPONSE_THRESHOLD_SECONDS = 60

# Per-attempt limits. A slow model fails fast so the fallback can move on.
_REQUEST_TIMEOUT_SECONDS = 25
_MAX_OUTPUT_TOKENS = 2048

# Total wall-clock budget for one invoke_with_fallback call, across every
# attempt. Without it the chain's worst case is the sum of the per-attempt
# timeouts, which the per-attempt value alone cannot bound.
_TOTAL_DEADLINE_SECONDS = 40

# Below this much remaining budget, starting another attempt is pointless: it
# would be cut off mid-flight and waste a provider call.
_MIN_ATTEMPT_SECONDS = 5


# Daily call cap (Module 4.5)
# Counted per provider attempt, not per question, because each attempt is one
# call against a free-tier quota.
#
# Scope and its limit, stated plainly: the count lives in a file in the
# container's temp directory, so it is shared by every browser session in that
# container and survives a page reload — which session state does not. It does
# NOT survive the container being replaced, and with scale-to-zero that happens
# whenever the app goes idle. It is a guard against a runaway loop inside one
# running instance, not an accounting system. A true global counter needs
# durable storage, and the app's database role is read-only by design (3.2).
_USAGE_FILE = Path(tempfile.gettempdir()) / "finquery_llm_usage.json"
_usage_lock = threading.Lock()


def _utc_today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _read_usage() -> int:
    """Calls used today. Any unreadable or stale file counts as zero."""
    try:
        data = json.loads(_USAGE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    if data.get("date") != _utc_today():
        return 0
    try:
        return int(data.get("count", 0))
    except (TypeError, ValueError):
        return 0


def _reserve_call() -> None:
    """Count one provider call, or raise LLMQuotaExceededError if the cap is reached."""
    if DAILY_LLM_CALL_CAP is None:
        return
    with _usage_lock:
        used = _read_usage()
        if used >= DAILY_LLM_CALL_CAP:
            raise LLMQuotaExceededError(used, DAILY_LLM_CALL_CAP)
        try:
            _USAGE_FILE.write_text(
                json.dumps({"date": _utc_today(), "count": used + 1}), encoding="utf-8"
            )
        except OSError as exc:
            # Never block a request because the counter could not be written;
            # log it so a permanently unwritable path is visible.
            logger.warning("could not record LLM call count: %s", _describe(exc))


# Helpers
def _label(provider: str, model_name: str) -> str:
    return f"{provider}:{model_name}"


def _build_llm(provider: str, model_name: str, timeout: float):
    if provider == "gemini":
        sampling = {} if model_name in _FIXED_SAMPLING_MODELS else {"temperature": 0.3}
        return ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=GOOGLE_API_KEY,
            max_output_tokens=_MAX_OUTPUT_TOKENS,
            timeout=timeout,
            max_retries=0,  # no hidden retries: failures reach this code and the fallback
            **sampling,
        )
    if provider == "groq":
        if not GROQ_API_KEY:
            raise RuntimeError("GROQ_API_KEY is not set in .env")
        return ChatGroq(
            model=model_name,
            api_key=GROQ_API_KEY,
            temperature=0.3,
            max_tokens=_MAX_OUTPUT_TOKENS,
            timeout=timeout,
            max_retries=0,
        )
    raise ValueError(f"unknown provider: {provider}")


def _build_chain(provider: str, model_name: str, prompt: PromptTemplate, timeout: float):
    # No output parser: we need the full message for finish_reason and usage.
    return prompt | _build_llm(provider, model_name, timeout)


def _short(text: str) -> str:
    """Collapse whitespace and cut long messages so one log line stays readable."""
    text = " ".join(str(text).split())
    if len(text) > MAX_ERROR_CHARS:
        return text[:MAX_ERROR_CHARS] + "..."
    return text


def _describe(e: BaseException | None) -> str:
    """Exception type and short message, e.g. 'RateLimitError: 429 quota exceeded'."""
    if e is None:
        return "no error recorded"
    return _short(f"{type(e).__name__}: {e}")


def _extract_text(content) -> str:
    """Some providers return a plain string, others a list of content parts. Join the text."""
    if isinstance(content, str):
        return content
    return "".join(
        part.get("text", "") if isinstance(part, dict) else str(part)
        for part in content
    )


def _log_success(label: str, elapsed: float, message, text_len: int) -> None:
    usage = message.usage_metadata or {}
    details = usage.get("output_token_details") or {}
    finish = message.response_metadata.get("finish_reason")

    logger.info(
        "OK %s in %.2fs | finish=%s | in=%s out=%s reasoning=%s | chars=%d",
        label, elapsed, finish,
        usage.get("input_tokens"), usage.get("output_tokens"),
        details.get("reasoning"), text_len,
    )
    # Gemini reports "STOP", Groq reports "stop". Compare case-insensitively.
    if str(finish).upper() != "STOP":
        logger.warning("%s finish=%s: the answer may be truncated", label, finish)


# Public API
def invoke_with_fallback(prompt: PromptTemplate, inputs: dict, status_placeholder=None) -> str:
    """
    Try each (provider, model) in MODEL_FALLBACK_ORDER until one succeeds.
    Raises the last exception if every model fails.

    status_placeholder: an optional st.empty() the caller passes in,
    used to show a "still trying" message if this takes a while.
    """
    start_time = time.time()
    total = len(MODEL_FALLBACK_ORDER)
    last_error = None

    names = " > ".join(_label(p, m) for p, m in MODEL_FALLBACK_ORDER)
    logger.info("Request started | models: %s", names)

    for attempt, (provider, model_name) in enumerate(MODEL_FALLBACK_ORDER, start=1):
        label = _label(provider, model_name)

        if status_placeholder and time.time() - start_time > _SLOW_RESPONSE_THRESHOLD_SECONDS:
            status_placeholder.info(
                "We're trying to reach the AI model — it's experiencing high demand "
                "right now. Still working on it..."
            )

        # Total deadline across all attempts. The per-attempt timeout alone
        # cannot bound the chain: its worst case is the sum of the attempts.
        remaining = _TOTAL_DEADLINE_SECONDS - (time.time() - start_time)
        if remaining < _MIN_ATTEMPT_SECONDS:
            logger.warning(
                "deadline reached after %.2fs (%ds budget): skipping %s and any model after it",
                time.time() - start_time, _TOTAL_DEADLINE_SECONDS, label,
            )
            break
        attempt_timeout = min(_REQUEST_TIMEOUT_SECONDS, remaining)

        # Count this call against the daily cap before making it. Raised here,
        # outside the try below, so an exhausted quota ends the request instead
        # of being mistaken for a provider failure and retried on the next model.
        _reserve_call()

        logger.info(
            "[%d/%d] Trying %s | timeout=%.1fs | %.1fs of %ds budget left",
            attempt, total, label, attempt_timeout,
            remaining, _TOTAL_DEADLINE_SECONDS,
        )
        attempt_start = time.time()
        caught = []  # warnings raised by the library during this attempt

        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                message = _build_chain(
                    provider, model_name, prompt, attempt_timeout
                ).invoke(inputs)

            text = _extract_text(message.content)
            _log_success(label, time.time() - attempt_start, message, len(text))
            logger.info(
                "Answered by %s on attempt %d/%d in %.2fs total",
                label, attempt, total, time.time() - start_time,
            )
            return text

        except Exception as e:
            last_error = e
            logger.warning(
                "FAIL %s after %.2fs | %s",
                label, time.time() - attempt_start, _describe(e),
            )
            if SHOW_TRACEBACKS:
                logger.debug("Traceback for %s", label, exc_info=True)

        finally:
            # Log library warnings whether the attempt succeeded or failed.
            for w in caught:
                logger.warning(
                    "warning from %s | %s: %s",
                    label, w.category.__name__, _short(w.message),
                )

    logger.error(
        "All %d models failed after %.2fs | last error: %s",
        total, time.time() - start_time, _describe(last_error),
    )
    raise last_error