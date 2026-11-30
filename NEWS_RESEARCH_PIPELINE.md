# NEWS_RESEARCH_PIPELINE.md — Ranjish-e-Hind
## End-to-End News Gathering, Deduplication, Verification, and Investigation Lifecycle

---

## 1. Pipeline Overview & Flow Architecture

```mermaid
flowchart TD
    A["Scheduled Poller (Every 30m)"] --> B["Fetch Feeds & Ingest Articles"]
    B --> C["HTML Clean & Extract (Trafilatura)"]
    C --> D["Compute 64-bit SimHash & Embedding"]
    D --> E{"Duplicate Check\nSimHash Hamming < 4?"}
    E -- Yes --> F["Discard Duplicate / Link Reference"]
    E -- No --> G{"Cluster Search\nCosine Sim > 0.82?"}
    G -- Match Found --> H["Attach to Existing Story Cluster"]
    G -- No Match --> I["Create New Story Cluster"]
    H & I --> J["Atomic Claim & Entity Extraction"]
    J --> K["Adversarial Multi-Source Verification"]
    K --> L["Algorithmic Story Scoring (0 - 100)"]
    L --> M{"Breaking News?\nScore > 85 & Verified"}
    M -- Yes --> N["Fast-Track Breaking News Pipeline"]
    M -- No --> O["Weekly Candidate Pool (Sunday Edition)"]
```

---

## 2. Ingestion & Pre-Processing (Phase 1)

### A. Source Tiering & Whitelist Management
The system only accepts feeds from pre-configured, editorially approved sources categorized into four reliability tiers:
1. **Tier 1 (Primary Wire Services)**: Press Trust of India (PTI), Reuters, Associated Press (AP), Agence France-Presse (AFP), United News of India (UNI). (Trust Weight: 1.50)
2. **Tier 2 (Established National Dailies)**: The Hindu, Indian Express, BBC News, Dawn, The Guardian. (Trust Weight: 1.20)
3. **Tier 3 (Accredited Regional / Specialized Press)**: LiveLaw, Bar and Bench, Down to Earth, The Wire, Scroll, The Print. (Trust Weight: 1.00)
4. **Tier 4 (Official Government & Institutional Gazettes)**: PIB India, Supreme Court of India judgments, UN News, WHO bulletins. (Trust Weight: 1.40 for official records).

### B. Cleaning & Normalization
1. **Body Isolation**: `trafilatura.extract(html_content, include_comments=False, include_tables=True, output_format="txt")` extracts clean prose.
2. **Date Extraction**: Sources often report multiple dates (e.g. initial posting vs. minor edit). The pipeline normalizes all dates into Indian Standard Time (IST).
3. **URL Canonicalization**: Strips tracking parameters (`utm_source`, `utm_medium`, `fbclid`, `ref_src`).

---

## 3. Deduplication & Semantic Event Clustering (Phase 2)

News events are reported simultaneously by dozens of outlets. Ingesting every wire report as an independent story would flood the newspaper with duplicate coverage.

### Two-Tier Deduplication Strategy:
1. **Syntactic Deduplication (SimHash 64-bit)**:
   - Computes a 64-bit SimHash over token 3-grams of the cleaned article text.
   - If the Hamming distance between an incoming article and an article in the last 72 hours is **$\le 3$**, it is flagged as an exact or near-exact wire syndication (e.g., PTI syndicated across 10 regional outlets). The copy is linked to the existing raw record without triggering redundant AI passes.
2. **Semantic Clustering (`pgvector` Cosine Similarity)**:
   - For articles with distinct phrasing describing the same real-world event (e.g., The Hindu vs. Reuters report on an RBI policy change), an embedding vector (768 dimensions) is generated.
   - A PostgreSQL HNSW vector search checks for existing clusters within the last 5 days:
     ```sql
     SELECT id, canonical_title, 
            1 - (centroid_embedding <=> :article_vector) AS cosine_similarity
     FROM story_clusters
     WHERE last_article_at >= NOW() - INTERVAL '5 days'
       AND 1 - (centroid_embedding <=> :article_vector) > 0.82
     ORDER BY cosine_similarity DESC
     LIMIT 1;
     ```
   - If a cluster matches ($> 0.82$), the article is attached to the existing cluster, updating its `centroid_embedding` and incrementing `source_diversity_count`. If no match occurs, a new `story_cluster` is initialized.

---

## 4. Fact Extraction & Atomic Claim Decomposition (Phase 3)

When a cluster accumulates 2 or more articles (or exceeds 4 hours from first sighting), the research engine decomposes the reporting into **Atomic Claims**:

### What is an Atomic Claim?
An atomic claim is a singular, testable proposition stripped of rhetorical flourish.
- *Raw Text*: "The finance minister angrily rejected opposition criticism while announcing an unprecedented 50 basis point repo rate cut."
- *Atomic Claims Extracted*:
  1. `[C1]` Factual: The central monetary authority reduced the repo rate by 50 basis points.
  2. `[C2]` Statement/Allegation: The opposition criticized the monetary policy decisions.
  3. `[C3]` Statement/Allegation: The finance minister publicly rejected the opposition's criticisms.

Each claim records its originating sources, quotes, timestamps, and named entities (Government bodies, individuals, statutes, figures).

---

## 5. Adversarial Multi-Source Cross-Verification (Phase 4)

The pipeline refuses to take any single media report at face value. Claims are cross-examined across the cluster's accumulated sources:

```mermaid
flowchart LR
    Claim["Atomic Claim"] --> Check{"Corroboration Matrix"}
    Check -- "Supported by >= 2 independent Tier-1/2 sources" --> Verified["VERIFIED\n(Safe for direct reporting)"]
    Check -- "Directly contradicted by another credible source" --> Disputed["DISPUTED\n(Must report both stances explicitly)"]
    Check -- "Reported by only 1 source" --> Unverified["UNVERIFIED\n(Must be explicitly attributed as single-source)"]
    Check -- "Lacks primary evidence or debunked" --> Unsupported["UNSUPPORTED\n(Omitted or identified as falsehood)"]
```

### Verification Rules:
1. **Corroboration Threshold**: A factual assertion can only be stated in the indicative voice in Urdu if it is corroborated by at least **two independent sources** OR confirmed by an official record/court decree.
2. **Single-Source Safeguard**: If a sensational claim originates from only one source, the AI must NOT state it as fact. It must preface it with an explicit attribution (e.g., *"ایک اخباری رپورٹ کے دعوے کے مطابق..."* / *"دی ہندو کی ایک رپورٹ میں دعویٰ کیا گیا ہے..."*).
3. **Contradiction Alert**: When sources disagree on casualty numbers, vote tallies, or statements, the system flags the claim as `DISPUTED` and mandates that the Urdu article present both figures with their respective attributions.

---

## 6. Sensitivity, Defamation & Misinformation Triage (Phase 5)

Before scoring or publishing, every candidate cluster is passed through automated risk filters:

| Risk Category | Trigger Criteria | Action Taken |
| :--- | :--- | :--- |
| **Active Sub-Judice / Contempt** | Involves pending judicial verdicts or bail hearings without final order | Enforces neutral legal language ("ملزم" / accused, never "مجرم" / convict). |
| **Unconfirmed Casualties** | Discrepancies in death or injury figures during breaking incidents | Enforces official hospital/district administration counts only. |
| **Communal / Hate Speech Sensitivities** | Contains allegations targeting religious or ethnic communities | Automatically quashes unverified provocations; mandates objective, secular register. |
| **Defamation Risk** | Severe personal corruption or criminal allegations against named persons | Mandates reporting of the accused party's formal response or note that response was sought. |

---

## 7. Story Importance & Selection Algorithm (Phase 6)

Every verified cluster is evaluated using an objective, multi-factor scoring formula to determine its suitability for the **Top 15 Weekly Stories**:

$$\text{Story Score} = w_1 S_{\text{national}} + w_2 S_{\text{global}} + w_3 S_{\text{impact}} + w_4 S_{\text{urgency}} + w_5 D_{\text{sources}} - P_{\text{redundancy}}$$

### Weights & Factors:
- **$S_{\text{national}}$ (Weight: 0.30)**: Direct constitutional, legislative, economic, or social relevance to India.
- **$S_{\text{global}}$ (Weight: 0.20)**: Major geopolitical developments, international treaties, global conflicts, and South Asian diplomacy.
- **$S_{\text{impact}}$ (Weight: 0.25)**: Estimated scale of people affected (e.g., nationwide inflation vs. a local mayoral dispute).
- **$S_{\text{urgency}}$ (Weight: 0.15)**: Time-sensitivity and long-term historical consequence.
- **$D_{\text{sources}}$ (Weight: 0.10)**: Source diversity score (higher weight for stories covered across divergent political spectrums).
- **$P_{\text{redundancy}}$ (Penalty: up to 0.40)**: Diversity penalty applied if 3 or more stories already cover the same broad topic (e.g., prevents selecting 6 stories about cricket or 5 stories about one election rally).

### Category Distribution Quota for the 15 Stories:
- **National Affairs & Governance**: 4 to 5 stories.
- **International Affairs & South Asia**: 3 to 4 stories.
- **Economy, Industry & Agriculture**: 2 to 3 stories.
- **Judiciary, Law & Constitution**: 2 stories.
- **Science, Health, Technology & Environment**: 2 stories.
- **Society, Arts & Education**: 1 story.
