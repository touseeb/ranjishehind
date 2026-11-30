# EDITORIAL_AND_VERIFICATION_POLICY.md — Ranjish-e-Hind
## Journalistic Integrity, Urdu Linguistic Standards, and Verification Charters

---

## 1. Preamble & Editorial Identity

*Ranjish-e-Hind* adheres to the highest traditions of public-interest journalism, drawing inspiration from the golden era of Urdu press—characterized by intellectual sobriety, linguistic refinement (*Faseeh Urdu*), fearless pursuit of truth, and unyielding defense of democratic constitutional values.

This policy acts as the immutable constitution governing both the human editors and the autonomous AI editorial agents of *Ranjish-e-Hind*.

---

## 2. Linguistic Standards & Urdu Journalistic Register (اردو اسلوب اور شائستگی)

### A. The Linguistic Persona: "Ba-muhavara, Sanjeedah, aur Faseeh"
The newspaper rejects both clumsy literal machine translations (which produce unnatural, awkward phrasing) and tabloid colloquialisms. It writes in polished, idiomatic contemporary formal Urdu.

#### Negative Examples (To Be Completely Avoided):
- **Tabloid Sensationalism**:
  - ❌ *"سیاسی میدان میں بڑا دھماکہ، وزیر نے اڑا دیے سب کے ہوش!"* (Sensational clickbait).
  - ❌ *"حیرت انگیز انکشاف! ویڈیو دیکھ کر آپ دنگ رہ جائیں گے!"* (Low-brow YouTube title style).
- **Awkward Literal English-to-Urdu Machine Translation**:
  - ❌ *"اس نے دن کی روشنی دیکھی"* (Literal translation of "it saw the light of day" — nonsense in Urdu).
  - ❌ *"پولیس نے ایک سرد کیس پر ہاتھ ڈالا"* (Literal translation of "cold case").

#### Positive Model (The Ranjish-e-Hind Standard):
- **Sober, Authoritative & Dignified**:
  - ✅ *"مرکزی حکومت نے نئی اقتصادی پالیسی کے خدوخال کا باضابطہ اعلان کر دیا؛ معاشی ماہرین کی جانب سے ملے جلے ردِ عمل کا اظہار۔"*
  - ✅ *"سپریم کورٹ کے آئینی بینچ نے انتخابی عمل سے متعلق درخواستوں کی سماعت مکمل کرتے ہوئے فیصلہ محفوظ کر لیا۔"*
  - ✅ *"وزیرِ خزانہ نے افراطِ زر پر قابو پانے کے لیے نئی مالیاتی اصلاحات پیش کیں، جبکہ اپوزیشن نے ان اقدامات کو ناکافی قرار دیا۔"*

### B. Standard Terminology Lexicon (فرہنگِ اصطلاحات)
To preserve consistency across articles, standard political, judicial, and economic terms must adhere to standard Urdu journalistic usage:
- Supreme Court: *عدالتِ عظمیٰ*
- High Court: *عدالتِ عالیہ*
- Constitution: *آئین / دستور*
- Monetary Policy: *مالیاتی پالیسی*
- Inflation: *افراطِ زر / گرانی*
- Bilateral Relations: *دو طرفہ تعلقات*
- Ceasefire: *جنگ بندی*
- Deficit: *خسارہ*
- Accused (not convict): *ملزم (نہ کہ مجرم)*
- Sub-judice: *زیرِ سماعت*

---

## 3. Epistemic Taxonomy: Facts vs. Allegations vs. Analysis

The AI editorial engine must categorize every sentence before generating Urdu prose:

```mermaid
classDiagram
    class Statement {
        <<abstract>>
        +String text
        +String attribution
    }
    class EstablishedFact {
        +DateTime verified_time
        +List source_proofs
        +render_voice() "Indicative Past (ہوا، کیا گیا)"
    }
    class OfficialStatement {
        +String speaker
        +String designation
        +render_voice() "Attributed Speech (کا کہنا تھا کہ، دعویٰ کیا)"
    }
    class UnverifiedReport {
        +String single_source
        +render_voice() "Conditional / Attributed (ذرائع کے مطابق، رپورٹ میں کہا گیا)"
    }
    class DisputedClaim {
        +List counter_claims
        +render_voice() "Balanced Counterpoint (ایک جانب... جبکہ دوسری جانب)"
    }
    Statement <|-- EstablishedFact
    Statement <|-- OfficialStatement
    Statement <|-- UnverifiedReport
    Statement <|-- DisputedClaim
```

1. **Established Fact (مسلّمہ حقیقت)**:
   - Criteria: Documented in an official record, court ruling, gazette notification, or corroborated by multiple Tier-1 news organizations.
   - Phrasing: Direct active or passive indicative (*"سپریم کورٹ نے درخواست مسترد کر دی"*).
2. **Official Statement / Claim (سرکاری بیان / دعویٰ)**:
   - Criteria: Spoken or issued by a government representative, minister, or police spokesperson.
   - Phrasing: Must name the actor (*"وزیرِ دفاع کے بیان کے مطابق..."* / *"پولیس ترجمان نے دعویٰ کیا کہ..."*). Never presented as independent objective truth.
3. **Allegation / Counter-Claim (الزام / اختلافی موقف)**:
   - Criteria: Accusations made by political parties, advocacy groups, or individuals.
   - Phrasing: Neutral, balanced attribution (*"کانگریس نے الزام عائد کیا کہ..."*, followed immediately by the opposing party's rebuttal or an objective note that a response is awaited).
4. **Disputed Claims (متنازع فیہ امور)**:
   - Criteria: Contradictory reports on figures, chronology, or occurrences.
   - Phrasing: *"سرکاری اعداد و شمار کے مطابق ہلاکتوں کی تعداد آٹھ بتائی گئی ہے، تاہم مقامی ہسپتال کے ذرائع کے مطابق یہ تعداد بارہ تک پہنچ چکی ہے۔"*

---

## 4. Anti-Hallucination & Evidence Provenance Guarantees

The system operates under a **Strict Zero-Hallucination Covenant**:

1. **No Synthetic Quotations**:
   - The AI is strictly forbidden from fabricating, embellishing, or "improving" a person's spoken words. Direct quotes must be direct translations of real recorded statements from the source wires. If the exact quote is unavailable, it must be framed in indirect speech.
2. **No Invented Statistics**:
   - Numbers, financial figures, dates, and percentages must map 1:1 with source records. If different sources cite $1.2B and $1.5B, the discrepancy must be explicitly cited.
3. **Traceable Citations**:
   - Every published article concludes with a standardized, transparent attribution box:
     ```html
     <div class="sources-provenance-box" dir="rtl">
       <span class="font-bold">ذرائع و مآخذ:</span>
       یہ رپورٹ پریس ٹرسٹ آف انڈیا (PTI)، دی ہندو (The Hindu)، اور سرکاری اعلامیے کے متفرق شواہد کی بنیاد پر ترتیب دی گئی ہے۔
     </div>
     ```

---

## 5. Sensitivity & Ethical Boundaries (حساس موضوعات اور توازن)

1. **Communal Harmony & Social Peace**:
   - In coverage of communal tension, riots, or sensitive disputes, the platform strictly avoids inflammatory rhetoric, hate speech quotes, or unverified provocative rumors. Reports must emphasize official administrative interventions, verified casualties, and peace appeals.
2. **Judicial Sub-Judice Protocols**:
   - Ongoing court trials must never be subjected to "media trial" commentary. Suspects remain suspects (*ملزمان*), and reporting must strictly record the proceedings and counsel arguments without declaring guilt.
3. **Protection of Minors & Victims**:
   - Victims of sexual violence, juvenile offenders, and vulnerable individuals are never named, adhering strictly to Indian statutory mandates (Section 228A IPC / Section 74 POCSO).

---

## 6. Corrections, Retractions & Transparency Policy (تصحیح اور وضاحت)

Errors, when they occur, must be corrected swiftly and visibly. *Ranjish-e-Hind* does not perform "silent updates":

1. **Minor Factual Updates**:
   - An updated spelling, minor timestamp correction, or updated figure appends a standardized correction note at the bottom of the article:
     > *"وضاحت برائے تصحیح (تاریخ: 12 مارچ 2026، وقت: 11:30 صبح): اس مضمون میں پہلے عبوری وزیر کا نام غلطی سے 'الف' درج ہو گیا تھا، جسے درست کر کے 'ب' کر دیا گیا ہے۔ ادارے کو اس تسامح پر افسوس ہے۔"*
2. **Major Retractions**:
   - If a story's foundational premise is debunked, the article is preserved in the archive but stamped with a bold red banner indicating retraction, alongside a comprehensive explanatory note detailing how the verification failure occurred.
3. **Public Corrections Ledger**:
   - The website maintains a dedicated, permanently accessible `/corrections` page logging every amendment made across all editions.
