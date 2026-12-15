-- Create read-only role
-- IMPORTANT: 'readonly_password' below is a placeholder, not a real credential.
-- Replace it with a strong generated password before running this against any
-- real server. Never commit the real password to this file.
CREATE ROLE finquery_readonly WITH LOGIN PASSWORD 'readonly_password';

-- Grant connection
GRANT CONNECT ON DATABASE finquery_dw_ai TO finquery_readonly;

-- Grant schema access
GRANT USAGE ON SCHEMA dw_etl, molap TO finquery_readonly;

-- Grant SELECT on all existing tables
GRANT SELECT ON ALL TABLES IN SCHEMA dw_etl, molap TO finquery_readonly;

-- Auto-grant SELECT on future tables
ALTER DEFAULT PRIVILEGES IN SCHEMA dw_etl, molap GRANT SELECT ON TABLES TO finquery_readonly;

-- Hardening (Module 1.2): statement timeout and connection cap at the role level.
-- SQLAlchemy has no statement timeout of its own, so this is the only backstop
-- against a slow public query holding a connection open indefinitely.
-- 60s, not 15s: an ordinary "top 10 customers by spend in one year" query
-- measured 28.5s on the deployed B1ms server (2 GiB RAM, 13.5M fact rows).
ALTER ROLE finquery_readonly SET statement_timeout = '60s';
ALTER ROLE finquery_readonly CONNECTION LIMIT 5;

-- ---------------------------------------------------------------------------
-- Manual verification only — DO NOT run this block as part of an automated
-- or admin-connected execution of this file. The DROP statement below only
-- fails when connected AS finquery_readonly; connected as an admin role (e.g.
-- the default psql -f invocation in the README) it succeeds and destroys the
-- fact table. Left commented out intentionally. To verify manually:
--   1. Connect to the database as finquery_readonly specifically.
--   2. Uncomment and run the two lines below in that session only.
--   3. The SELECT should succeed; the DROP should fail with a permission error.
-- ---------------------------------------------------------------------------
-- SELECT COUNT(*) FROM dw_etl.fact_transactions;
-- DROP TABLE dw_etl.fact_transactions;
