-- JobAI Pro — PostgreSQL Schema
-- All fields extracted during scraping stored as proper columns
-- No raw_data dumping — every field is queryable

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ── Users ────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name          VARCHAR(255)    NOT NULL,
    email         VARCHAR(255)    UNIQUE NOT NULL,
    phone         VARCHAR(50),
    parsed_resume JSONB           NOT NULL,
    search_queries JSONB          NOT NULL,
    created_at    TIMESTAMPTZ     DEFAULT CURRENT_TIMESTAMP,
    updated_at    TIMESTAMPTZ     DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_users_email       ON users(email);
CREATE INDEX idx_users_created_at  ON users(created_at DESC);

-- ── Scraped Jobs ─────────────────────────────────────────────────────────────
-- Every field the scraper extracts gets its own column
CREATE TABLE IF NOT EXISTS scraped_jobs (
    id                UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    job_id            VARCHAR(100) NOT NULL,
    source            VARCHAR(50)  NOT NULL,               -- 'linkedin' | 'indeed'

    -- Core fields
    job_title         TEXT         NOT NULL,
    company           TEXT,
    location          TEXT,
    salary            TEXT,
    job_url           TEXT,
    description       TEXT,
    has_easy_apply    BOOLEAN      DEFAULT FALSE,

    -- Structured metadata extracted from the detail panel
    posted_time       TEXT,                                -- e.g. "Reposted 7 hours ago"
    workplace_type    TEXT,                                -- e.g. "On-site", "Remote", "Hybrid"
    job_type          TEXT,                                -- e.g. "Full-time", "Contract", "Internship"
    company_logo      TEXT,
    applicants        TEXT,
    is_promoted       BOOLEAN      DEFAULT FALSE,

    -- Hiring team (stored as JSONB array since it's naturally nested)
    hiring_team       JSONB,

    -- When this row was inserted
    scraped_at        TIMESTAMPTZ  DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT unique_job UNIQUE (job_id, source)
);
CREATE INDEX idx_jobs_job_id       ON scraped_jobs(job_id, source);
CREATE INDEX idx_jobs_source        ON scraped_jobs(source);
CREATE INDEX idx_jobs_company       ON scraped_jobs(company);
CREATE INDEX idx_jobs_posted        ON scraped_jobs(posted_time);
CREATE INDEX idx_jobs_scraped_at    ON scraped_jobs(scraped_at DESC);
CREATE INDEX idx_jobs_easy_apply    ON scraped_jobs(has_easy_apply) WHERE has_easy_apply;

-- ── Recommendations ──────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS recommendations (
    id                 UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    job_id             UUID    NOT NULL REFERENCES scraped_jobs(id) ON DELETE CASCADE,
    user_id            UUID    REFERENCES users(id) ON DELETE SET NULL,
    recommendation_score FLOAT  NOT NULL,
    content_similarity FLOAT,
    knowledge_score    FLOAT,
    implicit_score     FLOAT,
    recommended_at     TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_recs_job_id   ON recommendations(job_id);
CREATE INDEX idx_recs_user_id  ON recommendations(user_id);
CREATE INDEX idx_recs_score    ON recommendations(recommendation_score DESC);

-- ── Task Logs ────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS task_logs (
    id           UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    task_id      VARCHAR(20)  UNIQUE NOT NULL,
    task_type    VARCHAR(100) NOT NULL,
    status       VARCHAR(20)  NOT NULL DEFAULT 'running',
    progress     INTEGER      NOT NULL DEFAULT 0,
    message      TEXT,
    output       TEXT,
    error        TEXT,
    started_at   TIMESTAMPTZ  DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMPTZ
);
CREATE INDEX idx_tasks_task_id  ON task_logs(task_id);
CREATE INDEX idx_tasks_status   ON task_logs(status);

-- ── Trigger: updated_at on users ─────────────────────────────────────────────
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER update_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();
