# IMPLEMENTATION_INSTRUCTIONS.md — Ranjish-e-Hind
## Master Operational Handbook for Coding Models and Software Engineers

---

> ### ⚠️ CRITICAL MANDATE FOR CODING AGENTS & DEVELOPERS
> This document is the **authoritative implementation contract**. You must follow these instructions in exact sequence.
> **DO NOT** deviate from the defined architecture.
> **DO NOT** add unrequested frameworks (e.g. do not introduce React/Next.js when Jinja2+HTMX is specified).
> **DO NOT** create microservices. Keep the entire codebase within the unified modular monolith.
> **DO NOT** alter database table names, foreign keys, or enum values.
> Complete each phase entirely, run all verification tests, and confirm acceptance criteria before starting the next phase.

---

## 1. Directory Structure Blueprint

Construct the project layout exactly as shown below:

```text
/home/touseeb/Desktop/Ranjish-e-hind/
├── .env.example                  # Template for environment variables
├── .gitignore                    # Python, venv, IDE, and asset ignore rules
├── pyproject.toml                # Project metadata and dependencies
├── alembic.ini                   # Alembic database migration config
├── README.md                     # Project overview and setup instructions
├── alembic/                      # Database migrations
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
├── app/                          # Core application package
│   ├── __init__.py
│   ├── main.py                   # FastAPI app factory and lifespan
│   ├── core/                     # Shared foundation
│   │   ├── __init__.py
│   │   ├── config.py             # Pydantic Settings
│   │   ├── database.py           # Async SQLAlchemy engine & session
│   │   ├── security.py           # Argon2 hashing & session tokens
│   │   └── ai_gateway/           # Multi-provider AI abstraction
│   │       ├── __init__.py
│   │       ├── base.py           # AIProvider abstract base class
│   │       ├── gemini.py         # Google Gemini adapter
│   │       ├── anthropic.py      # Anthropic Claude adapter
│   │       └── openai.py         # OpenAI adapter
│   ├── models/                   # SQLAlchemy declarative models
│   │   ├── __init__.py
│   │   ├── source.py             # Sources & RawArticles
│   │   ├── cluster.py            # StoryClusters & ClusterArticles
│   │   ├── claim.py              # Claims & FactChecks
│   │   ├── score.py              # StoryScores
│   │   ├── edition.py            # Editions, EditionStories & PublishedArticles
│   │   ├── user.py               # Users & AuditLogs
│   │   └── subscriber.py         # Subscribers & Corrections
│   ├── ingestion/                # News discovery & deduplication
│   │   ├── __init__.py
│   │   ├── feed_poller.py        # RSS/Atom feed parser
│   │   ├── extractor.py          # Trafilatura body cleaner
│   │   ├── deduplicator.py       # SimHash calculation
│   │   └── clusterer.py          # pgvector clustering
│   ├── research/                 # Fact extraction & verification
│   │   ├── __init__.py
│   │   ├── schemas.py            # Pydantic output schemas
│   │   ├── claim_extractor.py    # LLM claim parser
│   │   ├── cross_verifier.py     # Multi-source evidence matching
│   │   └── triage.py             # Sensitivity and defamation filter
│   ├── editorial/                # Urdu journalism & scoring
│   │   ├── __init__.py
│   │   ├── scorer.py             # Importance scoring algorithm
│   │   ├── selector.py           # 15-story selection engine
│   │   ├── urdu_writer.py        # Journalistic Urdu composer
│   │   ├── edariya_writer.py     # Weekly editorial synthesizer
│   │   └── auditor.py            # Goldfish fact-audit subagent
│   ├── publishing/               # Automation, PDF & alerts
│   │   ├── __init__.py
│   │   ├── scheduler.py          # Sunday 5:00 AM IST cron
│   │   ├── pdf_renderer.py       # WeasyPrint PDF compiler
│   │   ├── preflight.py          # Pre-publication gatekeeper
│   │   ├── notifier_email.py     # Resend/SMTP dispatcher
│   │   └── notifier_whatsapp.py  # WhatsApp broadcast dispatcher
│   └── web/                      # Routes & templates
│       ├── __init__.py
│       ├── routes_public.py      # Reader front-page, article, archive
│       ├── routes_admin.py       # Admin dashboard & overrides
│       └── routes_auth.py        # Admin login/logout
├── templates/                    # Jinja2 HTML templates
│   ├── base.html                 # Common bilingual wrapper
│   ├── public/
│   │   ├── index.html            # Broadsheet front page
│   │   ├── article.html          # Individual article view
│   │   ├── archive.html          # Searchable edition archive
│   │   └── corrections.html      # Transparent corrections ledger
│   ├── admin/
│   │   ├── dashboard.html        # Admin overview & queue status
│   │   ├── verify.html           # Fact-checking inspection studio
│   │   └── edition_builder.html  # 15-story drag-and-drop curator
│   └── pdf/
│       └── edition.html          # WeasyPrint print-ready template
├── static/                       # Static web assets
│   ├── css/
│   │   └── styles.css            # Tailwind CSS & typography rules
│   └── fonts/                    # Local WOFF2 fonts
│       ├── NotoNastaliqUrdu-Bold.woff2
│       └── NotoNaskhArabic-Regular.woff2
├── scripts/                      # Operational utilities
│   ├── create_admin.py           # Super-admin CLI seed script
│   ├── seed_sources.py           # Default trusted RSS feeds seed
│   └── backup_db.sh              # Database pg_dump script
└── tests/                        # Automated test suite
    ├── conftest.py
    ├── test_ingestion.py
    ├── test_research.py
    ├── test_editorial.py
    ├── test_publishing.py
    └── test_web.py
```

---

## 2. Phase-by-Phase Execution Order

Implement the project strictly in the following 7 steps:

```text
PHASE 1 (Foundation)  -->  PHASE 2 (Ingestion)   -->  PHASE 3 (Research & Verify)
                                                                 |
PHASE 6 (Public Web)  <--  PHASE 5 (Publishing)  <--  PHASE 4 (Editorial & Urdu)
       |
PHASE 7 (Admin, Subscriptions & QA)
```

---

### Phase 1: Foundation & Data Architecture
1. **Configure Environment**:
   - Create `pyproject.toml` with dependencies listed in `TECH_STACK.md`.
   - Create `.env.example` defining:
     - `DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/ranjish_db`
     - `REDIS_URL=redis://localhost:6379/0`
     - `GEMINI_API_KEY=...`
     - `ANTHROPIC_API_KEY=...`
     - `SECRET_KEY=...`
     - `TIMEZONE=Asia/Kolkata`
2. **Implement Core Engine**:
   - `app/core/config.py`: Load settings using `pydantic-settings`.
   - `app/core/database.py`: Async engine, `AsyncSessionMaker`, and `Base = declarative_base()`.
   - `app/core/security.py`: Implement `hash_password`, `verify_password` (Argon2), and `create_session_token`.
3. **Define SQLAlchemy Models**:
   - Write declarative models in `app/models/` matching `DATABASE_SCHEMA.md` exactly.
   - Ensure `vector(768)` type from `pgvector.sqlalchemy` is used for `raw_articles.embedding` and `story_clusters.centroid_embedding`.
4. **Initialize Alembic**:
   - Run `alembic init -t async alembic`.
   - Configure `alembic/env.py` to import all models and connect via asyncpg.
   - Generate and run the initial migration:
     ```bash
     alembic revision --autogenerate -m "Initial schema"
     alembic upgrade head
     ```
5. **Phase 1 Verification**:
   - Run: `python scripts/create_admin.py --email admin@ranjish.org --password secret`
   - Run: `pytest tests/test_foundation.py` (Verify DB connection, migration, password hashing).

---

### Phase 2: Ingestion & Deduplication
1. **Build HTML Cleaner**:
   - In `app/ingestion/extractor.py`, implement `extract_article(html: str) -> CleanedArticle` using `trafilatura`.
2. **Build SimHash Deduplicator**:
   - In `app/ingestion/deduplicator.py`, calculate 64-bit SimHash over token 3-grams. Implement `is_near_duplicate(hash1, hash2, threshold=3) -> bool`.
3. **Build Feed Poller**:
   - In `app/ingestion/feed_poller.py`, parse feeds using `feedparser`. Respect `is_active` flags and update `last_polled_at`.
4. **Build Vector Clusterer**:
   - In `app/ingestion/clusterer.py`, query existing clusters within 5 days using pgvector cosine distance `<=>`. If similarity $> 0.82$, attach; else create new cluster.
5. **Phase 2 Verification**:
   - Run: `python scripts/seed_sources.py`
   - Trigger a poll and assert that articles are saved in `raw_articles` and clustered into `story_clusters`.

---

### Phase 3: Research & Cross-Verification
1. **Define Pydantic Output Schemas**:
   - Implement `AtomicClaim`, `ExtractedEntity`, `StoryClaimsManifest`, and `ClaimAuditResult` in `app/research/schemas.py`.
2. **Implement Claim Extractor**:
   - In `app/research/claim_extractor.py`, call AI Provider (`gemini-1.5-flash`) using structured output to extract discrete claims from cluster texts.
3. **Implement Cross-Verifier**:
   - In `app/research/cross_verifier.py`, pass the extracted claims and source texts to the reasoning model (`claude-3-5-sonnet`).
   - Classify each claim as `VERIFIED`, `DISPUTED`, `UNVERIFIED`, or `UNSUPPORTED`.
   - Record supporting and contradicting article IDs.
4. **Phase 3 Verification**:
   - Run: `pytest tests/test_research.py` with mocked API fixtures. Verify that contradictory claims trigger `DISPUTED` status.

---

### Phase 4: Editorial Engine & Urdu Composition
1. **Implement Scorer**:
   - In `app/editorial/scorer.py`, compute the weighted composite score based on the formula in `NEWS_RESEARCH_PIPELINE.md`.
2. **Implement 15-Story Selector**:
   - In `app/editorial/selector.py`, select top 15 stories applying category diversity constraints.
3. **Implement Urdu Journalistic Composer**:
   - In `app/editorial/urdu_writer.py`, prompt the high-linguistic model (`claude-3-5-sonnet`) with the formal Urdu journalistic guidelines from `EDITORIAL_AND_VERIFICATION_POLICY.md`.
   - Generate: `headline_urdu` (Nastaliq style), `subheadline_urdu`, `body_urdu` (Naskh style), and `key_takeaways_urdu`.
4. **Implement Edariya (Editorial) Writer**:
   - In `app/editorial/edariya_writer.py`, synthesize the broad themes of the 15 selected stories into a cohesive, front-page Urdu editorial column.
5. **Implement Goldfish Fact-Auditor**:
   - In `app/editorial/auditor.py`, feed the composed Urdu text and verified claim list to an independent reviewer subagent. Reject if unsupported claims are found.
6. **Phase 4 Verification**:
   - Run: `pytest tests/test_editorial.py`. Assert that generated Urdu text is valid UTF-8 Arabic script and passes the fact-alignment test.

---

### Phase 5: Publishing Automation & PDF Generation
1. **Implement Scheduler**:
   - In `app/publishing/scheduler.py`, configure `AsyncIOScheduler` with cron trigger: `day_of_week='sun', hour=5, minute=0, timezone='Asia/Kolkata'`.
2. **Implement Pre-Flight Gatekeeper**:
   - In `app/publishing/preflight.py`, verify that exactly 15 stories exist, veracity $> 0.85$, and PDF checksum is valid.
3. **Implement WeasyPrint PDF Renderer**:
   - In `app/publishing/pdf_renderer.py`, compile `templates/pdf/edition.html` into a vector PDF.
   - Configure HarfBuzz font options and verify Arabic/Urdu ligature shaping.
4. **Phase 5 Verification**:
   - Run manual test script: `python -m app.publishing.test_pdf`
   - Open generated PDF: verify that Nastaliq headlines and Naskh body text render with zero disjointed characters.

---

### Phase 6: Public Newspaper Portal
1. **Build Jinja2 Templates**:
   - `templates/base.html`: Bilingual container with English navigation and RTL content containers.
   - `templates/public/index.html`: Classic broadsheet layout (Masthead, Edariya, Lead Story, 15 Story Cards).
   - `templates/public/article.html`: Single story reading view with font size toggles and evidence accordion.
   - `templates/public/archive.html`: Search and edition history browser.
2. **Configure Tailwind & Web Fonts**:
   - Include Google Fonts `Noto Nastaliq Urdu` and `Noto Naskh Arabic` in `<head>`.
   - Set up CSS classes `.font-masthead`, `.font-urdu-headline`, and `.font-urdu-body`.
3. **Implement Public Routes**:
   - `app/web/routes_public.py`: Deliver HTML views with caching headers.
4. **Phase 6 Verification**:
   - Start server: `uvicorn app.main:app --reload`
   - Visit `http://localhost:8000/` and verify broadsheet layout, mobile responsiveness, and RTL text alignment.

---

### Phase 7: Admin Dashboard & Delivery
1. **Implement Admin Dashboard**:
   - In `app/web/routes_admin.py`, build views for queue monitoring, claim verification, live Urdu preview, and edition override.
2. **Implement Notifiers**:
   - `app/publishing/notifier_email.py`: Send edition digest via Resend/SMTP.
   - `app/publishing/notifier_whatsapp.py`: Dispatch WhatsApp messages via Meta Cloud API.
3. **Hardening**:
   - Configure SlowAPI rate limiters.
   - Set up `scripts/backup_db.sh`.
4. **Phase 7 Verification**:
   - Run full end-to-end smoke test: `pytest tests/test_e2e_pipeline.py`.

---

## 3. Strict Prohibitions ("Never Do" List)

1. **NEVER** build a separate frontend with React, Next.js, or Vue. The frontend must remain server-side rendered Jinja2 + HTMX + Tailwind.
2. **NEVER** use external hosted vector databases (Pinecone, Qdrant). All embeddings must reside in PostgreSQL with `pgvector`.
3. **NEVER** use literal word-for-word machine translation for Urdu. Always use prompt instructions that mandate natural, formal Urdu (*Ba-muhavara aur Faseeh Urdu*).
4. **NEVER** publish an edition without passing through the automated 6-point pre-flight validation gate.
5. **NEVER** remove Pydantic validation layers from AI outputs.
6. **NEVER** store unhashed passwords or plain-text API secrets.
