-- Apply atomically both at API startup and from the SQL deployment scripts.
-- NULL and the legacy default tenant represent the same public scope.
DO $migration$
BEGIN
    LOCK TABLE repositories IN SHARE ROW EXCLUSIVE MODE;

    CREATE UNIQUE INDEX IF NOT EXISTS uq_repositories_scope_url
        ON repositories (canonical_url, COALESCE(tenant_id, '00000000-0000-0000-0000-000000000001'));

    ALTER TABLE repositories DROP CONSTRAINT IF EXISTS repositories_canonical_url_key;
    DROP INDEX IF EXISTS ix_repositories_canonical_url;
END
$migration$;
