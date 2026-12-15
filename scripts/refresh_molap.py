"""
refresh_molap.py — Module 1.4: transactional MOLAP refresh.

Rebuilds the five molap.* summary tables from SQL/03_molap/molap_tables.sql
inside a single database transaction, so a mid-script failure leaves the
previous tables intact instead of dropping them and dying before the
replacements exist.

Uses the PRIVILEGED credentials (MOLAP_REFRESH_DB_USER / _PASSWORD) — this is
the one script in the project allowed to write to the warehouse. The
application's own read-only role (finquery_readonly) is never used here and
could not run this file even if pointed at it.

Run manually:
    python scripts/refresh_molap.py

Intended to also run on a schedule (see .github/workflows/refresh-molap.yml,
Layer 4) against the full ~13.5M-row deployed fact table — expect this to
take minutes, not seconds, and size any scheduled job's timeout accordingly.

Exits 0 on success, 1 on any failure (connection, SQL error, or missing
privileged credentials) — a scheduled job should treat a non-zero exit as
"the dashboard's data did not change" and alert, not as "retry silently".
"""

import sys
from pathlib import Path

import psycopg2

from app.config import (
    DB_HOST,
    DB_PORT,
    DB_NAME,
    MOLAP_REFRESH_DB_USER,
    MOLAP_REFRESH_DB_PASSWORD,
)

SQL_FILE = Path(__file__).resolve().parent.parent / "SQL" / "03_molap" / "molap_tables.sql"

MOLAP_TABLES = [
    "molap_monthly_transactions",
    "molap_top_customers",
    "molap_fraud_by_state",
    "molap_card_brand_performance",
    "molap_transactions_by_city",
]


def _log(msg: str) -> None:
    print(f"[refresh_molap] {msg}", flush=True)


def main() -> int:
    if not MOLAP_REFRESH_DB_USER or not MOLAP_REFRESH_DB_PASSWORD:
        _log(
            "ERROR: MOLAP_REFRESH_DB_USER / MOLAP_REFRESH_DB_PASSWORD are not set. "
            "This script requires the privileged credentials — the read-only "
            "app role cannot write these tables."
        )
        return 1

    if not SQL_FILE.exists():
        _log(f"ERROR: SQL file not found at {SQL_FILE}")
        return 1

    sql_text = SQL_FILE.read_text(encoding="utf-8")

    conn = None
    try:
        conn = psycopg2.connect(
            host=DB_HOST,
            port=int(DB_PORT),
            dbname=DB_NAME,
            user=MOLAP_REFRESH_DB_USER,
            password=MOLAP_REFRESH_DB_PASSWORD,
            sslmode="require",
        )
        conn.autocommit = False

        with conn.cursor() as cur:
            _log(f"Executing {SQL_FILE.name} as a single transaction...")
            cur.execute(sql_text)

            counts = {}
            for table in MOLAP_TABLES:
                cur.execute(f"SELECT COUNT(*) FROM molap.{table}")
                counts[table] = cur.fetchone()[0]

        conn.commit()
        _log("Transaction committed. Row counts:")
        for table, n in counts.items():
            _log(f"  molap.{table}: {n} rows")
        return 0

    except Exception as exc:
        if conn is not None:
            conn.rollback()
        _log(f"ERROR: refresh failed, rolled back. {type(exc).__name__}: {exc}")
        return 1

    finally:
        if conn is not None:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
