-- HarmLock F8-F11 Additive PostgreSQL Migration
-- Safe to run on an existing PostgreSQL harmlock_db database.
-- Preserves all existing tables, auth sessions, ML/YouTube evidence rows, and alerts.
-- REVIEW BEFORE RUNNING. Do not execute automatically.

BEGIN;

-- 1. Additive nullable columns for public.evidence (F8)
ALTER TABLE evidence
    ADD COLUMN IF NOT EXISTS video_id VARCHAR(64),
    ADD COLUMN IF NOT EXISTS video_title VARCHAR(500),
    ADD COLUMN IF NOT EXISTS channel_id VARCHAR(128),
    ADD COLUMN IF NOT EXISTS channel_name VARCHAR(255),
    ADD COLUMN IF NOT EXISTS video_published_at VARCHAR(100),
    ADD COLUMN IF NOT EXISTS author_name VARCHAR(255),
    ADD COLUMN IF NOT EXISTS comment_url TEXT,
    ADD COLUMN IF NOT EXISTS comment_published_at VARCHAR(100),
    ADD COLUMN IF NOT EXISTS ml_severity VARCHAR(32),
    ADD COLUMN IF NOT EXISTS ml_confidence DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS classification VARCHAR(255),
    ADD COLUMN IF NOT EXISTS explanation TEXT,
    ADD COLUMN IF NOT EXISTS moderation_state VARCHAR(100),
    ADD COLUMN IF NOT EXISTS action_timestamp VARCHAR(100),
    ADD COLUMN IF NOT EXISTS screenshot_url TEXT,
    ADD COLUMN IF NOT EXISTS source_metadata JSONB,
    ADD COLUMN IF NOT EXISTS missing_fields JSONB;

-- 2. Additive nullable columns for public.reports (F9, F10, F11)
ALTER TABLE reports
    ADD COLUMN IF NOT EXISTS video_id VARCHAR(64),
    ADD COLUMN IF NOT EXISTS video_title VARCHAR(500),
    ADD COLUMN IF NOT EXISTS video_url TEXT,
    ADD COLUMN IF NOT EXISTS channel_name VARCHAR(255),
    ADD COLUMN IF NOT EXISTS video_published_at VARCHAR(100),
    ADD COLUMN IF NOT EXISTS highest_severity VARCHAR(32),
    ADD COLUMN IF NOT EXISTS owner_role VARCHAR(50),
    ADD COLUMN IF NOT EXISTS missing_fields JSONB,
    ADD COLUMN IF NOT EXISTS pdf_export_status VARCHAR(50),
    ADD COLUMN IF NOT EXISTS generated_at TIMESTAMPTZ;

-- 3. Helpful non-destructive lookup indexes
CREATE INDEX IF NOT EXISTS ix_evidence_video_id ON evidence (video_id);
CREATE INDEX IF NOT EXISTS ix_evidence_ml_severity ON evidence (ml_severity);
CREATE INDEX IF NOT EXISTS ix_evidence_sha256_hash ON evidence (sha256_hash);

COMMIT;
