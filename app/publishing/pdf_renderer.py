"""fpdf2-based PDF renderer and validator for newspaper editions.

fpdf2 shapes Urdu with the HarfBuzz copy bundled in the uharfbuzz wheel, so it needs no
system libraries and runs on Vercel (WeasyPrint cannot: it needs the Pango system library).
Fonts: Noto Nastaliq Urdu (headlines), Noto Naskh Arabic (body), Noto Serif (Latin text).
"""
from __future__ import annotations
from datetime import date
import hashlib
from pathlib import Path
from fpdf import FPDF
from loguru import logger

STATIC_DIR = Path(__file__).parent.parent.parent / "static"
FONTS_DIR = STATIC_DIR / "fonts"
OUTPUT_DIR = Path(__file__).parent.parent.parent / "editions_pdf"

MARGIN = 15  # mm
COLUMNS = 3
GUTTER = 6  # mm
PT = 0.3528  # mm per point


def validate_pdf_bytes(pdf_bytes: bytes) -> str:
    """Validate rendered PDF structure and return its SHA-256 hex checksum."""
    if not pdf_bytes or len(pdf_bytes) < 1000:
        raise ValueError(f"Generated PDF is empty or too small ({len(pdf_bytes) if pdf_bytes else 0} bytes).")
    if not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError("Generated output lacks valid %PDF- header.")
    if b"%%EOF" not in pdf_bytes[-1024:]:
        raise ValueError("Generated PDF is truncated (missing %%EOF trailer).")
    return hashlib.sha256(pdf_bytes).hexdigest()


class _EditionPDF(FPDF):
    """A3 broadsheet: running header/footer and right-to-left newspaper columns."""

    def __init__(self, edition_number: int, publish_date: str):
        super().__init__(format="A3")
        self.edition_label = f"رنجشِ ہند — شمارہ {edition_number} — {publish_date}"
        self.col: int | None = None  # None = full-width layout
        self.col_top = 0.0
        self.set_margins(MARGIN, 20, MARGIN)
        self.set_auto_page_break(True, margin=22)
        self.add_font("nastaliq", "B", FONTS_DIR / "NotoNastaliqUrdu-Bold.ttf")
        self.add_font("naskh", "", FONTS_DIR / "NotoNaskhArabic-Regular.ttf")
        self.add_font("naskh", "B", FONTS_DIR / "NotoNaskhArabic-Bold.ttf")
        self.add_font("latin", "", FONTS_DIR / "NotoSerif-Regular.ttf")
        self.set_fallback_fonts(["latin"])
        # No fixed direction: fpdf2 runs the Unicode bidi algorithm, so numbers and English stay left-to-right.
        self.set_text_shaping(use_shaping_engine=True, script="arab", language="urd")
        self.set_title(f"Ranjish-e-Hind Edition {edition_number}")

    def header(self) -> None:
        if self.page_no() > 1:
            self.set_font("naskh", "", 9)
            self.set_text_color(90)
            self.set_xy(MARGIN, 9)
            self.cell(self.w - 2 * MARGIN, 6, self.edition_label, align="C")
            self.set_draw_color(160)
            self.set_line_width(0.2)
            self.line(MARGIN, 16, self.w - MARGIN, 16)
            self.set_y(20)
        if self.col is not None:
            self.col_top = self.get_y()

    def footer(self) -> None:
        self.set_y(-14)
        self.set_x(MARGIN)
        self.set_font("naskh", "", 9)
        self.set_text_color(120)
        self.cell(self.w - 2 * MARGIN, 6, f"صفحہ {self.page_no()}", align="C")

    @property
    def accept_page_break(self) -> bool:
        # In column mode a full column continues at the top of the next one (right to left);
        # only the last column starts a new page.
        if self.col is None:
            return True
        if self.col < COLUMNS - 1:
            self._set_col(self.col + 1)
            self.set_y(self.col_top)
            return False
        self._set_col(0)
        return True

    def start_columns(self) -> None:
        self.col_top = self.get_y()
        self._set_col(0)

    def _set_col(self, col: int) -> None:
        self.col = col
        width = (self.w - 2 * MARGIN - GUTTER * (COLUMNS - 1)) / COLUMNS
        right = self.w - MARGIN - col * (width + GUTTER)
        self.set_left_margin(right - width)
        self.set_right_margin(self.w - right)
        self.set_x(right - width)

    def keep_space(self, height: float) -> None:
        """Move to the next column if less than `height` mm remain, so a headline never ends a column."""
        if self.get_y() + height > self.page_break_trigger and self.accept_page_break:
            self.add_page()

    def block(
        self,
        text: str,
        family: str,
        size: float,
        *,
        style: str = "",
        leading: float = 1.85,
        align: str = "J",
        gray: int = 17,
        after: float = 0,
    ) -> None:
        if not text or not text.strip():
            return
        self.set_font(family, style, size)
        self.set_text_color(gray)
        self.multi_cell(w=0, h=size * PT * leading, text=text.strip(), align=align, new_x="LMARGIN", new_y="NEXT")
        if after:
            self.ln(after)

    def paragraphs(self, text: str, size: float = 10.5) -> None:
        for para in (text or "").split("\n"):
            self.block(para, "naskh", size, after=1.5)

    def rule(self, gap: float = 3, width: float = 0.2, gray: int = 190) -> None:
        self.ln(gap)
        self.set_draw_color(gray)
        self.set_line_width(width)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(gap)


_URDU_MONTHS = ("جنوری", "فروری", "مارچ", "اپریل", "مئی", "جون", "جولائی", "اگست", "ستمبر", "اکتوبر", "نومبر", "دسمبر")


def urdu_date(d: date) -> str:
    return f"{d.day} {_URDU_MONTHS[d.month - 1]} {d.year}"


def _sources_line(sources) -> str:
    return "ذرائع: " + "، ".join(str(s) for s in sources) if sources else ""


def render_edition_pdf_bytes(
    edition_number: int,
    publish_date: str,
    edariya_urdu: str,
    articles: list[dict],
) -> tuple[bytes, str]:
    """Render and validate a newspaper edition as in-memory PDF bytes (serverless-safe)."""
    pdf = _EditionPDF(edition_number, publish_date)
    pdf.add_page()

    # Masthead
    pdf.set_font("nastaliq", "B", 44)
    pdf.set_text_color(0)
    pdf.cell(w=0, h=27, text="رنجشِ ہند", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.block(f"شمارہ {edition_number}   ·   {publish_date}   ·   Ranjish-e-Hind Urdu Weekly", "naskh", 10, align="C", gray=70)
    pdf.rule(gap=1.5, width=0.6, gray=20)
    pdf.rule(gap=0.4, width=0.2, gray=20)
    pdf.ln(2)

    # Lead headline spans the full width; its body opens the columns.
    lead, rest = (articles[0], articles[1:]) if articles else (None, [])
    if lead:
        pdf.block(lead.get("headline_urdu", ""), "nastaliq", 26, style="B", leading=1.9, align="R", gray=0)
        pdf.block(lead.get("date", ""), "naskh", 9, leading=1.6, align="R", gray=110)
        pdf.block(lead.get("subheadline_urdu") or "", "naskh", 13, leading=1.7, align="R", gray=60, after=1)
        pdf.rule(gap=2)

    pdf.start_columns()
    if lead:
        pdf.paragraphs(lead.get("body_urdu", ""))
        pdf.block(_sources_line(lead.get("sources_cited")), "naskh", 8, leading=1.6, align="R", gray=110)
        pdf.rule(gap=3, width=0.4, gray=60)

    if edariya_urdu and edariya_urdu.strip():
        pdf.keep_space(45)
        pdf.block("اداریہ", "nastaliq", 17, style="B", leading=1.9, align="R", gray=0)
        pdf.paragraphs(edariya_urdu, size=11)
        pdf.rule(gap=3, width=0.4, gray=60)

    for article in rest:
        pdf.keep_space(45)
        pdf.block(article.get("category", ""), "latin", 7.5, leading=1.5, align="R", gray=120)
        pdf.block(article.get("headline_urdu", ""), "nastaliq", 15, style="B", leading=1.9, align="R", gray=0)
        pdf.block(article.get("date", ""), "naskh", 8, leading=1.6, align="R", gray=110)
        pdf.block(article.get("subheadline_urdu") or "", "naskh", 10.5, leading=1.7, align="R", gray=70, after=0.5)
        pdf.paragraphs(article.get("body_urdu", ""))
        pdf.block(_sources_line(article.get("sources_cited")), "naskh", 8, leading=1.6, align="R", gray=110)
        pdf.rule(gap=3)

    pdf_bytes = bytes(pdf.output())
    checksum = validate_pdf_bytes(pdf_bytes)
    logger.info(f"PDF bytes rendered & validated: Edition {edition_number} ({len(pdf_bytes)} bytes, SHA256: {checksum[:16]}…)")
    return pdf_bytes, checksum


def render_edition_pdf(
    edition_number: int,
    publish_date: str,
    edariya_urdu: str,
    articles: list[dict],
    output_path: Path | None = None,
) -> tuple[Path, str]:
    """Render a newspaper edition to a local PDF file and return (pdf_path, sha256_checksum)."""
    pdf_bytes, checksum = render_edition_pdf_bytes(
        edition_number=edition_number,
        publish_date=publish_date,
        edariya_urdu=edariya_urdu,
        articles=articles,
    )
    if output_path is None:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / f"edition_{edition_number:04d}.pdf"
    else:
        output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_bytes(pdf_bytes)
    logger.info(f"PDF rendered: {output_path} (SHA256: {checksum[:16]}…)")
    return output_path, checksum
