# Ranjish-e-Hind (رنجشِ ہند)
### Autonomous Urdu Digital Newspaper Platform

*A modern, evidence-verified digital newspaper platform that autonomously discovers news, conducts multi-source corroboration, verifies claims, synthesizes classical Urdu journalism, and publishes weekly Sunday broadsheet editions with print-ready A3 vector PDFs.*

---

## 🌟 Key Features

- **Automated News Discovery**: Ingests national and international developments via RSS/Atom feeds from verified wire services and publications.
- **Deduplication & Clustering**: 64-bit signed SimHash (3-gram shingles) deduplication and semantic event clustering.
- **Adversarial Multi-Source Verification**: Atomic claim decomposition with cross-examination across independent news sources. Strict veracity classification (`VERIFIED`, `UNVERIFIED`, `DISPUTED`, `UNSUPPORTED`) and sensitivity triage (legal, defamation, casualty checks).
- **AI Editorial Composition & Classical Urdu Prose**: Nastaliq headline composition and formal Naskh body journalism adhering to classical journalistic standards (*Ba-muhavara aur Faseeh Urdu*).
- **Zero-Hallucination Goldfish Audit**: Independent subagent adversarial review validating that every figure, quote, and entity in the Urdu text is grounded in verified evidence.
- **Weekly Sunday 05:00 AM IST Publishing Gate**: Strict 6-point preflight validation gate (story count, veracity threshold, category diversity, complete Urdu prose, Edariya, checksum).
- **Print-Ready A3 Vector PDF**: High-fidelity broadsheet styling rendered via WeasyPrint using local `Noto Nastaliq Urdu` and `Noto Naskh Arabic` typography.
- **Bilingual Reader Web Portal**: English navigation and metadata chrome with right-to-left (RTL) Urdu broadsheet front page, article view with evidence accordion, permanent archive, and transparent corrections ledger.
- **Editorial Admin Studio**: Live newsroom dashboard, source management, cluster inspector, manual publication trigger, and Argon2id session authentication.

---

## 🚀 Quickstart & Operational Commands

### 1. Environment & Setup
The project uses Python 3.12 with `.venv`:
```bash
# Activate virtual environment
source .venv/bin/activate
```

### 2. Run Database Migrations & Seeds
```bash
# Seed trusted RSS wire sources
python scripts/seed_sources.py

# Create or verify admin user
python scripts/create_admin.py --email admin@ranjish.org --password secret
```

### 3. Run the Automated Test Suite
To run all 35 tests across foundation, ingestion, research, editorial, publishing, web, admin, and end-to-end integration:
```bash
.venv/bin/pytest tests/ -v
```

### 4. Start the Application Server
```bash
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- **Public Broadsheet**: [http://localhost:8000/](http://localhost:8000/)
- **Edition Archive**: [http://localhost:8000/archive](http://localhost:8000/archive)
- **Corrections Ledger**: [http://localhost:8000/corrections](http://localhost:8000/corrections)
- **Reader Subscription**: [http://localhost:8000/subscribe](http://localhost:8000/subscribe)
- **Admin Studio**: [http://localhost:8000/admin](http://localhost:8000/admin) (Log in with `admin@ranjish.org` / `secret`)
- **Health Endpoint**: [http://localhost:8000/api/health](http://localhost:8000/api/health)

### 5. Automated Database Backups
```bash
./scripts/backup_db.sh
```

---

## 🏛️ Project Architecture

```text
app/
├── core/              # Config, Async SQLAlchemy engine, Argon2id security, AI Gateway
├── models/            # Declarative SQLAlchemy models (PostgreSQL & SQLite cross-compatible)
├── ingestion/         # Trafilatura cleaner, SimHash deduplication, Clustering, Feed poller
├── research/          # Atomic claim extractor, Adversarial cross-verifier, Sensitivity triage
├── editorial/         # Multi-factor scorer, 15-story selector, Urdu writer, Edariya, Goldfish audit
├── publishing/        # APScheduler (Sunday 5:00 AM IST), Preflight gate, WeasyPrint PDF compiler, Notifiers
└── web/               # Public broadsheet routes, Admin studio routes, Auth session handlers
```

---

## 📜 Editorial Charter & Verification Standard

1. **Evidence Grounding**: No claim, statistic, or quotation is published unless corroborated by independent sources or explicitly attributed.
2. **Classical Urdu Aesthetics**: Nastaliq headlines for dignity; legible Naskh body text for comfortable long-form reading.
3. **Public Corrections**: Any factual update or correction is permanently cataloged in the public ledger at `/corrections`.
