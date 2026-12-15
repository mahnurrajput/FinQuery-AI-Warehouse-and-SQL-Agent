"""
formatter.py — Module 2.7: turns query results into a plain-English answer
and, when the shape fits, a chart.

Returns a plotly Figure object; never calls st.plotly_chart or any other
Streamlit function (constraint 1 — this package stays framework-free).

The zero-row case is handled without a model call: there is nothing for an
LLM to summarize, and skipping it removes any chance of the model inventing
a number that was never there. Non-empty results go through one LLM call to
produce the plain-English paragraph.

Only the first _MAX_ROWS_SHOWN rows (plus the true total count) are put in
the formatting prompt. This is a deliberate, separate limit from the
validator's 1000-row execution cap — formatting 1000 rows of raw data into
one prompt would be slow and wasteful for a task that only needs a summary.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from langchain_core.prompts import PromptTemplate

from app.llm_fallback import invoke_with_fallback

_MAX_ROWS_SHOWN = 30

_PROMPT = PromptTemplate.from_template(
    """You are answering a question about a financial data warehouse using the
exact rows returned by a SQL query. Write one short, plain-English paragraph
that answers the question. Use only the numbers and values shown below — do
not estimate, round in a misleading way, or invent anything not present in
the data.

Only trust the row note below to decide whether this is a full result or a
partial sample — do not infer that from a LIMIT clause in the SQL. LIMIT
caps how many output rows are returned, not how much data was analyzed: a
query like "SELECT COUNT(*) ... LIMIT 1000" returns one row containing a
count computed over the whole matching data, not a count of up to 1000 rows.
Only say the answer reflects a sample when the row note itself says so.

Question: {question}

SQL that was run:
{sql}

Result rows ({row_note}):
{rows_text}

Answer:"""
)


@dataclass
class FormattedAnswer:
    text: str
    chart: Any | None  # a plotly Figure, or None


def _rows_to_text(rows: list[dict]) -> tuple[str, str]:
    """Render up to _MAX_ROWS_SHOWN rows as plain text, and a note describing
    whether this is the full result or a truncated sample."""
    shown = rows[:_MAX_ROWS_SHOWN]
    lines = [", ".join(f"{k}={v}" for k, v in row.items()) for row in shown]
    total = len(rows)
    if total > _MAX_ROWS_SHOWN:
        note = f"showing first {_MAX_ROWS_SHOWN} of {total} rows"
    else:
        note = f"all {total} row{'s' if total != 1 else ''}"
    return "\n".join(lines), note


def _is_numeric(value: Any) -> bool:
    # Postgres returns SUM / ROUND / NUMERIC columns as Decimal, not float.
    return isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)


def _build_chart(rows: list[dict]):
    """A bar chart, only when the result is exactly one categorical column
    and one numeric column, with at least 2 rows. Anything else returns None
    rather than guess at a chart shape."""
    if len(rows) < 2:
        return None

    columns = list(rows[0].keys())
    if len(columns) != 2:
        return None

    col_a, col_b = columns
    sample = rows[0]
    a_numeric = _is_numeric(sample[col_a])
    b_numeric = _is_numeric(sample[col_b])
    if a_numeric == b_numeric:
        # both numeric, or both categorical — not the shape this builds a chart for
        return None

    category_col, value_col = (col_b, col_a) if a_numeric else (col_a, col_b)

    try:
        import plotly.express as px
        import pandas as pd

        df = pd.DataFrame(rows)
        # Decimal columns arrive as object dtype; plot them as numbers.
        df[value_col] = pd.to_numeric(df[value_col], errors="coerce")
        df[category_col] = df[category_col].astype(str)
        return px.bar(df, x=category_col, y=value_col)
    except Exception:
        # Charting is a nice-to-have on top of the text answer, never a
        # reason to fail the whole response.
        return None


def format_answer(question: str, sql: str, rows: list[dict] | None) -> FormattedAnswer:
    if not rows:
        return FormattedAnswer(
            text="No matching data was found for this question.",
            chart=None,
        )

    rows_text, row_note = _rows_to_text(rows)

    try:
        text = invoke_with_fallback(
            _PROMPT,
            {
                "question": question,
                "sql": sql,
                "rows_text": rows_text,
                "row_note": row_note,
            },
        ).strip()
    except Exception as exc:
        # The query succeeded; only the summarizing call failed. Fall back to
        # a plain statement of the raw result rather than losing the answer.
        text = (
            f"The query ran successfully and returned {len(rows)} row(s), "
            f"but the answer could not be summarized ({type(exc).__name__}). "
            f"First row: {rows[0]}"
        )

    return FormattedAnswer(text=text, chart=_build_chart(rows))
