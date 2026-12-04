from typing import Optional
from dataclasses import dataclass
from bs4 import BeautifulSoup


@dataclass
class ExtractedContent:
    title: str
    body_text: str
    author: Optional[str] = None
    date: Optional[str] = None
    language: str = "en"


def extract_article_content(html: str, fallback_title: str = "") -> ExtractedContent:
    """Plain text of a feed summary (an HTML fragment or plain text)."""
    # Feed summaries are fragments, not pages: trafilatura rejected every one (logging errors), so parse directly.
    text = BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True)
    return ExtractedContent(title=fallback_title, body_text=text[:2000])
