"""WeasyPrint-based PDF renderer for newspaper editions.

Renders templates/pdf/edition.html with CSS Paged Media to produce a print-ready PDF.
Fonts: Noto Nastaliq Urdu (headlines), Noto Naskh Arabic (body).
"""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
from jinja2 import Environment, FileSystemLoader
from loguru import logger

TEMPLATES_DIR = Path(__file__).parent.parent.parent / "templates"
STATIC_DIR = Path(__file__).parent.parent.parent / "static"
OUTPUT_DIR = Path(__file__).parent.parent.parent / "editions_pdf"


def _get_weasyprint():
    """Lazy import WeasyPrint to avoid startup errors if CSS is invalid."""
    from weasyprint import HTML as WeasyprintHTML, CSS
    return WeasyprintHTML, CSS


def render_edition_pdf(
    edition_number: int,
    publish_date: str,
    edariya_urdu: str,
    articles: list[dict],
    output_path: Path | None = None,
) -> tuple[Path, str]:
    """Render a newspaper edition to PDF.

    Args:
        edition_number: Numeric edition identifier.
        publish_date: Date string in DD/MM/YYYY IST format.
        edariya_urdu: Editorial column Urdu text.
        articles: List of dicts with keys: headline_urdu, subheadline_urdu, body_urdu,
                  english_summary, category, sources_cited.
        output_path: Optional explicit output path; defaults to editions_pdf/edition_{n}.pdf.

    Returns:
        Tuple of (pdf_path, sha256_checksum).
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = output_path or OUTPUT_DIR / f"edition_{edition_number:04d}.pdf"

    # Render HTML template
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))
    template = env.get_template("pdf/edition.html")
    html_content = template.render(
        edition_number=edition_number,
        publish_date=publish_date,
        edariya_urdu=edariya_urdu,
        articles=articles,
        static_dir=str(STATIC_DIR),
    )

    # Write to PDF via WeasyPrint
    WeasyprintHTML, _ = _get_weasyprint()
    WeasyprintHTML(string=html_content, base_url=str(STATIC_DIR)).write_pdf(str(output_path))

    # Compute checksum
    checksum = hashlib.sha256(output_path.read_bytes()).hexdigest()
    logger.info(f"PDF rendered: {output_path} (SHA256: {checksum[:16]}…)")
    return output_path, checksum
