-- ============================================================================
-- BHARAT CAREER AI — Phase 2 Production PostgreSQL Schema (PostgreSQL 15/16+)
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Core Verified Vacancies Table
CREATE TABLE IF NOT EXISTS vacancies (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug                    TEXT NOT NULL UNIQUE,
    title                   TEXT NOT NULL,
    organization            TEXT NOT NULL,
    sector                  TEXT NOT NULL CHECK (sector IN (
                                'Government', 'PSU', 'Private', 'Apprenticeship',
                                'Internship', 'Research', 'International'
                            )),
    sub_sector              TEXT NOT NULL,
    state                   TEXT NOT NULL,
    qualification           TEXT NOT NULL,
    industry                TEXT NOT NULL,
    vacancies_count         INTEGER NOT NULL CHECK (vacancies_count > 0),
    salary_range            TEXT NOT NULL,
    published_date          DATE NOT NULL,
    closing_date            DATE NOT NULL,
    trending                BOOLEAN NOT NULL DEFAULT FALSE,
    featured                BOOLEAN NOT NULL DEFAULT FALSE,
    summary                 TEXT NOT NULL,
    tags                    TEXT[] NOT NULL DEFAULT '{}',

    -- Priority Feature 1: Official-Source Verification
    official_portal_name    TEXT NOT NULL,
    official_portal_domain  TEXT NOT NULL,
    notification_ref        TEXT NOT NULL,
    notification_url        TEXT NOT NULL CHECK (notification_url ~ '^https://'),
    apply_url               TEXT NOT NULL CHECK (apply_url ~ '^https://'),
    source_sha256           CHAR(64) NOT NULL,
    verification_status     TEXT NOT NULL DEFAULT 'VERIFIED' CHECK (
                                verification_status IN ('VERIFIED', 'REVERIFYING', 'EXPIRED', 'WITHDRAWN')
                            ),
    last_verified_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Version tracking (incremented atomically when corrigenda are added)
    current_version         INTEGER NOT NULL DEFAULT 1,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Full-text search vector
    search_vector           TSVECTOR GENERATED ALWAYS AS (
                                setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
                                setweight(to_tsvector('english', coalesce(organization, '')), 'A') ||
                                setweight(to_tsvector('english', coalesce(summary, '')), 'B') ||
                                setweight(to_tsvector('english', coalesce(state, '') || ' ' || coalesce(sector, '') || ' ' || coalesce(qualification, '')), 'C')
                            ) STORED
);

CREATE INDEX IF NOT EXISTS idx_vacancies_sector_state ON vacancies (sector, state);
CREATE INDEX IF NOT EXISTS idx_vacancies_closing_date ON vacancies (closing_date);
CREATE INDEX IF NOT EXISTS idx_vacancies_qualification ON vacancies (qualification);
CREATE INDEX IF NOT EXISTS idx_vacancies_industry ON vacancies (industry);
CREATE INDEX IF NOT EXISTS idx_vacancies_search_gin ON vacancies USING GIN (search_vector);
CREATE INDEX IF NOT EXISTS idx_vacancies_tags_gin ON vacancies USING GIN (tags);

-- 2. Priority Feature 2: Versioned Corrigenda & Amendments Table
CREATE TABLE IF NOT EXISTS corrigenda (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vacancy_id              UUID NOT NULL REFERENCES vacancies(id) ON DELETE CASCADE,
    version_number          INTEGER NOT NULL CHECK (version_number >= 2),
    version_label           TEXT NOT NULL,
    change_type             TEXT NOT NULL CHECK (change_type IN (
                                'Deadline Extended', 'Vacancies Revised', 'Eligibility Updated',
                                'Cutoff Date Revised', 'Exam Date Changed', 'Notice Withdrawn', 'Other Amendment'
                            )),
    issued_date             DATE NOT NULL,
    previous_value          TEXT NOT NULL,
    revised_value           TEXT NOT NULL,
    summary                 TEXT NOT NULL,
    source_ref              TEXT NOT NULL,
    source_url              TEXT NOT NULL CHECK (source_url ~ '^https://'),
    source_sha256           CHAR(64) NOT NULL,
    diff_payload            JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (vacancy_id, version_number)
);

CREATE INDEX IF NOT EXISTS idx_corrigenda_vacancy_ver ON corrigenda (vacancy_id, version_number DESC);
CREATE INDEX IF NOT EXISTS idx_corrigenda_issued_date ON corrigenda (issued_date DESC);

-- 3. Priority Feature 3: Strict Sector-Isolated Smart Alert Rules
CREATE TABLE IF NOT EXISTS alert_rules (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    target_state            TEXT NOT NULL,
    qualification           TEXT NOT NULL DEFAULT 'ALL',
    allowed_sectors         TEXT[] NOT NULL CHECK (cardinality(allowed_sectors) > 0),
    cadence                 TEXT NOT NULL DEFAULT 'Instant + Corrigenda',
    corrigendum_priority    BOOLEAN NOT NULL DEFAULT TRUE,
    delivery_email          TEXT,
    active                  BOOLEAN NOT NULL DEFAULT TRUE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_alert_rules_state_active ON alert_rules (target_state) WHERE active = TRUE;
CREATE INDEX IF NOT EXISTS idx_alert_rules_sectors_gin ON alert_rules USING GIN (allowed_sectors);

-- 4. Priority Feature 4: Employment News Authorized-Style Factual Digests
CREATE TABLE IF NOT EXISTS employment_news_digests (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    issue_label             TEXT NOT NULL,
    reference_code          TEXT NOT NULL UNIQUE,
    title                   TEXT NOT NULL,
    factual_summary         TEXT NOT NULL,
    official_portal_url     TEXT NOT NULL CHECK (official_portal_url ~ '^https://'),
    vacancy_id              UUID REFERENCES vacancies(id) ON DELETE SET NULL,
    published_date          DATE NOT NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Official-Source Verification Audit Log
CREATE TABLE IF NOT EXISTS verification_audit_logs (
    id                      BIGSERIAL PRIMARY KEY,
    vacancy_id              UUID NOT NULL REFERENCES vacancies(id) ON DELETE CASCADE,
    event_type              TEXT NOT NULL CHECK (event_type IN ('CREATED', 'REVERIFIED', 'CORRIGENDUM_APPLIED', 'EXPIRED')),
    checked_url             TEXT NOT NULL,
    content_sha256          CHAR(64) NOT NULL,
    notes                   TEXT,
    checked_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
