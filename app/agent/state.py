"""
state.py — Module 2.0: the shared state object passed between every node
in the agent graph.

One TypedDict, built once per question and threaded through generate ->
validate -> execute -> format (plus, from Stage 2 on, route -> explore and
-> verify). Nodes read what they need and return a partial update; LangGraph
merges it in.

`attempts` is a single shared retry budget (max 2, enforced in graph.py) —
not three separate counters for validator/database/verifier failures. See
PROJECT_PLAN.md constraint and Module 2.8 for the exact retry policy.
"""

from typing import Any, Literal, TypedDict


class AgentState(TypedDict, total=False):
    # Input
    question: str

    # Set by the router (Stage 2). Until then, every question is treated as "sql".
    route: Literal["molap", "sql", "out_of_scope"] | None

    # Set by the schema explorer (Stage 2). Empty string until then.
    schema_notes: str

    # Set by the generator
    sql: str | None
    cannot_answer: str | None  # reason, when the model declines to answer

    # Set by the validator
    validated_sql: str | None

    # Set by the executor
    rows: list[dict] | None

    # Shared failure context, fed back into the next generate() call
    error: str | None
    # "timeout" is terminal and never retried; the other three feed a retry.
    error_kind: Literal["validator", "database", "verifier", "timeout"] | None

    # Retry bookkeeping
    attempts: int

    # Set by the formatter
    answer: str | None
    chart: Any | None  # a plotly Figure, or None — never rendered here

    # Set when the graph ends without a formatted answer
    terminal_reason: str | None
