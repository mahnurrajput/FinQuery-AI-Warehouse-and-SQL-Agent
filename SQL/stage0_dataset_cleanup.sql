-- stage0_dataset_cleanup.sql — Module 1.5: deployed dataset cleanup
--
-- ONE-TIME, MANUAL, DESTRUCTIVE. Run this yourself in pgAdmin, connected as
-- an admin role (NOT finquery_readonly — it has no write access and this
-- will fail, correctly, if run as that role).
--
-- This is not part of the repeatable 01-06 setup sequence. It is a single
-- cleanup pass against the already-deployed database, removing schemas and
-- tables the running app never reads (app/db.py and the agent only ever
-- query dw_etl and molap — see PROJECT_PLAN.md Section 3, constraint 6).
--
-- BEFORE RUNNING: confirm SQL/backup/finquery_dw_ai.backup (or the raw CSVs
-- in SQL/data_raw/ plus SQL/01_schema/schema.sql and SQL/02_etl/etl.sql) can
-- reproduce staging/etl if you ever need them again. This is a one-way door
-- on the live database — there is no undo once these are dropped here.
--
-- Verified sizes before dropping (2026-12-15): total DB 9,552 MB of 32 GB.
-- partitioned_fact_transactions ~2,704 MB · staging ~2,265 MB · etl ~2,118 MB.
-- Expected result: ~7.1 GB reclaimed, nothing the app reads is touched.

-- 1. Drop the partition-pruning benchmark copy of the fact table.
--    The benchmark result is already recorded in docs/ and in
--    indexing_partioning_results.txt — the table itself is not the deliverable.
DROP TABLE IF EXISTS dw_etl.partitioned_fact_transactions CASCADE;

-- 2. Drop the raw-load schema. Superseded by dw_etl; reproducible from
--    SQL/data_raw/ + SQL/01_schema/schema.sql if ever needed again.
DROP SCHEMA IF EXISTS staging CASCADE;

-- 3. Drop the intermediate cleaned-but-not-yet-dimensional schema.
--    Superseded by dw_etl; reproducible from staging + SQL/02_etl/etl.sql.
DROP SCHEMA IF EXISTS etl CASCADE;

-- Verify afterwards (run as admin):
--   SELECT schemaname, pg_size_pretty(SUM(pg_total_relation_size(schemaname || '.' || tablename))::bigint)
--   FROM pg_tables WHERE schemaname IN ('dw_etl', 'molap') GROUP BY schemaname;
--   SELECT pg_size_pretty(pg_database_size(current_database()));
-- Expect dw_etl to have dropped from ~5,159 MB to ~2,455 MB (fact_transactions
-- + dimensions only), and total DB size to have dropped by roughly 7.1 GB.
