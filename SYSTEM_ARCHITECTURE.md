# SYSTEM_ARCHITECTURE.md — Ranjish-e-Hind
## High-Level System Architecture and Component Specifications

---

## 1. Architectural Philosophy: The Modular Monolith

To achieve maximum reliability, low operational overhead, single-transaction data integrity, and swift developer velocity, *Ranjish-e-Hind* is structured as a **Modular Monolith**.

### Why Not Microservices?
- **Cognitive & Operational Overhead**: Microservices introduce distributed transaction hazards, network latency, multi-repo synchronization, complex container orchestration (Kubernetes), and higher cloud infrastructure costs. For an autonomous newsroom operating on a weekly cadence, this is gratuitous over-engineering ("anti-Ponytail").
- **Data Coherence**: The news pipeline—from raw RSS feed to fact-checked claim, to story score, to Urdu edition story—requires strong referential integrity, atomic database updates, and immediate consistency across editorial stages.
- **Strict Module Boundaries**: Although contained in a unified codebase, each subsystem is encapsulated within its own domain namespace with well-defined interfaces and zero circular dependencies.

```mermaid
flowchart TD
    subgraph ExternalSources["External Ingestion Layer"]
        RSS["RSS Feeds & Wire Services\n(The Hindu, PTI, Reuters, BBC, etc.)"]
        APIs["News APIs & GNews"]
        Reach["Agent-Reach Platform Reader\n(YouTube Subtitles, Public Web)"]
    end

    subgraph CorePlatform["Ranjish-e-Hind Modular Monolith"]
        subgraph IngestionSubsystem["1. Ingestion & Discovery Engine"]
            Collector["Feed Collector & Crawler"]
            Cleaner["Text Extractor & Sanitizer"]
            Deduplicator["MinHash & Vector Deduplicator"]
        end

        subgraph ResearchSubsystem["2. Research & Verification Engine"]
            EntityExtractor["Entity & Timeline Parser"]
            ClaimExtractor["Atomic Claim Matrix Extractor"]
            FactVerifier["Adversarial Multi-Source Verifier"]
            MisinfoDetector["Sensitivity & Bias Triage"]
        end

        subgraph EditorialSubsystem["3. AI Editorial & Composition Engine"]
            StoryRanker["Significance & Impact Scorer"]
            EditionSelector["Top-15 Story Selection Optimizer"]
            UrduComposer["Urdu Journalistic Drafter (Faseeh Urdu)"]
            EditorialSynthesizer["Edariya (Weekly Editorial) Writer"]
            HallucinationAuditor["Goldfish Adversarial Verifier (Auditor)"]
        end

        subgraph PublishingSubsystem["4. Publishing & Delivery Engine"]
            Scheduler["IST Cron Scheduler (Sunday 5:00 AM)"]
            EditionManager["Edition Assembler & PDF Generator"]
            NotificationDispatcher["Email & WhatsApp Broadcast Dispatcher"]
        end

        subgraph WebSubsystem["5. Presentation & Admin Layer"]
            PublicWeb["Public Newspaper Portal (SSR + HTMX)"]
            AdminUI["Secure Editorial Admin Dashboard"]
            API["RESTful OpenAPI Service"]
        end

        subgraph DataLayer["Storage & Cache"]
            PostgreSQL[("PostgreSQL 16+\n(Relational Data + pgvector)")]
            Redis[("Redis 7+\n(Job Queues & Cache)")]
            FileStorage[("Local / S3 Compatible\nDocument Storage (PDFs & Assets)")]
        end
    end

    ExternalSources --> IngestionSubsystem
    IngestionSubsystem --> DataLayer
    DataLayer --> ResearchSubsystem
    ResearchSubsystem --> EditorialSubsystem
    EditorialSubsystem --> DataLayer
    PublishingSubsystem --> DataLayer
    PublishingSubsystem --> WebSubsystem
    WebSubsystem --> Readers["Public Readers & Subscribers"]
    AdminUI --> Editors["Administrators & Editors"]
```

---

## 2. Core System Components & Subsystem Boundaries

The codebase is organized into six strictly isolated domain packages under `app/`:

### A. `app.ingestion` (News Discovery & Ingestion)
- **Responsibility**: Connects to external news feeds, parses XML/RSS/Atom feeds, fetches web articles via asynchronous HTTP, sanitizes raw HTML, strips advertisements, and deposits immutable raw articles into the database.
- **Key Modules**:
  - `feed_poller.py`: Background poller for registered RSS/Atom feeds.
  - `article_extractor.py`: HTML cleaner using `trafilatura` and `readability-lxml`.
  - `deduplicator.py`: Computes 64-bit SimHash and pgvector cosine embeddings to cluster articles discussing identical events.

### B. `app.research` (Fact Extraction & Cross-Source Verification)
- **Responsibility**: Takes clustered articles, extracts atomic factual claims, identifies named entities and chronological milestones, queries cross-source references, and grades claim veracity.
- **Key Modules**:
  - `claim_extractor.py`: Identifies distinct verifiable statements from source texts.
  - `cross_verifier.py`: Matches claims across independent reporting houses.
  - `veracity_evaluator.py`: Classifies claims into `VERIFIED`, `DISPUTED`, `UNVERIFIED`, or `UNSUPPORTED`.
  - `risk_triage.py`: Flags defamatory claims, unconfirmed breaking reports, and national security sensitivities.

### C. `app.editorial` (AI Journalism & Urdu Composition)
- **Responsibility**: Scores news clusters on public interest, selects the 15 edition stories, composes professional Urdu articles adhering to classical journalism standards, drafts the weekly editorial, and runs hallucination audits.
- **Key Modules**:
  - `scoring_engine.py`: Multi-factor weighting formula (National, Global, Severity, Public Interest, Novelty).
  - `edition_curator.py`: Selects exactly 15 top-ranked stories with category diversity constraints.
  - `urdu_writer.py`: Generates headlines (Nastaliq style) and detailed article bodies (Naskh style).
  - `edariya_writer.py`: Synthesizes the weekly front-page philosophical and political editorial.
  - `audit_subagent.py`: Independent LLM auditor verifying that no Urdu text deviates from verified facts.

### D. `app.publishing` (Scheduling, PDF Generation & Notifications)
- **Responsibility**: Manages the publication state machine, triggers the Sunday 05:00 AM IST release, compiles high-resolution print-ready PDFs with native Urdu script shaping, and dispatches reader alerts.
- **Key Modules**:
  - `scheduler.py`: Robust cron management with timezone locks to Indian Standard Time.
  - `pdf_renderer.py`: WeasyPrint engine configured with HarfBuzz text shaping and font configurations.
  - `notifier_email.py`: Resend / SMTP transactional email dispatcher.
  - `notifier_whatsapp.py`: WhatsApp Cloud API / Twilio broadcast worker.

### E. `app.web` (Public Newspaper Portal & Admin Interface)
- **Responsibility**: Serves the bilingual web interface (English chrome, Urdu content), public article pages, edition archive, reader subscriptions, and the password-protected admin dashboard.
- **Key Modules**:
  - `routes_public.py`: Public reader-facing views (Front Page, Article, Archive, Search).
  - `routes_admin.py`: Editorial dashboard, source control, manual override, logs, and queue monitor.
  - `routes_auth.py`: Admin session management, 2FA, and role-based access control.

### F. `app.core` (Shared Infrastructure & AI Gateway)
- **Responsibility**: Database connectivity, configuration management, caching, background worker client, and the unified AI Provider Adapter.
- **Key Modules**:
  - `config.py`: Environment variable loading using Pydantic Settings.
  - `database.py`: SQLAlchemy async engine and sessionmaker.
  - `ai_gateway.py`: Multi-provider abstraction layer (Gemini, Claude, OpenAI, Ollama).

---

## 3. The Article Lifecycle & State Machine

Every piece of news passes through a deterministic, auditable state machine:

```mermaid
stateDiagram-v2
    [*] --> Ingested: Feed Polled / Raw Article Stored
    Ingested --> Clustered: SimHash / Vector Matching with Event Cluster
    Clustered --> Researched: Atomic Claims & Entities Extracted
    Researched --> FactChecked: Multi-Source Evidence Cross-Examined
    FactChecked --> Scored: Ranked for Impact & Significance
    
    state Decision <<choice>>
    Scored --> Decision: Breaking News or Weekly Candidate?
    
    Decision --> BreakingDraft: Breaking Severity > 0.85 & Veracity = Verified
    Decision --> EditionCandidate: Standard Sunday Edition Pool
    
    BreakingDraft --> UrduComposed: AI Composes Urdu Breaking Story
    EditionCandidate --> Selected: Selected in Top 15 (Saturday 23:00 IST)
    Selected --> UrduComposed: AI Composes Urdu Newspaper Article
    
    UrduComposed --> QualityAudited: Goldfish LLM Verifies Against Facts
    QualityAudited --> Scheduled: Approved for Publication
    QualityAudited --> Rejected: Failed Fact Audit / Hallucination Detected
    
    Scheduled --> Published: IST Sunday 05:00 AM (or Immediate Breaking)
    Published --> Archived: Permanent Searchable Edition Vault
```

### State Definitions
1. **`INGESTED`**: Raw article text, metadata, and source URL stored.
2. **`CLUSTERED`**: Article matched with related reports about the same real-world incident.
3. **`RESEARCHED`**: Claims, named entities, locations, quotes, and timeline extracted.
4. **`FACT_CHECKED`**: Claims cross-verified against at least 2 independent reputable sources.
5. **`SCORED`**: Algorithmic score calculated based on national/international impact.
6. **`SELECTED`**: Chosen as one of the 15 stories for the upcoming Sunday edition (or marked for breaking dispatch).
7. **`URDU_COMPOSED`**: Professional Urdu headline and body composed.
8. **`QUALITY_AUDITED`**: Passed independent adversarial fact-alignment inspection.
9. **`SCHEDULED`**: Queued for automated Sunday 05:00 AM IST release.
10. **`PUBLISHED`**: Publicly live on the website and PDF edition.

---

## 4. Asynchronous Task Processing & Concurrency Model

News discovery, web crawling, vector similarity calculations, AI calls, and PDF generation are I/O and CPU-intensive operations. They must never block the public web server.

### Concurrency Architecture
- **Web Layer**: Asynchronous FastAPI server powered by `uvicorn` handling HTTP requests in non-blocking event loops.
- **Background Worker**: `ARQ` (Async Redis Queue) or `Celery` workers running dedicated worker processes.
- **Task Isolation**:
  - `queue:ingestion`: Light, frequent network requests (polling feeds every 15-30 minutes).
  - `queue:research`: LLM-heavy, rate-limited research and claim-extraction tasks.
  - `queue:composition`: LLM Urdu drafting and adversarial audit calls.
  - `queue:pdf`: Heavy CPU tasks (WeasyPrint document rendering and image compression).
  - `queue:notifications`: Outbound network I/O for email and WhatsApp broadcasts.

---

## 5. Temporal Scheduling & Timezone Policy

- **Standard Timezone**: All publication schedules, edition deadlines, editorial logs, and reader-facing timestamps operate strictly on **Indian Standard Time (IST / Asia/Kolkata / UTC+05:30)**.
- **The Sunday 05:00 AM IST Release Gate**:
  - 23:00 IST Saturday: News intake freeze for edition consideration. Top 15 stories selected.
  - 00:00–02:00 IST Sunday: Urdu composition, adversarial fact-checking, and editorial column generation.
  - 02:00–04:00 IST Sunday: PDF rendering, digital layout verification, and pre-flight checks.
  - 04:30 IST Sunday: Automated system pre-flight greenlight.
  - 05:00 IST Sunday: Atomic database commit setting `edition.status = PUBLISHED`, front-page cache invalidation, and notification push.
