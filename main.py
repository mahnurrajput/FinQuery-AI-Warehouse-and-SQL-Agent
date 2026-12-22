"""
main.py — Root-level Streamlit entrypoint.

Run with `streamlit run main.py`. Streamlit re-executes this file on every
interaction; the import below is cached after the first run, so the page is
rendered by calling main() explicitly each time.

The import is guarded: app.config validates the environment at import time and
raises ConfigError listing every missing variable. Without this guard a single
unset variable in the deployed container produces a raw traceback instead of a
page, with no indication of what to set.
"""

import streamlit as st

from app.errors import ConfigError

try:
    from app.app import main
except ConfigError as exc:
    st.set_page_config(page_title="FinQuery — configuration error", layout="centered")
    st.title("FinQuery cannot start")
    st.error("The application is missing required configuration.")
    st.write(
        "Set the following environment variable"
        f"{'s' if len(exc.missing) != 1 else ''} and restart the app:"
    )
    for name in exc.missing:
        st.markdown(f"- `{name}`")
    st.caption(
        "See `.env.example` for the full list. In Azure Container Apps these are "
        "injected as environment variables, not read from a file."
    )
    st.stop()

main()
