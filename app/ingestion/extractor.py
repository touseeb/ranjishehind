from typing import Optional
from dataclasses import dataclass
from datetime import datetime
import trafilatura
from loguru import logger


@dataclass
class ExtractedContent:
    title: str
    body_text: str
    author: Optional[str] = None
    date: Optional[str] = None
    language: str = "en"


def extract_article_content(html: str, fallback_title: str = "") -> ExtractedContent:
    """Extract clean article body and metadata from raw HTML using trafilatura."""
    try:
        extracted = trafilatura.bare_extraction(
            html,
            include_comments=False,
            include_tables=True,
            include_images=False,
            include_links=False,
            output_format="python",
        )
        if extracted and extracted.get("text"):
            return ExtractedContent(
                title=extracted.get("title") or fallback_title,
                body_text=extracted.get("text") or "",
                author=extracted.get("author"),
                date=extracted.get("date"),
                language=extracted.get("language") or "en",
            )
    except Exception as e:
        logger.warning(f"Trafilatura extraction failed, falling back to simple parser: {e}")

    # Fallback to direct text if trafilatura fails
    return ExtractedContent(
        title=fallback_title,
        body_text=html[:2000],
        author=None,
        date=None,
        language="en",
    )
