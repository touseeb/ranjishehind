# PROJECT_VISION.md — Ranjish-e-Hind (رنجشِ ہند)
## Autonomous Urdu Digital Newspaper Platform

---

## 1. Executive Summary & Mission Statement

**Ranjish-e-Hind (رنجشِ ہند)** is an autonomous, public-interest digital news publication that marries advanced multi-source investigative AI with the timeless dignity and literary craft of Urdu journalism.

In an era saturated with sensationalism, algorithmic rage, clickbait, and partisan propaganda, *Ranjish-e-Hind* stands as a disciplined beacon of truth. The publication operates autonomously to discover, verify, synthesize, and compose deep, nuanced journalistic reports in the Urdu language—published in an elegant, dignified digital newspaper format.

### The Core Paradox It Solves
1. **Urdu Digital Journalism Gap**: While Urdu is spoken by over 170 million people worldwide and boasts one of the richest journalistic traditions in South Asia, digital Urdu news outlets often suffer from low-quality automated translations, sensationalist tabloid layouts, slow manual aggregation, or poor typography.
2. **AI Misinformation Danger**: Traditional generative AI applications often hallucinate, invent sources, or echo unverified breaking news rumors. *Ranjish-e-Hind* solves this by implementing an adversarial, multi-source verification and evidence-auditing pipeline before a single Urdu sentence is composed.

---

## 2. Core Journalistic Values & Principles

### A. Public-Interest Commitment
The newspaper is dedicated to issues of governance, public health, social justice, scientific advancement, international diplomacy, environmental realities, and economic welfare. Editorial decisions are made based on impact on human lives, not page-view velocity.

### B. Uncompromising Factual Accuracy (ثبوت اور حقیقت)
- **Zero Hallucination Tolerance**: No fact, quotation, statistic, name, or timeline may appear in *Ranjish-e-Hind* unless supported by primary or corroborated secondary evidence from reputable journalistic sources.
- **Clear Demarcation**: The system strictly separates **Established Facts** (مسلّمہ حقائق), **Attributed Allegations** (الزامات / بیانات), **Official Positions** (سرکاری موقف), and **Unverified Reports** (غیر مصدقہ اطلاعات).

### C. Dignity of Discourse & Linguistic Elegance (وقار اور ادبی شائستگی)
Urdu journalism has a historic tradition of sober eloquence (*Sanjheedgi* and *Shayestagi*). The AI editorial engine rejects vulgarity, hysterical superlatives ("حیرت انگیز", "دنگ رہ گئے"), sectarian bias, and character assassination. It employs polished, contemporary formal Urdu (*Ba-muhavara aur Faseeh Urdu*).

### D. Radical Transparency & Source Provenance
Every article maintains an immutable cryptographic ledger of its source lineage:
- Originating news wires and publications.
- Extracted verifiable claims.
- Timestamp of original reporting and timestamp of verification.
- Transparent correction changelogs for any post-publication amendments.

---

## 3. Product Persona & User Experience Concept

### The Hybrid Interface Architecture
*Ranjish-e-Hind* deliberately adopts a **dual-language presentation model**:
- **Website Chrome & Interface (English)**: The navigational controls, search filters, accessibility menus, admin dashboards, category tags, and structural chrome are presented in clear, minimalist English. This makes the platform globally accessible, straightforward to navigate, and search-engine indexable.
- **Editorial Newspaper Content (Urdu / RTL)**: The headlines, sub-headlines, article bodies, editorial introductions, photo captions, and author notes are rendered purely in classical, beautiful Urdu with native Right-to-Left (RTL) styling.

### Typography Identity
- **Headlines, Banners & Masthead**: Rendered in **Nastaliq** (`Noto Nastaliq Urdu` / `Jameel Noori Nastaliq`) to preserve the authentic South Asian newspaper heritage.
- **Article Body Text**: Rendered in optimized, high-readability **Naskh** (`Noto Naskh Arabic` / `Arabic Newspaper`) to ensure effortless, fatigue-free long-form reading across mobile screens and desktop monitors.
- **Timestamps**: Explicitly localized to **Indian Standard Time (IST / UTC+05:30)** across all public and admin views.

---

## 4. Operating Cadence & Autonomous Lifecycle

*Ranjish-e-Hind* follows a strict temporal rhythm reflecting traditional print discipline combined with modern breaking-news agility:

```mermaid
journey
    title Weekly Lifecycle of Ranjish-e-Hind
    section Monday to Saturday (News Ingestion & Research)
      Continuous Ingestion : 5: Discover RSS & APIs
      Deduplication & Clustering : 4: Group multi-source stories
      Fact-Checking & Claim Matrix : 5: Cross-examine evidence
      Drafting & Urdu Composition : 4: Prepare candidate articles
      Breaking News (If Priority 1) : 5: Instant peer-review & publish
    section Saturday Night (Edition Compilation)
      Story Scoring & Selection : 5: Rank top 15 stories by national/global impact
      Weekly Editorial Synthesis : 4: Compose Urdu Edariya (اداریہ)
      Edition Layout & PDF Build : 5: Render print-ready PDF edition
    section Sunday 5:00 AM IST (Automated Publication)
      Edition Release : 5: Public front page update
      Subscriber Dispatch : 4: Automated Email & WhatsApp delivery
      Permanent Archival : 5: Freeze edition in searchable vault
```

1. **Monday to Saturday (Continuous Discovery & Curation)**:
   - System monitors trusted feeds, wire services, and accredited media 24/7.
   - Raw stories are deduplicated, clustered into unified events, and subjected to deep research and fact-extraction.
   - High-importance breaking news stories that clear strict verification gates can be published as standalone breaking bulletins.

2. **Saturday Night 23:00 IST to Sunday 04:30 IST (Edition Assembly)**:
   - The Editorial Selection Engine ranks all candidate clusters from the preceding week.
   - The **15 Most Significant Stories** are selected, ensuring broad thematic distribution (National, International, Economy, Judiciary/Law, Society/Culture, Science).
   - The AI Editorial Engine crafts the front-page **Urdu Editorial Column (اداریہ)** synthesizing the defining themes of the week.
   - The edition PDF is automatically compiled and typeset with vector fonts.

3. **Sunday 05:00 AM IST (Automated Release)**:
   - The new Sunday Weekly Edition is published to the live portal.
   - Subscribers receive their weekly digital digest via email and WhatsApp alerts.
   - The edition is permanently frozen into the searchable digital archive.

---

## 5. Stakeholder & Target Audience Ecosystem

1. **Urdu Readers & South Asian Diaspora**: Discerning readers seeking serious, unbiased journalism in Urdu without having to navigate clickbait portals.
2. **Students & Researchers of Urdu Media**: Academics, civil service aspirants, and historians looking for credible documentation of national and world events in Urdu.
3. **Newsroom Administrators & Editors**: Human journalists and administrators who oversee the platform, inspect verification matrices, and retain veto power over automated decisions via the Admin Dashboard.
4. **General Readers Seeking Print Nostalgia**: Readers who value the curated 15-story limitation of a weekly Sunday newspaper over the infinite doomscrolling of modern social feeds.

---

## 6. Long-Term Roadmap & Sustainability

- **Phase 1 (Autonomous Core)**: Achieve 100% reliable, zero-touch news gathering, verification, Urdu drafting, and Sunday edition publishing.
- **Phase 2 (Reader Deepening)**: Expand subscriber reach via opt-in WhatsApp and email digests, reading lists, and rich PDF downloads.
- **Phase 3 (Editorial Governance)**: Introduce community oversight boards, reader fact-check appeals, and transparent editorial scorecards.
- **Phase 4 (Ethical Monetization)**: Introduce non-invasive, privacy-preserving sponsorships and print-on-demand high-resolution physical newspaper editions without third-party tracking scripts.
