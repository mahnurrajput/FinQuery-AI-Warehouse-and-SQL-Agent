"""
ask_ai.py — Ask AI tab content (Module 2.9).

Replaces the earlier standalone demo chain, which answered from the model's
own knowledge and never touched the database. This tab now calls the real
agent graph (app.agent.graph.ask): generate -> validate -> execute -> format,
with retries on validator/database failures.

This file owns only the prompt box and rendering. It never imports anything
from app.agent beyond the ask() entry point — the agent package itself stays
Streamlit-free (constraint 1).
"""

import streamlit as st

from app.agent.graph import ask


def render():
    """Render the Ask AI tab."""
    st.header("Ask AI")
    st.caption(
        "Ask a question about the warehouse. The agent writes SQL, checks it, "
        "runs it read-only, and retries once or twice if something fails."
    )

    question = st.text_input("Ask a question about the warehouse or financial data:")

    if st.button("Ask") and question:
        with st.spinner("Thinking..."):
            try:
                result = ask(question)
            except Exception as exc:
                st.error(f"Something went wrong: {exc}")
                return

        terminal_reason = result.get("terminal_reason")
        answer = result.get("answer")

        if terminal_reason and not result.get("rows"):
            # Refused (out of scope / CANNOT_ANSWER) or gave up after retries.
            st.warning(answer or terminal_reason)
        else:
            st.write(answer)

        sql_shown = result.get("validated_sql") or result.get("sql")
        if sql_shown:
            with st.expander("Generated SQL"):
                st.code(sql_shown, language="sql")

        chart = result.get("chart")
        if chart is not None:
            st.plotly_chart(chart, width="stretch")
