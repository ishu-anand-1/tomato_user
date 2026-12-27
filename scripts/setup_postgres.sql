-- =============================================================================
-- TOMATO LIVE — Manual PostgreSQL 18.3 Setup Script
-- Run this as the `postgres` superuser ONLY if `tomato_user` / `tomato_live`
-- do not already exist on your local PostgreSQL instance.
--
-- Usage (PowerShell):
--   psql -U postgres -h localhost -p 5432 -f scripts/setup_postgres.sql
-- =============================================================================

-- Replace 'CHANGE_ME_STRONG_PASSWORD' with your chosen password (matching .env).
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'tomato_user') THEN
        CREATE ROLE tomato_user WITH LOGIN PASSWORD 'CHANGE_ME_STRONG_PASSWORD';
    END IF;
END
$$;

-- Create database owned by tomato_user (run outside a transaction block if needed)
-- If running via psql, you can alternatively run:
--   CREATE DATABASE tomato_live OWNER tomato_user;
SELECT 'CREATE DATABASE tomato_live OWNER tomato_user'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'tomato_live')\gexec

\connect tomato_live

GRANT ALL PRIVILEGES ON DATABASE tomato_live TO tomato_user;
GRANT ALL ON SCHEMA public TO tomato_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO tomato_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO tomato_user;
