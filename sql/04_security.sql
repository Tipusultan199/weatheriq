-- The assistant runs every query as this role: it can read the data and change nothing.
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'weatheriq_reader') THEN CREATE ROLE weatheriq_reader NOLOGIN; END IF;
END $$;
GRANT weatheriq_reader TO CURRENT_USER; -- PostgreSQL 16 and later: needed for SET ROLE when the pipeline does not run as a superuser
GRANT USAGE ON SCHEMA market, core, mart, audit, app TO weatheriq_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA market, core, mart, audit TO weatheriq_reader;
GRANT SELECT ON app.listing_issues, app.launch_tasks TO weatheriq_reader;
