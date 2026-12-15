"""
main.py — Root-level Streamlit entrypoint.

Run with `streamlit run main.py`. Streamlit re-executes this file on every
interaction; the import below is cached after the first run, so the page is
rendered by calling main() explicitly each time.
"""

from app.app import main

main()
