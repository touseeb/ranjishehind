# TECH_STACK.md — Ranjish-e-Hind
## Technology Stack Evaluation, Rationale, and Architecture Trade-offs

---

## 1. Stack Summary Table

| Layer | Selected Technology | Primary Alternative Evaluated | Key Rationale for Selection |
| :--- | :--- | :--- | :--- |
| **Language Runtime** | Python 3.12+ / 3.14 | Node.js (TypeScript) / Go | Supreme AI/LLM SDK ecosystem, rich NLP, native vector math, WeasyPrint compatibility. |
| **Backend Framework** | **FastAPI** | Django / Express / Flask | High-performance async I/O, automatic OpenAPI docs, Pydantic v2 validation, lightweight modular architecture. |
| **Database & Vectors** | **PostgreSQL 16+ with `pgvector`** | MySQL / MongoDB / Pinecone | Eliminates separate vector DB; ACID compliance, robust relational integrity, native JSONB, SimHash/cosine indexing. |
| **ORM / Migration** | **SQLAlchemy 2.0 (Async) + Alembic** | Prisma / Tortoise-ORM | Industry standard for Python, robust connection pooling, explicit transaction control, typed async queries. |
| **Frontend Strategy** | **Jinja2 + HTMX + Tailwind CSS + Alpine.js** | Next.js / Nuxt / SvelteKit | Server-side rendered (instant SEO), no separate Node daemon, zero JS build sync headaches, native RTL typography support. |
| **Task Queue & Cache** | **Redis 7+ with ARQ** | Celery + RabbitMQ / RQ | Asynchronous native Python queue (`arq` uses `asyncio`), lightweight, low memory footprint, simple Redis backend. |
| **Cron Scheduling** | **APScheduler 3.x / 4.x (Async)** | Systemd Cron / Celery Beat | In-process Python scheduler aware of IST timezone, dynamically introspectable via Admin UI. |
| **PDF Generation** | **WeasyPrint (with HarfBuzz & Pango)** | Puppeteer / wkhtmltopdf / ReportLab | True print-quality CSS paged media support, correct OpenType complex script shaping for Urdu Nastaliq/Naskh ligatures. |
| **News Ingestion** | **Trafilatura + Feedparser + HTTPX** | Scrapy / Newspaper3k | Trafilatura is the benchmark for high-accuracy article body extraction, metadata parsing, and boilerplate removal. |
| **Platform Reader** | **Agent-Reach** (Local Virtualenv) | Custom Playwright scrapers | Standardized multi-platform reader for YouTube subtitles, social channels, and public web without extra code bloat. |
| **Typography System** | **Noto Nastaliq Urdu + Noto Naskh Arabic** | Jameel Noori / Nastaleeq TTF | Open-source Google Fonts with high unicode coverage, web-font optimization (WOFF2), clean cross-device font rendering. |
| **Testing Harness** | **Pytest + pytest-asyncio + Respx** | Unittest / Mock | Async-first test runner with deterministic HTTP/AI mocking via `respx`. |

---

## 2. In-Depth Architectural Evaluation & Trade-offs

### A. Frontend Architecture: Why Jinja2 + HTMX + Tailwind CSS Beats Next.js
A frequent mistake in modern web architecture is reflexively deploying a heavy React/Next.js single-page application (SPA) with a separate backend API for a digital publication.

**Trade-off Analysis**:
1. **Operational Complexity**: Next.js requires maintaining two running server processes (Node.js runtime + Python API backend), managing cross-origin credentials, reverse proxy path routing, and dual Docker containers.
2. **Typography & Hydration Hazards**: Nastaliq and Arabic scripts suffer noticeably during client-side hydration. Font jumping, layout reflow, and BiDi (bidirectional) direction flickers degrade the reading experience.
3. **SEO & Crawlability**: A public-interest newspaper relies heavily on search engine indexing, social media OpenGraph cards, and RSS feed readers. Server-rendered Jinja2 templates deliver 100% complete HTML, metadata, and JSON-LD schema on the very first byte.
4. **Interactive Simplicity with HTMX**: For dynamic admin features (inline story reordering, live fact-check inspection, real-time status updates), HTMX provides SPA-like interactivity with plain HTML attributes (`hx-get`, `hx-swap`), writing zero lines of custom client-side JavaScript.
5. **Tailwind CSS for RTL**: Tailwind provides native logical property utilities (`ms-`, `me-`, `text-start`, `text-end`, `rtl:`, `ltr:`) allowing effortless bilingual styling.

---

### B. Database & Vector Storage: Why PostgreSQL + `pgvector` Beats External Vector DBs
News clustering requires semantic vector embeddings to group articles from different publications describing the same real-world event.

**Trade-off Analysis**:
1. **The External Vector Trap (Pinecone, Qdrant, Milvus)**: Introducing a separate vector database splits data across two systems. When an article is deleted or an edition is archived, keeping external vector indices synchronized with relational metadata requires distributed two-phase commits or error-prone webhook syncs.
2. **PostgreSQL with `pgvector`**:
   - Stores raw article text, metadata, relational joins, and 768/1536-dimensional embeddings in the same table or linked relation.
   - Enables hybrid queries: e.g., "Find articles with vector similarity > 0.82 published within the last 48 hours from tier-1 trusted sources."
   - Supports HNSW (Hierarchical Navigable Small World) indexing for millisecond-speed nearest-neighbor searches directly inside SQL.

---

### C. PDF Generation: Why WeasyPrint with HarfBuzz is Non-Negotiable
Rendering Urdu text to PDF is notoriously difficult. Unlike Latin text, Urdu is a cursive, context-sensitive script where characters change shape depending on preceding and succeeding letters. In the **Nastaliq** style, text is rendered in cascading sloping baselines with intricate vertical ligatures.

**Trade-off Analysis**:
1. **The Failure of Standard PDF Engines (ReportLab, wkhtmltopdf, FPDF)**: Standard tools lack modern OpenType complex text shaping. They render Arabic/Urdu letters detached, reversed, or broken into disjointed glyphs.
2. **WeasyPrint with Pango and HarfBuzz**:
   - Uses the HarfBuzz shaping engine—the same state-of-the-art text shaping engine used in Chrome and Firefox.
   - Natively understands CSS Paged Media standards (`@page`, `@top-center`, `marks: crop cross`, page breaks, page counters).
   - Generates vector-crisp, searchable, printable PDF editions with authentic Nastaliq headlines and Naskh body text.

---

### D. News Extraction: Trafilatura vs. Generic Scrapers
Raw HTML from news websites contains banners, cookie popups, newsletter signup forms, related article widgets, and navigation links.

- **Trafilatura** is purpose-built by academic NLP researchers specifically to strip boilerplates, extract verified publication dates, preserve paragraph hierarchies, and isolate pure journalistic text.
- Combined with `feedparser` for structured RSS ingestion, it forms a rock-solid, low-bandwidth collection pipeline.

---

## 3. Dependency Manifest & Ecosystem Blueprint

### Core Python Packages (`pyproject.toml`)
```toml
[project]
name = "ranjish-e-hind"
version = "1.0.0"
description = "Autonomous Urdu Digital Newspaper Platform"
readme = "README.md"
requires-python = ">=3.12"
dependencies = [
    # Web & API
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.32.0",
    "jinja2>=3.1.4",
    "python-multipart>=0.0.12",
    "itsdangerous>=2.2.0",
    
    # Database & Storage
    "sqlalchemy[asyncio]>=2.0.36",
    "asyncpg>=0.30.0",
    "alembic>=1.14.0",
    "pgvector>=0.3.6",
    "redis>=5.2.0",
    "arq>=0.26.1",
    
    # News Ingestion & Web Scraping
    "feedparser>=6.0.11",
    "trafilatura>=1.12.0",
    "httpx[http2]>=0.27.2",
    "beautifulsoup4>=4.12.3",
    "lxml>=5.3.0",
    "simhash>=2.1.2",
    
    # Typography & PDF Generation
    "weasyprint>=63.0",
    "fonttools>=4.55.0",
    
    # AI SDKs & Structured Validation
    "pydantic>=2.10.0",
    "pydantic-settings>=2.6.0",
    "google-genai>=0.1.1",
    "anthropic>=0.39.0",
    "openai>=1.55.0",
    "tiktoken>=0.8.0",
    
    # Scheduling & Timezones
    "apscheduler>=3.10.4",
    "pytz>=2024.2",
    
    # Security & Utilities
    "argon2-cffi>=23.1.0",
    "pyjwt[crypto]>=2.10.0",
    "email-validator>=2.2.0",
    "loguru>=0.7.2",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.3.0",
    "pytest-asyncio>=0.24.0",
    "respx>=0.22.0",
    "ruff>=0.8.0",
    "mypy>=1.13.0",
    "types-pytz>=2024.2",
]
```
