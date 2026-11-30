# DEVELOPMENT_ROADMAP.md — Ranjish-e-Hind
## Phased Implementation Roadmap, Modules, and Acceptance Criteria

---

## Roadmap Overview

```mermaid
gantt
    title Ranjish-e-Hind Implementation Phases
    dateFormat  YYYY-MM-DD
    section Phase 1: Foundation
    Core Infrastructure & DB Schema       :p1, 2026-12-01, 7d
    section Phase 2: Ingestion
    News Discovery & Semantic Deduplication:p2, after p1, 10d
    section Phase 3: Research
    Atomic Claim Extraction & Verification:p3, after p2, 10d
    section Phase 4: Editorial
    AI Editorial Engine & Urdu Composition:p4, after p3, 10d
    section Phase 5: Publishing
    Sunday 5 AM Scheduler & PDF Engine   :p5, after p4, 8d
    section Phase 6: Public Portal
    Newspaper Web Portal & Typography    :p6, after p5, 8d
    section Phase 7: Delivery & Admin
    Admin Dashboard, Subscriptions & QA  :p7, after p6, 7d
```

---

## Phase 1: Foundation, Data Models & Core Infrastructure

### 1. Objective
Establish the project skeleton, configure PostgreSQL with `pgvector`, set up asynchronous database connection pools, implement database migrations, and deploy authentication and RBAC.

### 2. Features
- Async FastAPI application factory with structured configuration.
- PostgreSQL database setup with pgvector extension enabled.
- Alembic migration scripts generating the 14 core tables.
- Argon2 password hashing and secure session authentication.
- Initial super-admin seed command.

### 3. Expected Files & Modules
- `app/main.py`: FastAPI entrypoint and lifespan events.
- `app/core/config.py`: Pydantic settings loading environment variables.
- `app/core/database.py`: Async SQLAlchemy sessionmaker and engine.
- `app/core/security.py`: Argon2 password hashing and session tokens.
- `app/models/`: SQLAlchemy declarative models for all 14 tables.
- `alembic/`: Migration environment and initial schema revision.
- `scripts/create_admin.py`: CLI script to create super-admin.

### 4. Dependencies
`fastapi`, `uvicorn`, `sqlalchemy[asyncio]`, `asyncpg`, `alembic`, `pgvector`, `pydantic`, `pydantic-settings`, `argon2-cffi`, `loguru`.

### 5. Database Changes
All 14 tables defined in `DATABASE_SCHEMA.md` created with primary keys, foreign keys, and indexes.

### 6. Backend Work
Implement application lifespan handlers to verify database and Redis connectivity on startup. Create session middleware.

### 7. Frontend Work
Basic Jinja2 layout template with Tailwind CSS compilation configuration.

### 8. AI Integration
None in this foundation phase.

### 9. Testing Requirements
- Unit tests verifying password hashing and token generation.
- Integration test for database migrations (upgrade to head, downgrade to base).
- Test session authentication flow.

### 10. Acceptance Criteria
- `alembic upgrade head` runs cleanly without errors.
- Running `scripts/create_admin.py` creates a valid super-admin user.
- Health check endpoint `/api/health` returns `{"status": "ok", "database": "connected"}`.

### 11. Potential Failure Points
- PostgreSQL instance missing `pgvector` extension binaries.
- Asyncpg connection timeout on misconfigured connection strings.

---

## Phase 2: News Ingestion, Cleaning & Semantic Event Clustering

### 1. Objective
Build an automated news discovery engine that monitors trusted RSS/Atom feeds, fetches and cleans article bodies, and clusters articles into unified real-world events using SimHash and vector embeddings.

### 2. Features
- Scheduled feed poller for registered news sources.
- Article body extraction with boilerplate stripping via `trafilatura`.
- 64-bit SimHash near-duplicate detection.
- Vector embedding generation and PostgreSQL HNSW cosine similarity search.
- Automatic creation and updating of `story_clusters`.

### 3. Expected Files & Modules
- `app/ingestion/feed_poller.py`: Background worker polling feeds on schedule.
- `app/ingestion/extractor.py`: HTML cleaning and metadata extraction.
- `app/ingestion/deduplicator.py`: SimHash calculation and Hamming distance comparison.
- `app/ingestion/clusterer.py`: Vector cosine matching and cluster centroid management.
- `app/ingestion/tasks.py`: ARQ background worker tasks for feed ingestion.

### 4. Dependencies
`feedparser`, `trafilatura`, `httpx`, `simhash`, `beautifulsoup4`, `redis`, `arq`.

### 5. Database Changes
Active records in `sources`, `raw_articles`, `story_clusters`, and `cluster_articles`.

### 6. Backend Work
Implement background feed polling loops. Wire up URL canonicalization and database transaction handlers.

### 7. Frontend Work
Admin feed monitoring view displaying active sources and last polled timestamps.

### 8. AI Integration
Text embedding generation (via Gemini `text-embedding-004` or OpenAI `text-embedding-3-small`) to convert raw article titles and summaries into 768-dimensional vectors.

### 9. Testing Requirements
- Unit test for SimHash hamming distance logic.
- Mocked HTTP tests with `respx` verifying feed parsing across diverse RSS formats.
- Clustering integration test: 3 articles covering the same event must join a single cluster.

### 10. Acceptance Criteria
- System poller retrieves articles from 5 test RSS feeds without dropping connections.
- Identical wire articles are deduplicated without creating duplicate clusters.
- Related articles discussing the same event are grouped under a single `story_cluster`.

### 11. Potential Failure Points
- Source websites blocking scrapers with HTTP 403/Cloudflare (mitigated by using RSS feeds and polite headers).
- Slow vector calculations blocking event loops (must run in background worker).

---

## Phase 3: Research Subsystem & Adversarial Cross-Verification

### 1. Objective
Implement the fact-checking engine that extracts atomic factual claims from clustered articles, cross-examines evidence across independent news organizations, and classifies veracity.

### 2. Features
- LLM-powered extraction of atomic claims, named entities, and chronological milestones.
- Multi-source cross-verification engine matching claims against the cluster's accumulated sources.
- Claim classification: `VERIFIED`, `DISPUTED`, `UNVERIFIED`, `UNSUPPORTED`.
- Defamation and sensitivity risk flagging.

### 3. Expected Files & Modules
- `app/research/claim_extractor.py`: Structured prompt pipeline decomposing articles into atomic claims.
- `app/research/cross_verifier.py`: Evidence reconciliation across sources.
- `app/research/triage.py`: Sensitive topic and misinformation risk evaluator.
- `app/research/schemas.py`: Pydantic output schemas for claims and audit results.

### 4. Dependencies
`pydantic`, `google-genai` / `anthropic` SDKs.

### 5. Database Changes
Records written to `claims` and `fact_checks` tables.

### 6. Backend Work
Orchestration pipeline connecting story clusters to research workers.

### 7. Frontend Work
Admin Fact-Checking Inspector: Interactive view showing claims, evidence snippets, and verification status.

### 8. AI Integration
- Fast model (`gemini-1.5-flash`) for claim extraction.
- Reasoning model (`claude-3-5-sonnet` or `gemini-1.5-pro`) for adversarial fact verification.

### 9. Testing Requirements
- Test fixture with synthetic contradictory news reports: system must flag disputed numbers.
- Pydantic schema validation tests ensuring zero missing fields.

### 10. Acceptance Criteria
- Given a cluster of 3 articles, system extracts $\ge 5$ atomic claims with named entities.
- Confirmed facts are stamped `VERIFIED`; single-source rumors stamped `UNVERIFIED`.
- Claims with contradictory numbers stamped `DISPUTED` with both figures noted.

### 11. Potential Failure Points
- Rate limiting or quota exhaustion on LLM APIs (mitigated by fallback providers and exponential backoff).

---

## Phase 4: AI Editorial Engine & Urdu Journalistic Composition

### 1. Objective
Implement the story scoring algorithm, the 15-story selection engine, and the specialized Urdu journalistic writing pipeline that composes publication-ready articles in classical, dignified Urdu.

### 2. Features
- Multi-factor story scoring formula (national significance, global relevance, impact, novelty).
- Selection algorithm choosing the 15 edition stories with category diversity constraints.
- Urdu journalistic composer generating Nastaliq-style headlines and Naskh article bodies.
- Weekly editorial synthesis (اداریہ) for the front page.
- Independent Goldfish fact-auditor validating Urdu text against verified claims.

### 3. Expected Files & Modules
- `app/editorial/scorer.py`: Objective scoring algorithm.
- `app/editorial/selector.py`: Top-15 story selection optimizer.
- `app/editorial/urdu_writer.py`: Journalistic Urdu composition pipeline.
- `app/editorial/edariya_writer.py`: Weekly editorial column generator.
- `app/editorial/auditor.py`: Adversarial zero-context fact alignment checker.

### 4. Dependencies
`anthropic`, `google-genai`, `jinja2`.

### 5. Database Changes
Records created in `story_scores`, `published_articles`, and draft `editions`.

### 6. Backend Work
Composition workflow orchestrating drafting, auditing, and fallback retries.

### 7. Frontend Work
Urdu Content Preview with live Nastaliq and Naskh rendering in the Admin Dashboard.

### 8. AI Integration
- `claude-3-5-sonnet` / `gemini-1.5-pro` for Urdu literary composition.
- Independent auditor subagent for hallucination detection.

### 9. Testing Requirements
- Test scoring algorithm with diverse story weights.
- Test selection optimizer to guarantee exactly 15 stories and category diversity.
- Urdu output validation: verify that text is valid UTF-8 Arabic script and contains no English boilerplate.

### 10. Acceptance Criteria
- Exactly 15 stories are selected across at least 4 distinct categories.
- Articles are drafted in formal, grammatically sound Urdu without colloquial English loan words.
- Goldfish auditor approves articles backed by verified claims and rejects hallucinated text.

### 11. Potential Failure Points
- LLM generating generic translations instead of journalistic prose (mitigated by explicit style guidelines in system prompt).

---

## Phase 5: Publishing Automation, Scheduling & PDF Generation

### 1. Objective
Build the autonomous publishing scheduler that triggers Sunday at 05:00 AM IST, compiles the 15-story edition, generates high-resolution print-ready PDFs with correct Urdu script shaping, and updates publication states.

### 2. Features
- APScheduler cron job locked to `Asia/Kolkata` timezone (Sunday 05:00 AM IST).
- Breaking news publication dispatcher.
- Automated 6-point pre-flight publication gate.
- WeasyPrint PDF compiler with HarfBuzz complex text shaping for Nastaliq and Naskh.
- Edition freeze and permanent archival vault.

### 3. Expected Files & Modules
- `app/publishing/scheduler.py`: Cron scheduler and edition state machine.
- `app/publishing/pdf_renderer.py`: WeasyPrint PDF layout engine.
- `app/publishing/preflight.py`: Pre-publication validation rules.
- `templates/pdf/edition.html`: Print-ready CSS Paged Media template.

### 4. Dependencies
`weasyprint`, `apscheduler`, `pytz`.

### 5. Database Changes
Records in `editions` and `edition_stories` updated to `PUBLISHED` status.

### 6. Backend Work
Atomic database transaction releasing the edition. PDF file storage and checksum generation.

### 7. Frontend Work
PDF download pill on the website and admin release button.

### 8. AI Integration
None (pure publishing automation).

### 9. Testing Requirements
- Timezone test verifying schedule triggers at 05:00 AM IST.
- WeasyPrint render test: verify generated PDF contains valid text, correct page numbers, and unbroken Urdu ligatures.
- Pre-flight gate tests: verify release is blocked if story count != 15.

### 10. Acceptance Criteria
- Sunday 05:00 AM IST cron job triggers automatically without manual intervention.
- Pre-flight checks pass and set `edition.status = PUBLISHED`.
- Downloadable PDF is generated with vector-crisp Urdu typography and correct page margins.

### 11. Potential Failure Points
- Missing system font dependencies (`pango`, `cairo`, `harfbuzz`) causing WeasyPrint font fallback errors.

---

## Phase 6: Public Newspaper Portal, Typography & Archive

### 1. Objective
Develop the public reader-facing newspaper portal with bilingual layout (English chrome, Urdu content), responsive mobile/desktop broadsheet design, individual article views, and permanent searchable archives.

### 2. Features
- Classic newspaper broadsheet homepage with Nastaliq masthead, weekly Edariya, and lead story.
- Responsive category grids for the 15 edition stories.
- Individual article pages with reading toolbar, font size toggles, and evidence drawer.
- Searchable edition archive by date and topic.
- Dedicated `/corrections` transparency ledger.
- OpenGraph metadata and RSS feeds.

### 3. Expected Files & Modules
- `app/web/routes_public.py`: Public reader endpoints.
- `templates/public/`: Jinja2 templates (`base.html`, `index.html`, `article.html`, `archive.html`, `corrections.html`).
- `static/css/`: Tailwind CSS styles with RTL utilities and font configurations.
- `static/fonts/`: Local WOFF2 font fallbacks for Noto Nastaliq Urdu and Noto Naskh Arabic.

### 4. Dependencies
`jinja2`, `fastapi`, `tailwind`.

### 5. Database Changes
Read-only queries with caching on public routes.

### 6. Backend Work
Optimized SQL queries with eager loading of sources and claims to prevent N+1 queries.

### 7. Frontend Work
- Responsive broadsheet grid (3 columns on desktop, single column on mobile).
- HTMX-driven dynamic search and archive filtering.
- Accessible font toggle buttons.

### 8. AI Integration
None.

### 9. Testing Requirements
- Cross-browser responsive rendering tests.
- SEO and meta-tag verification (valid OpenGraph title and Urdu description).
- Performance test: front-page time-to-first-byte (TTFB) < 150ms.

### 10. Acceptance Criteria
- Website loads cleanly on mobile and desktop devices.
- Nastaliq headlines render with appropriate vertical spacing and zero clipping.
- Article body in Naskh reads smoothly with justification.
- Archive permits browsing past Sunday editions by date.

### 11. Potential Failure Points
- Large Nastaliq font line-height clipping top accents (mitigated by setting CSS `line-height: 1.8+`).

---

## Phase 7: Subscriptions, Admin Dashboard & Production Hardening

### 1. Objective
Complete the secure administrative dashboard, implement reader subscription channels (Email and WhatsApp), and execute production hardening (rate limiting, backups, logging).

### 2. Features
- Admin dashboard for monitoring ingestion, claim verification, and manual overrides.
- Email newsletter dispatch via Resend / SMTP.
- WhatsApp broadcast integration via Meta Cloud API / Twilio.
- SlowAPI rate limiting on public and admin routes.
- Automated daily database backup scripts.
- Structured Loguru JSON logging.

### 3. Expected Files & Modules
- `app/web/routes_admin.py`: Admin dashboard routes and HTMX endpoints.
- `app/publishing/notifier_email.py`: Email broadcast dispatcher.
- `app/publishing/notifier_whatsapp.py`: WhatsApp broadcast dispatcher.
- `scripts/backup_db.sh`: Automated PostgreSQL backup script.
- `templates/admin/`: Admin UI templates.

### 4. Dependencies
`slowapi`, `resend`, `twilio` (or `httpx`).

### 5. Database Changes
Records in `subscribers`, `users`, and `audit_logs`.

### 6. Backend Work
Queueing broadcast tasks in background workers to prevent email/message rate limits from blocking publishing.

### 7. Frontend Work
Admin tables with HTMX inline status updates, filter bars, and modal drawers.

### 8. AI Integration
Admin model configuration panel allowing switching between Gemini, Claude, and OpenAI.

### 9. Testing Requirements
- Subscriber opt-in and confirmation flow test.
- Rate limiting unit test: 121st request receives HTTP 429.
- End-to-end smoke test of full pipeline from ingestion to publication.

### 10. Acceptance Criteria
- Admins can log in, inspect clusters, edit Urdu copy, and trigger emergency overrides.
- Subscribers receive the weekly edition digest upon publication.
- Audit logs capture every privileged administrative action.

### 11. Potential Failure Points
- WhatsApp API account template rejection (mitigated by using pre-approved transactional templates).
