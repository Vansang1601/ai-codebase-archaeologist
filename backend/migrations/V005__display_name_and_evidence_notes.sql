ALTER TABLE repositories ADD COLUMN IF NOT EXISTS display_name VARCHAR(200);

CREATE TABLE IF NOT EXISTS evidence_notes (
    id VARCHAR(36) PRIMARY KEY,
    repository_id VARCHAR(36) NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    commit_sha VARCHAR(64) NOT NULL,
    path VARCHAR(1000) NOT NULL,
    line_start INTEGER NOT NULL,
    line_end INTEGER NOT NULL,
    snippet TEXT NOT NULL DEFAULT '',
    url VARCHAR(1200) NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_evidence_notes_repo ON evidence_notes(repository_id);
CREATE INDEX IF NOT EXISTS ix_evidence_notes_user_repo ON evidence_notes(user_id, repository_id);
