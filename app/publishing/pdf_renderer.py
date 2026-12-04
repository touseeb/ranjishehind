"""WeasyPrint-based PDF renderer and validator for newspaper editions.

Renders templates/pdf/edition.html with CSS Paged Media to produce a print-ready PDF.
Fonts: Noto Nastaliq Urdu (headlines), Noto Naskh Arabic (body).
"""
from __future__ import annotations
import hashlib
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


def validate_pdf_bytes(pdf_bytes: bytes) -> str:
    """Validate rendered PDF structure and return its SHA-256 hex checksum."""
    if not pdf_bytes or len(pdf_bytes) < 1000:
        raise ValueError(f"Generated PDF is empty or too small ({len(pdf_bytes) if pdf_bytes else 0} bytes).")
    if not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError("Generated output lacks valid %PDF- header.")
    if b"%%EOF" not in pdf_bytes[-1024:]:
        raise ValueError("Generated PDF is truncated (missing %%EOF trailer).")
    return hashlib.sha256(pdf_bytes).hexdigest()


def render_edition_pdf_bytes(
    edition_number: int,
    publish_date: str,
    edariya_urdu: str,
    articles: list[dict],
) -> tuple[bytes, str]:
    """Render and validate a newspaper edition as in-memory PDF bytes (serverless-safe)."""
    # Article text comes from untrusted feeds/LLM output; raw HTML would let WeasyPrint fetch or embed arbitrary URLs/files.
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True)
    template = env.get_template("pdf/edition.html")
    html_content = template.render(
        edition_number=edition_number,
        publish_date=publish_date,
        edariya_urdu=edariya_urdu,
        articles=articles,
        static_dir=str(STATIC_DIR),
    )

    WeasyprintHTML, _ = _get_weasyprint()
    pdf_bytes = WeasyprintHTML(string=html_content, base_url=str(STATIC_DIR)).write_pdf()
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
