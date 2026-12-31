-- HarmLock F8-F11 Additive PostgreSQL Migration
-- Safe to run on an existing harmlock_db database.
-- Preserves all existing tables and records (no DROP, no TRUNCATE, no destructive ALTER).
-- REVIEW BEFORE RUNNING. Do not execute until approved.

BEGIN;

-- 1. Additive nullable columns for public.evidence (F8)
ALTER TABLE evidence
    ADD COLUMN IF NOT EXISTS author_name VARCHAR(255),
    ADD COLUMN IF NOT EXISTS comment_published_at VARCHAR(100),
    ADD COLUMN IF NOT EXISTS video_id VARCHAR(255),
    ADD COLUMN IF NOT EXISTS video_title VARCHAR(500),
    ADD COLUMN IF NOT EXISTS channel_name VARCHAR(255),
    ADD COLUMN IF NOT EXISTS video_published_at VARCHAR(100),
    ADD COLUMN IF NOT EXISTS classification VARCHAR(255),
    ADD COLUMN IF NOT EXISTS severity VARCHAR(50),
    ADD COLUMN IF NOT EXISTS confidence_score DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS explanation TEXT,
    ADD COLUMN IF NOT EXISTS moderation_state VARCHAR(100),
    ADD COLUMN IF NOT EXISTS action_timestamp VARCHAR(100),
    ADD COLUMN IF NOT EXISTS screenshot_url TEXT,
    ADD COLUMN IF NOT EXISTS source_metadata JSONB,
    ADD COLUMN IF NOT EXISTS missing_fields JSONB;

-- 2. Additive nullable columns for public.reports (F9, F10, F11)
ALTER TABLE reports
    ADD COLUMN IF NOT EXISTS video_id VARCHAR(255),
    ADD COLUMN IF NOT EXISTS video_title VARCHAR(500),
    ADD COLUMN IF NOT EXISTS video_url TEXT,
    ADD COLUMN IF NOT EXISTS channel_name VARCHAR(255),
    ADD COLUMN IF NOT EXISTS video_published_at VARCHAR(100),
    ADD COLUMN IF NOT EXISTS highest_severity VARCHAR(50),
    ADD COLUMN IF NOT EXISTS owner_role VARCHAR(50),
    ADD COLUMN IF NOT EXISTS missing_fields JSONB,
    ADD COLUMN IF NOT EXISTS pdf_export_status VARCHAR(50),
    ADD COLUMN IF NOT EXISTS generated_at TIMESTAMPTZ;

-- 3. Helpful lookup indexes (non-destructive)
CREATE INDEX IF NOT EXISTS ix_evidence_incident_id ON evidence (incident_id);
CREATE INDEX IF NOT EXISTS ix_evidence_user_id ON evidence (user_id);
CREATE INDEX IF NOT EXISTS ix_reports_user_id ON reports (user_id);
CREATE INDEX IF NOT EXISTS ix_reports_incident_id ON reports (incident_id);
CREATE INDEX IF NOT EXISTS ix_report_evidence_report_id ON report_evidence (report_id);
CREATE INDEX IF NOT EXISTS ix_report_evidence_evidence_id ON report_evidence (evidence_id);

-- 4. Deduplicate check (read-only notice) + unique constraint on report_evidence
-- NOTE: If duplicate (report_id, evidence_id) pairs already exist, review them first
-- with:
--   SELECT report_id, evidence_id, COUNT(*)
--   FROM report_evidence
--   GROUP BY report_id, evidence_id
--   HAVING COUNT(*) > 1;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'uq_report_evidence_pair'
    ) THEN
        ALTER TABLE report_evidence
            ADD CONSTRAINT uq_report_evidence_pair UNIQUE (report_id, evidence_id);
    END IF;
END
$$;

COMMIT;
