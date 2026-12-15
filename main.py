"""
main.py — Root-level Streamlit entrypoint.

Run with `streamlit run main.py`. Delegates to app/app.py, which holds
the actual page: sidebar health check + tab orchestration.
"""

from app import app  # noqa: F401  — importing runs the Streamlit page
