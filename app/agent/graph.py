"""
graph.py — Module 2.8 (Stage 1: reduced graph).

Wires: generate -> validate -> execute -> format, with a shared retry budget
of 2 across validator rejections and database errors. router (2.1),
explorer (2.2) and verifier (2.6) are Stage 2 — not wired in here. Until the
router exists, every question is treated as needing a real SQL query.

Retry policy (see PROJECT_PLAN.md Module 2.8):
    validator rejection  -> retry, if budget remains
    database error       -> retry, if budget remains
    statement timeout    -> terminal, routed to giveup, never retried
    CANNOT_ANSWER         -> terminal, routed to refuse, never retried
    all providers failed -> terminal, routed to giveup, never retried
    budget exhausted      -> giveup

Every failing node sets BOTH `error` (the reason) and `error_kind`, and
clears both to None on success in the same node, so routing never has to
guess from stale state left over from an earlier round.
"""

from langgraph.graph import StateGraph, END

from app.agent.state import AgentState
from app.agent import generator, validator, executor, formatter

MAX_RETRIES = 2

# Shown when the daily call cap stops a request. Deliberately plain: this is a
# usage limit the app sets for itself, not a fault the user can act on, so it
# names no exception class and no internal counter.
_QUOTA_MESSAGE = (
    "Daily AI usage limit reached. The dashboard still works; "
    "please try asking again tomorrow."
)


# --- Nodes -------------------------------------------------------------

def _generate(state: AgentState) -> dict:
    result = generator.generate_sql(
        question=state["question"],
        schema_notes=state.get("schema_notes", ""),
        previous_sql=state.get("sql"),
        error=state.get("error"),
        error_kind=state.get("error_kind"),
    )

    if result.error:
        # Every model in the fallback list failed to answer at all.
        return {
            "sql": None,
            "cannot_answer": None,
            "error": result.error,
            "error_kind": None,
            "terminal_reason": (
                _QUOTA_MESSAGE
                if result.quota_exceeded
                else f"The AI model could not be reached: {result.error}"
            ),
        }

    if result.cannot_answer:
        return {
            "sql": None,
            "cannot_answer": result.cannot_answer,
            "error": None,
            "error_kind": None,
            "terminal_reason": result.cannot_answer,
        }

    return {
        "sql": result.sql,
        "cannot_answer": None,
        "error": None,
        "error_kind": None,
    }


def _validate(state: AgentState) -> dict:
    result = validator.validate_sql(state["sql"])

    if not result.ok:
        attempts = state.get("attempts", 0) + 1
        return {
            "validated_sql": None,
            "error": result.reason,
            "error_kind": "validator",
            "attempts": attempts,
        }

    return {"validated_sql": result.sql, "error": None, "error_kind": None}


def _execute(state: AgentState) -> dict:
    result = executor.execute(state["validated_sql"])

    if result.timed_out:
        # Terminal: the same aggregation will not get faster on a retry.
        reason = (
            "This question needs more computation than the live database allows "
            "within its time limit. Try narrowing it — for example a single month, "
            "a single state, or fewer columns."
        )
        return {
            "rows": None,
            "error": result.error,
            "error_kind": "timeout",
            "terminal_reason": reason,
        }

    if result.error:
        attempts = state.get("attempts", 0) + 1
        return {
            "rows": None,
            "error": result.error,
            "error_kind": "database",
            "attempts": attempts,
        }

    return {"rows": result.rows, "error": None, "error_kind": None}


def _format(state: AgentState) -> dict:
    fmt = formatter.format_answer(
        question=state["question"],
        sql=state.get("validated_sql") or state.get("sql") or "",
        rows=state.get("rows"),
    )
    return {"answer": fmt.text, "chart": fmt.chart}


def _refuse(state: AgentState) -> dict:
    reason = state.get("cannot_answer") or state.get("terminal_reason") or "This question is out of scope."
    return {"answer": reason, "chart": None, "terminal_reason": reason}


def _giveup(state: AgentState) -> dict:
    # A timeout and a usage-cap stop are both already complete statements. The
    # "I couldn't answer that after trying" preamble describes repeated failed
    # attempts, which is misleading when no attempt was made.
    if state.get("error_kind") == "timeout" or state.get("terminal_reason") == _QUOTA_MESSAGE:
        reason = state["terminal_reason"]
        return {"answer": reason, "chart": None, "terminal_reason": reason}

    reason = state.get("terminal_reason") or state.get("error") or "Every attempt failed."
    return {
        "answer": f"I couldn't answer that after trying. {reason}",
        "chart": None,
        "terminal_reason": reason,
    }


# --- Routing -------------------------------------------------------------

def _after_generate(state: AgentState) -> str:
    if state.get("cannot_answer"):
        return "refuse"
    if state.get("sql") is None:
        return "giveup"  # providers exhausted
    return "validate"


def _after_validate(state: AgentState) -> str:
    if state.get("error") is None:
        return "execute"
    return "generate" if state.get("attempts", 0) <= MAX_RETRIES else "giveup"


def _after_execute(state: AgentState) -> str:
    if state.get("error") is None:
        return "format"
    if state.get("error_kind") == "timeout":
        return "giveup"
    return "generate" if state.get("attempts", 0) <= MAX_RETRIES else "giveup"


# --- Build -----------------------------------------------------------------

_graph = None


def build_graph():
    """Compile the graph once and cache it at module level."""
    global _graph
    if _graph is not None:
        return _graph

    workflow = StateGraph(AgentState)
    workflow.add_node("generate", _generate)
    workflow.add_node("validate", _validate)
    workflow.add_node("execute", _execute)
    workflow.add_node("format", _format)
    workflow.add_node("refuse", _refuse)
    workflow.add_node("giveup", _giveup)

    workflow.set_entry_point("generate")
    workflow.add_conditional_edges(
        "generate", _after_generate, {"validate": "validate", "refuse": "refuse", "giveup": "giveup"}
    )
    workflow.add_conditional_edges(
        "validate", _after_validate, {"execute": "execute", "generate": "generate", "giveup": "giveup"}
    )
    workflow.add_conditional_edges(
        "execute", _after_execute, {"format": "format", "generate": "generate", "giveup": "giveup"}
    )
    workflow.add_edge("format", END)
    workflow.add_edge("refuse", END)
    workflow.add_edge("giveup", END)

    _graph = workflow.compile()
    return _graph


def ask(question: str) -> AgentState:
    """Synchronous entry point. No Streamlit import anywhere in this call path."""
    graph = build_graph()
    initial: AgentState = {"question": question, "attempts": 0, "schema_notes": ""}
    return graph.invoke(initial)
