# UI_UX_SPECIFICATION.md — Ranjish-e-Hind
## Design System, Bilingual Interface, Typography Hierarchy, and Layout Blueprints

---

## 1. Design Philosophy & Aesthetic Identity

*Ranjish-e-Hind* bridges two cultural worlds:
1. **The Classic Urdu Broadsheet**: The visual dignity, gravitas, and deep typographical traditions of classical newspaper printing (mastheads, lead story framing, editorial columns, delicate column dividers).
2. **Modern Minimalist Digital Craft**: Fast loading, high legibility, calm neutral backgrounds, zero visual clutter, no flashing banner ads, and no distracting purple gradient "AI slop".

### The Bilingual Layout Architecture:
- **Outer Shell & Interface Chrome**: English (LTR). Header menus, search bars, category tags, issue dates, copyright notes, and administrative controls are presented in clean, modern English typography (`Inter`, `sans-serif`).
- **Editorial Newspaper Content**: Urdu (RTL). Article headlines, subheadings, full journalistic copy, photo captions, and the weekly editorial column are rendered in native Right-to-Left (RTL) typography with tailored font stacks.

```mermaid
flowchart TD
    subgraph Viewport["Browser Window"]
        EnglishTopBar["English Top Bar (LTR): Date in IST | Search | Archive | Subscribe | Admin"]
        BilingualMasthead["Masthead: 'رنجشِ ہند' (Nastaliq) + 'RANJISH-E-HIND' (Serif) + Edition No."]
        
        subgraph FrontPageGrid["Newspaper Broadsheet Grid (RTL for Urdu Content)"]
            EdariyaCol["Column 1 (25%)\nاداریہ (Weekly Editorial)\nRefined Naskh Body\nNastaliq Title"]
            LeadCol["Column 2 (50%)\nLead Story (اہم ترین خبر)\nLarge Nastaliq Headline\nLead Photo & Captions\nIn-Depth Naskh Prose"]
            SideCol["Column 3 (25%)\nNational & World Briefs\n(قومی و بین الاقوامی خبریں)\nCurated Story Cards"]
        end
        
        SectionGrids["Section Grids: Economy | Judiciary & Law | Science & Society (15 Stories Total)"]
        EnglishFooter["English Footer: About | Editorial Policy | Corrections Ledger | Legal | RSS Feed"]
    end

    EnglishTopBar --> BilingualMasthead
    BilingualMasthead --> FrontPageGrid
    FrontPageGrid --> SectionGrids
    SectionGrids --> EnglishFooter
```

---

## 2. Typography System & Font Stack Specifications

Urdu typography requires two distinct typeface families to balance visual tradition with digital screen ergonomics:

```css
/* Tailwind CSS Font Configurations */
@layer base {
  :root {
    /* Font Families */
    --font-nastaliq: 'Noto Nastaliq Urdu', 'Jameel Noori Nastaliq', serif;
    --font-naskh: 'Noto Naskh Arabic', 'Amiri', serif;
    --font-ui: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  }
}

/* Typography Utility Classes */
.font-masthead {
  font-family: var(--font-nastaliq);
  font-weight: 700;
  line-height: 1.8;
}

.font-urdu-headline {
  font-family: var(--font-nastaliq);
  font-weight: 600;
  line-height: 1.75;
  letter-spacing: 0;
  text-rendering: optimizeLegibility;
}

.font-urdu-body {
  font-family: var(--font-naskh);
  font-weight: 400;
  font-size: 1.15rem; /* 18px-20px for high readability */
  line-height: 2.1;
  word-spacing: 0.1em;
  text-align: justify;
}

.font-ui {
  font-family: var(--font-ui);
}
```

### Typographical Hierarchy Rules:
| Element | Font Family | Size (Desktop / Mobile) | Line Height | Text Direction | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Newspaper Masthead** | `Noto Nastaliq Urdu` | `48px` / `32px` | `1.9` | RTL | Newspaper brand identity |
| **English Masthead Sub**| `Cinzel` / `Merriweather` | `13px` / `11px` | `1.4` | LTR | Romanized title & motto |
| **Lead Story Headline** | `Noto Nastaliq Urdu` | `34px` / `26px` | `1.75` | RTL | The week's defining event |
| **Section Headlines** | `Noto Nastaliq Urdu` | `24px` / `20px` | `1.7` | RTL | Story card headlines |
| **Article Body Text** | `Noto Naskh Arabic` | `18px` / `16px` | `2.1` | RTL | Long-form reading comfort |
| **Editorial Column (اداریہ)**| `Noto Naskh Arabic` | `17px` / `15px` | `2.05`| RTL | Weekly philosophical digest |
| **Metadata & Badges** | `Inter` | `12px` / `11px` | `1.4` | LTR | IST timestamp, Category, Fact-check badge |

---

## 3. Color Palette & Thematic Tone

The color system avoids harsh high-contrast black/white while shunning garish AI neon accents:

```css
:root {
  /* Paper & Neutral Backgrounds */
  --color-paper-light: #FBF9F5;      /* Warm newsprint cream */
  --color-paper-card: #FFFFFF;       /* Pure white card surface */
  --color-paper-border: #E5DFD5;     /* Subtle warm dividing border */
  
  /* Ink & Typography */
  --color-ink-primary: #1A1A1A;      /* Deep charcoal ink (never pure #000) */
  --color-ink-secondary: #4A4A4A;    /* Sober secondary gray */
  --color-ink-muted: #737373;        /* Metadata and date gray */

  /* Journalistic Accents */
  --color-accent-maroon: #801818;    /* Traditional newspaper deep crimson */
  --color-accent-navy: #162B4D;      /* Authority & state affairs blue */
  
  /* Verification & Status Indicators */
  --color-status-verified: #1E6B37;  /* Forest green (Verified fact) */
  --color-status-disputed: #B35C00;  /* Warm amber (Disputed claim) */
  --color-status-breaking: #BA1A1A;  /* Alert crimson (Breaking dispatch) */
}
```

---

## 4. Page Wireframes & Layout Blueprints

### A. Front Page (Newspaper Broadsheet View)
```text
+--------------------------------------------------------------------------------------------------+
|  Sunday, 15 March 2026 | 05:00 AM IST    [Edition No. 42]     Search [Q]  Archive  Subscribe [EN]|
+--------------------------------------------------------------------------------------------------+
|                                                                                                  |
|                                        رنجشِ ہند                                                  |
|                                     RANJISH-E-HIND                                               |
|                    Independent Urdu Weekly Journal of Record & Public Interest                   |
|                                                                                                  |
+--------------------------------------------------------------------------------------------------+
| [ اداریہ: ہفتہ وار فکری جائزہ ] | [ اہم ترین قومی خبر: لیڈ اسٹوری ]          | [ بین الاقوامی منظرنامہ ]    |
|                                |                                           |                             |
| ہفتے کے اہم ملکی و بین الاقوامی    | عدالتِ عظمیٰ کا تاریخی فیصلہ: آئینی بینچ   | مشرقِ وسطیٰ میں جنگ بندی کی |
| واقعات پر جامع اداریاتی تبصرہ۔ | نے اہم قانونی اصلاحات کی توثیق کر دی      | نئی کوششیں؛ عالمی برادری کا  |
|                                | [ High-Res Editorial Photo & Caption ]    | محتاط ردِ عمل               |
| تحریر: ہیئتِ ادارت              |                                           |                             |
|                                | نئی دہلی (رنجشِ ہند بیورو): عدالتِ عظمیٰ   | جنیوا (عالمی خبر رساں ادارہ)|
| ملک میں جاری مالیاتی اور آئینی  | کے پانچ رکنی آئینی بینچ نے متفقہ فیصلہ    | اقوامِ متحدہ کے زیرِ اہتمام  |
| مباحث کے پس منظر میں...       | سناتے ہوئے...                             | امن مذاکرات کا نیا دور...    |
|                                |                                           |                             |
| [ مکمل اداریہ پڑھیں -> ]        | [ مکمل تفصیلی رپورٹ -> ]                  | [ مزید پڑھیں -> ]           |
+--------------------------------+-------------------------------------------+-----------------------------+
|                                    15 STORIES OF THE WEEK (CATEGORIES)                           |
+--------------------------------------------------------------------------------------------------+
| [NATIONAL - 4 Stories]    | [ECONOMY - 3 Stories]     | [SCIENCE & TECH - 2 Stories]             |
| 1. انتخابی عمل سے متعلق کیس | 5. زرعی برآمدات میں اضافہ  | 10. موسمیاتی تبدیلی کے اثرات             |
| 2. پارلیمانی اجلاس کے فیصلے | 6. افراطِ زر پر قابو      | 11. نئی سائنسی تحقیق                     |
| 3. تعلیمی بجٹ میں ترامیم   | 7. نئی صنعتی مراعات       |                                          |
| 4. ریلوے منصوبوں کی پیشرفت |                           | [JUDICIARY & LAW - 2 Stories]            |
|                            | [WORLD - 3 Stories]       | 12. قانونی کمیشن کی سفارشات              |
|                            | 8. جنوبی ایشیا کی صورتحال  | 13. ماتحت عدالتوں میں اصلاحات            |
|                            | 9. توانائی بحران پر معاہدہ | [SOCIETY & ARTS - 1 Story]               |
|                            |                           | 14. اردو ادب کے کلاسیکی ورثے کی بقا      |
|                            |                           | 15. تاریخی یادگاروں کے تحفظ کا منصوبہ    |
+--------------------------------------------------------------------------------------------------+
| Download PDF Edition [PDF Pill] | Corrections Ledger | Editorial Transparency | (C) 2026 Ranjish |
+--------------------------------------------------------------------------------------------------+
```

---

### B. Single Article View
1. **Header**: Category Pill (`NATIONAL`), Publication Timestamp in IST, Source Count Badge (`Verified across 3 sources`).
2. **Urdu Headline**: Rendered in majestic `Noto Nastaliq Urdu` (32px).
3. **Subheadline**: Contextual overview in italicized Nastaliq or bold Naskh.
4. **Reading Toolbar**: Text Size Selector (`A-` / `A+`), English Brief Toggle, Copy Link, Download Article PDF.
5. **Article Body**: Rendered in generous, comfortable `Noto Naskh Arabic` (18px, line-height 2.1).
6. **Fact-Check & Evidence Drawer (Interactive Accordion)**:
   - Click to expand: Lists every verified atomic claim, supporting news wires (PTI, Reuters, The Hindu), and official gazette URLs.
7. **Transparent Attribution Box**: Explains the research lineage and corroboration points.

---

### C. Admin Dashboard Wireframe
1. **Cluster Monitor**: Real-time table showing ingested raw articles, calculated SimHash, cluster memberships, and vector similarity scores.
2. **Verification Studio**: Visual side-by-side inspection of atomic claims against source evidence with manual override toggles (`Force Verified`, `Flag Disputed`, `Reject`).
3. **Edition Assembler**: Drag-and-drop 15-story queue for the upcoming Sunday edition, with category balance meters and instant Urdu live preview.
4. **Publishing Controls**: Manual release trigger, breaking news fast-track dispatcher, and audit log inspector.
