# DATABASE_SCHEMA.md — Ranjish-e-Hind
## Relational & Vector Database Architecture (PostgreSQL 16+ with `pgvector`)

---

## 1. Schema Diagram (Entity-Relationship)

```mermaid
erDiagram
    SOURCES ||--o{ RAW_ARTICLES : publishes
    RAW_ARTICLES }o--o{ CLUSTER_ARTICLES : belongs_to
    STORY_CLUSTERS ||--o{ CLUSTER_ARTICLES : groups
    STORY_CLUSTERS ||--o{ CLAIMS : contains
    CLAIMS ||--o{ FACT_CHECKS : evaluated_by
    STORY_CLUSTERS ||--o| STORY_SCORES : scored_with
    STORY_CLUSTERS ||--o| PUBLISHED_ARTICLES : drafted_into
    EDITIONS ||--o{ EDITION_STORIES : contains
    PUBLISHED_ARTICLES ||--o| EDITION_STORIES : assigned_to
    PUBLISHED_ARTICLES ||--o{ CORRECTIONS : amended_by
    USERS ||--o{ AUDIT_LOGS : performs
```

---

## 2. PostgreSQL DDL Specification

```sql
-- Enable necessary extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "vector";

-- ============================================================================
-- ENUM TYPES
-- ============================================================================

CREATE TYPE source_tier AS ENUM ('TIER_1_WIRE', 'TIER_2_NATIONAL', 'TIER_3_REGIONAL', 'TIER_4_SPECIALIST');
CREATE TYPE verification_status AS ENUM ('VERIFIED', 'DISPUTED', 'UNVERIFIED', 'UNSUPPORTED');
CREATE TYPE story_category AS ENUM ('NATIONAL', 'INTERNATIONAL', 'ECONOMY', 'JUDICIARY_LAW', 'SOCIETY_CULTURE', 'SCIENCE_ENVIRONMENT');
CREATE TYPE edition_status AS ENUM ('DRAFT', 'CURATED', 'COMPOSED', 'AUDITED', 'PUBLISHED', 'ARCHIVED');
CREATE TYPE user_role AS ENUM ('SUPER_ADMIN', 'EDITOR', 'READONLY_AUDITOR');
CREATE TYPE subscriber_channel AS ENUM ('EMAIL', 'WHATSAPP', 'BOTH');

-- ============================================================================
-- 1. SOURCES TABLE
-- ============================================================================
CREATE TABLE sources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(150) NOT NULL,
    base_url VARCHAR(255) NOT NULL,
    feed_url VARCHAR(500) NOT NULL UNIQUE,
    feed_type VARCHAR(20) DEFAULT 'RSS' CHECK (feed_type IN ('RSS', 'ATOM', 'API', 'SCRAPE')),
    tier source_tier NOT NULL DEFAULT 'TIER_2_NATIONAL',
    trust_weight NUMERIC(3, 2) NOT NULL DEFAULT 1.00 CHECK (trust_weight BETWEEN 0.10 AND 2.00),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_polled_at TIMESTAMPTZ,
    last_error_message TEXT
);

CREATE INDEX idx_sources_active ON sources (is_active);

-- ============================================================================
-- 2. RAW ARTICLES TABLE
-- ============================================================================
CREATE TABLE raw_articles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id UUID NOT NULL REFERENCES sources(id) ON DELETE RESTRICT,
    external_id VARCHAR(500),
    url VARCHAR(1000) NOT NULL UNIQUE,
    title VARCHAR(500) NOT NULL,
    author VARCHAR(255),
    published_at_source TIMESTAMPTZ,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    content_raw TEXT NOT NULL,
    content_clean TEXT NOT NULL,
    language VARCHAR(10) DEFAULT 'en',
    simhash_64 BIGINT,
    embedding vector(768),
    CONSTRAINT uq_source_external UNIQUE (source_id, external_id)
);

CREATE INDEX idx_raw_articles_ingested ON raw_articles (ingested_at DESC);
CREATE INDEX idx_raw_articles_simhash ON raw_articles (simhash_64);

-- ============================================================================
-- 3. STORY CLUSTERS TABLE
-- ============================================================================
CREATE TABLE story_clusters (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    canonical_title VARCHAR(500) NOT NULL,
    event_summary TEXT NOT NULL,
    category story_category NOT NULL DEFAULT 'NATIONAL',
    cluster_fingerprint BIGINT,
    centroid_embedding vector(768),
    first_article_at TIMESTAMPTZ NOT NULL,
    last_article_at TIMESTAMPTZ NOT NULL,
    article_count INT NOT NULL DEFAULT 1,
    source_diversity_count INT NOT NULL DEFAULT 1,
    is_breaking_candidate BOOLEAN NOT NULL DEFAULT FALSE,
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_story_clusters_dates ON story_clusters (last_article_at DESC);
CREATE INDEX idx_story_clusters_category ON story_clusters (category);
-- HNSW Vector Index for Semantic Matching
CREATE INDEX idx_story_clusters_embedding ON story_clusters 
USING hnsw (centroid_embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);

-- ============================================================================
-- 4. CLUSTER ARTICLES (M:N JOIN TABLE)
-- ============================================================================
CREATE TABLE cluster_articles (
    cluster_id UUID NOT NULL REFERENCES story_clusters(id) ON DELETE CASCADE,
    raw_article_id UUID NOT NULL REFERENCES raw_articles(id) ON DELETE RESTRICT,
    similarity_score NUMERIC(4, 3) NOT NULL CHECK (similarity_score BETWEEN 0.0 AND 1.0),
    linked_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (cluster_id, raw_article_id)
);

-- ============================================================================
-- 5. ATOMIC CLAIMS TABLE
-- ============================================================================
CREATE TABLE claims (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cluster_id UUID NOT NULL REFERENCES story_clusters(id) ON DELETE CASCADE,
    claim_text TEXT NOT NULL,
    named_entities JSONB DEFAULT '[]'::jsonb, -- e.g. [{"entity": "Supreme Court", "type": "ORG"}]
    extracted_quote TEXT,
    speaker_or_actor VARCHAR(255),
    veracity verification_status NOT NULL DEFAULT 'UNVERIFIED',
    confidence_score NUMERIC(3, 2) NOT NULL DEFAULT 0.50 CHECK (confidence_score BETWEEN 0.0 AND 1.0),
    is_sensitive BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_claims_cluster ON claims (cluster_id);
CREATE INDEX idx_claims_veracity ON claims (veracity);

-- ============================================================================
-- 6. FACT CHECKS & EVIDENCE TABLE
-- ============================================================================
CREATE TABLE fact_checks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    claim_id UUID NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    supporting_raw_article_ids UUID[] DEFAULT '{}',
    contradicting_raw_article_ids UUID[] DEFAULT '{}',
    verdict verification_status NOT NULL,
    verification_rationale TEXT NOT NULL,
    model_name VARCHAR(100) NOT NULL,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_fact_checks_claim ON fact_checks (claim_id);

-- ============================================================================
-- 7. STORY SCORES TABLE
-- ============================================================================
CREATE TABLE story_scores (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cluster_id UUID NOT NULL UNIQUE REFERENCES story_clusters(id) ON DELETE CASCADE,
    national_significance NUMERIC(3, 2) NOT NULL CHECK (national_significance BETWEEN 0.0 AND 1.0),
    international_relevance NUMERIC(3, 2) NOT NULL CHECK (international_relevance BETWEEN 0.0 AND 1.0),
    public_impact NUMERIC(3, 2) NOT NULL CHECK (public_impact BETWEEN 0.0 AND 1.0),
    urgency_severity NUMERIC(3, 2) NOT NULL CHECK (urgency_severity BETWEEN 0.0 AND 1.0),
    source_diversity_factor NUMERIC(3, 2) NOT NULL CHECK (source_diversity_factor BETWEEN 0.0 AND 1.0),
    aggregate_score NUMERIC(4, 2) NOT NULL, -- Weighted sum
    scoring_notes JSONB DEFAULT '{}'::jsonb,
    scored_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_story_scores_aggregate ON story_scores (aggregate_score DESC);

-- ============================================================================
-- 8. EDITIONS TABLE
-- ============================================================================
CREATE TABLE editions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    edition_number INT NOT NULL UNIQUE,
    publish_date_ist DATE NOT NULL UNIQUE,
    status edition_status NOT NULL DEFAULT 'DRAFT',
    editorial_intro_urdu TEXT, -- The "Edariya" (اداریہ)
    editorial_intro_english_brief TEXT,
    pdf_url VARCHAR(1000),
    pdf_checksum VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at_ist TIMESTAMPTZ
);

CREATE INDEX idx_editions_date ON editions (publish_date_ist DESC);
CREATE INDEX idx_editions_status ON editions (status);

-- ============================================================================
-- 9. PUBLISHED ARTICLES TABLE
-- ============================================================================
CREATE TABLE published_articles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cluster_id UUID NOT NULL REFERENCES story_clusters(id) ON DELETE RESTRICT,
    slug VARCHAR(255) NOT NULL UNIQUE,
    category story_category NOT NULL,
    is_breaking BOOLEAN NOT NULL DEFAULT FALSE,
    headline_urdu TEXT NOT NULL,
    subheadline_urdu TEXT,
    body_urdu TEXT NOT NULL,
    english_summary TEXT NOT NULL,
    key_takeaways_urdu JSONB DEFAULT '[]'::jsonb,
    sources_cited JSONB NOT NULL DEFAULT '[]'::jsonb, -- [{"source_name": "PTI", "url": "..."}]
    fact_check_summary JSONB DEFAULT '{}'::jsonb,
    view_count INT NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    published_at_ist TIMESTAMPTZ NOT NULL,
    updated_at_ist TIMESTAMPTZ NOT NULL
);

CREATE INDEX idx_published_articles_slug ON published_articles (slug);
CREATE INDEX idx_published_articles_category ON published_articles (category);
CREATE INDEX idx_published_articles_published ON published_articles (published_at_ist DESC);

-- ============================================================================
-- 10. EDITION STORIES (LINKING 15 STORIES TO AN EDITION)
-- ============================================================================
CREATE TABLE edition_stories (
    edition_id UUID NOT NULL REFERENCES editions(id) ON DELETE CASCADE,
    article_id UUID NOT NULL REFERENCES published_articles(id) ON DELETE RESTRICT,
    position INT NOT NULL CHECK (position BETWEEN 1 AND 15),
    section_page INT NOT NULL DEFAULT 1,
    is_lead_story BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (edition_id, article_id),
    CONSTRAINT uq_edition_position UNIQUE (edition_id, position)
);

-- ============================================================================
-- 11. CORRECTIONS & CLARIFICATIONS TABLE
-- ============================================================================
CREATE TABLE corrections (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    article_id UUID NOT NULL REFERENCES published_articles(id) ON DELETE CASCADE,
    correction_text_urdu TEXT NOT NULL,
    correction_text_english TEXT NOT NULL,
    original_text_snippet TEXT,
    reason TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    announced_at_ist TIMESTAMPTZ NOT NULL
);

CREATE INDEX idx_corrections_article ON corrections (article_id);

-- ============================================================================
-- 12. USERS & ROLES TABLE
-- ============================================================================
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(150) NOT NULL,
    role user_role NOT NULL DEFAULT 'EDITOR',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_login_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- 13. SUBSCRIBERS TABLE
-- ============================================================================
CREATE TABLE subscribers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE,
    whatsapp_number VARCHAR(30) UNIQUE,
    channel subscriber_channel NOT NULL DEFAULT 'EMAIL',
    is_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
    confirmation_token VARCHAR(100),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    subscribed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    unsubscribed_at TIMESTAMPTZ,
    CONSTRAINT chk_subscriber_contact CHECK (email IS NOT NULL OR whatsapp_number IS NOT NULL)
);

CREATE INDEX idx_subscribers_active ON subscribers (is_active, is_confirmed);

-- ============================================================================
-- 14. AUDIT LOGS TABLE
-- ============================================================================
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id UUID REFERENCES users(id) ON DELETE SET NULL,
    actor_type VARCHAR(50) NOT NULL DEFAULT 'SYSTEM', -- 'SYSTEM', 'USER', 'CRON_JOB'
    action VARCHAR(100) NOT NULL, -- e.g. 'EDITION_PUBLISHED', 'STORY_OVERRIDDEN'
    target_type VARCHAR(100) NOT NULL,
    target_id UUID,
    details JSONB DEFAULT '{}'::jsonb,
    ip_address VARCHAR(45),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_audit_logs_created ON audit_logs (created_at DESC);
CREATE INDEX idx_audit_logs_action ON audit_logs (action);
```
