-- BuildGuard AI: Least-Privilege Database Role & Test Database Setup (PostgreSQL 17)
-- Execute in pgAdmin 4 Query Tool connected as the `postgres` administrator.
-- Replace '<STRONG_PRIVATE_PASSWORD>' with a strong password before running.

-- 1. Create dedicated least-privilege role (execute while connected to `postgres` database)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'buildguard_app') THEN
        CREATE ROLE buildguard_app WITH
            LOGIN
            PASSWORD '<STRONG_PRIVATE_PASSWORD>'
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            NOREPLICATION;
    ELSE
        ALTER ROLE buildguard_app WITH PASSWORD '<STRONG_PRIVATE_PASSWORD>';
    END IF;
END
$$;

-- 2. Create separate test database (run as standalone statement outside a transaction block if needed)
-- In pgAdmin 4, highlight and execute this line by itself if `buildguard_ai_test` does not exist yet:
CREATE DATABASE buildguard_ai_test;

-- 3. Grant least-privilege permissions on `buildguard_ai`
-- (In pgAdmin 4, open a Query Tool connected specifically to `buildguard_ai` and run:)
GRANT CONNECT, TEMP ON DATABASE buildguard_ai TO buildguard_app;
GRANT USAGE, CREATE ON SCHEMA public TO buildguard_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO buildguard_app;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO buildguard_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO buildguard_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO buildguard_app;

-- 4. Grant identical least-privilege permissions on `buildguard_ai_test`
-- (In pgAdmin 4, open a Query Tool connected specifically to `buildguard_ai_test` and run:)
GRANT CONNECT, TEMP ON DATABASE buildguard_ai_test TO buildguard_app;
GRANT USAGE, CREATE ON SCHEMA public TO buildguard_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO buildguard_app;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO buildguard_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO buildguard_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO buildguard_app;
