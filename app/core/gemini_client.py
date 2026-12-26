"""Google Gemini client integration for Ranjish-e-Hind.

Provides journalistic Urdu article composition, weekly Edariya synthesis,
and adversarial editorial auditing powered by Gemini, with graceful fallback
to deterministic heuristics when API key is missing or unavailable.
"""
from __future__ import annotations
import asyncio
import json
import time
from collections import deque
from typing import TYPE_CHECKING, Optional
from pydantic import BaseModel, Field
from app.core.config import settings
from app.editorial.schemas import UrduArticleComposition, EdariyaComposition, GoldfishAuditResult
from loguru import logger

if TYPE_CHECKING:
    from google import genai  # imported on first use: it slows every cold start and readers never need it

_client: Optional[genai.Client] = None


def get_gemini_client() -> Optional[genai.Client]:
    """Retrieve or initialize the Gemini client if API key is present."""
    global _client
    if not settings.GEMINI_API_KEY:
        return None
    if _client is None:
        try:
            from google import genai
            _client = genai.Client(api_key=settings.GEMINI_API_KEY)
        except Exception as e:
            logger.error(f"Failed to initialize Google GenAI client: {e}")
            return None
    return _client


def is_gemini_available() -> bool:
    """Check if Gemini client is configured and ready."""
    return bool(settings.GEMINI_API_KEY)


GEMINI_TIMEOUT = 30.0  # an Urdu article takes ~12 s; the old 15 s limit timed out under load
GEMINI_ATTEMPTS = 3
_request_times: deque[float] = deque()


async def _acquire_rate_slot() -> None:
    """Stay under the key's requests-per-minute quota (free tier: 15) instead of failing with 429s."""
    while True:
        now = time.monotonic()
        while _request_times and now - _request_times[0] >= 60:
            _request_times.popleft()
        if len(_request_times) < max(settings.GEMINI_REQUESTS_PER_MINUTE, 1):
            _request_times.append(now)  # no await between check and append, so this is race-free in asyncio
            return
        await asyncio.sleep(60.1 - (now - _request_times[0]))


def _is_transient(exc: Exception) -> bool:
    from google.genai import errors as genai_errors
    if isinstance(exc, (asyncio.TimeoutError, genai_errors.ServerError)):
        return True
    return isinstance(exc, genai_errors.ClientError) and exc.code == 429


async def _generate_json(client: genai.Client, prompt: str, schema: type[BaseModel], temperature: float) -> dict:
    """Structured Gemini call that retries transient overload (503 "high demand", 429, timeouts)."""
    for attempt in range(1, GEMINI_ATTEMPTS + 1):
        await _acquire_rate_slot()
        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    client.models.generate_content,
                    model=settings.GEMINI_MODEL,
                    contents=prompt,
                    config={"response_mime_type": "application/json", "response_schema": schema, "temperature": temperature},
                ),
                timeout=GEMINI_TIMEOUT,
            )
            return json.loads(response.text)
        except Exception as exc:
            if attempt == GEMINI_ATTEMPTS or not _is_transient(exc):
                raise
            logger.info(f"Gemini transient error ({type(exc).__name__}), retry {attempt}/{GEMINI_ATTEMPTS - 1}")
            await asyncio.sleep(2 * attempt)


class _GeminiUrduArticleResponse(BaseModel):
    headline_urdu: str = Field(description="Authentic Nastaliq-style Urdu headline")
    subheadline_urdu: str = Field(description="Explanatory subheadline in Urdu")
    body_urdu: str = Field(description="Classical Naskh-style journalistic article body in Urdu (300-600 words)")
    english_summary: str = Field(description="Concise English summary for record and transparency", max_length=500)
    key_takeaways_urdu: list[str] = Field(description="3 to 5 key bullet points in Urdu")
    sources_cited: list[str] = Field(description="Names of cited news agencies or accredited sources")


async def generate_urdu_article_gemini(
    title: str,
    event_summary: str,
    category: str,
    claims: list[str],
    sources: list[str],
) -> Optional[UrduArticleComposition]:
    """Compose a professional Urdu news article adhering to classical journalism standards."""
    client = get_gemini_client()
    if not client:
        return None

    claims_text = "\n".join(f"- {c}" for c in claims) if claims else "No specific sub-claims provided."
    sources_text = ", ".join(sources) if sources else "Accredited news sources"

    prompt = f"""You are the Chief Urdu Editor of 'Ranjish-e-Hind', an esteemed, high-integrity Urdu newspaper.
Compose a formal, authoritative, and factually rigorous Urdu news article based strictly on the verified facts below.

CRITICAL EDITORIAL GUIDELINES:
1. Preserve absolute factual fidelity. Never invent sources, numbers, quotes, or casualties.
2. Headlines must be elegant, impactful, and written for Nastaliq display without sensationalism.
3. The body text must be in polished, journalistic Urdu (suitable for Naskh rendering), structured with an informative dateline/lead paragraph, context, and official statements.
4. Distinguish clearly between confirmed facts, official claims, and pending inquiries.

STORY DETAILS:
- Section Category: {category}
- English Wire Title: {title}
- Background Summary: {event_summary}
- Corroborated Evidence / Claims:
{claims_text}
- Accredited Sources: {sources_text}
"""

    try:
        data = await _generate_json(client, prompt, _GeminiUrduArticleResponse, 0.2)
        return UrduArticleComposition(
            headline_urdu=data["headline_urdu"],
            subheadline_urdu=data.get("subheadline_urdu"),
            body_urdu=data["body_urdu"],
            english_summary=data["english_summary"][:500],
            key_takeaways_urdu=data.get("key_takeaways_urdu", []),
            sources_cited=data.get("sources_cited", sources) or sources,
            fact_check_summary={"provider": "gemini", "model": settings.GEMINI_MODEL},
        )
    except Exception as e:
        logger.warning(f"Gemini Urdu article composition failed ({e}), falling back to deterministic template.")
        return None


class _GeminiEdariyaResponse(BaseModel):
    title_urdu: str = Field(description="Formal title of the weekly editorial column in Urdu")
    body_urdu: str = Field(description="Thoughtful, comprehensive editorial column in Urdu analyzing the weekly stories (400-700 words)")
    english_summary: str = Field(description="Summary of the editorial column in English")


async def generate_edariya_gemini(
    edition_number: int,
    stories_summary: list[dict],
) -> Optional[EdariyaComposition]:
    """Synthesize the weekly editorial column (Edariya) analyzing the 15 selected stories."""
    client = get_gemini_client()
    if not client:
        return None

    digest = "\n".join(
        f"{i+1}. [{s.get('category', 'NATIONAL')}] {s.get('headline_urdu', '')} — {s.get('english_summary', '')}"
        for i, s in enumerate(stories_summary[:15])
    )

    prompt = f"""You are the Senior Editor-in-Chief of 'Ranjish-e-Hind'.
Write the weekly editorial column ('اداریہ') for Edition #{edition_number}.

The editorial must:
1. Provide a dignified, statesmanlike perspective on public-interest developments.
2. Weave together the key themes of national importance, economic trajectory, and constitutional integrity.
3. Be written in elegant, high-register Urdu prose suitable for a legacy broadsheet.
4. Offer constructive analysis without partisanship or rhetoric.

WEEKLY STORIES OVERVIEW:
{digest}
"""

    try:
        data = await _generate_json(client, prompt, _GeminiEdariyaResponse, 0.3)
        return EdariyaComposition(
            title_urdu=data["title_urdu"],
            body_urdu=data["body_urdu"],
            english_summary=data["english_summary"],
        )
    except Exception as e:
        logger.warning(f"Gemini Edariya generation failed ({e}), falling back to deterministic template.")
        return None


class _GeminiAuditResponse(BaseModel):
    article_passed: bool = Field(description="Whether the article passes all factual and editorial integrity checks")
    issues_found: list[str] = Field(description="List of specific flaws, unsupported claims, or sensitivity flags detected")
    corrected_body_urdu: Optional[str] = Field(description="Corrected Urdu body text if minor edits resolve the issues")
    confidence: float = Field(ge=0.0, le=1.0, description="Audit confidence score")


async def audit_article_gemini(
    cluster_id: str,
    headline_urdu: str,
    body_urdu: str,
    claims: list[str],
) -> Optional[GoldfishAuditResult]:
    """Adversarial editorial review of Urdu article against verified claims."""
    client = get_gemini_client()
    if not client:
        return None

    claims_text = "\n".join(f"- {c}" for c in claims) if claims else "None"

    prompt = f"""You are an adversarial fact-checker and editorial copy-auditor for 'Ranjish-e-Hind'.
Your task is to scrutinize the draft Urdu article against the verified factual evidence.

AUDIT CRITERIA:
1. Flag any numbers, dates, or casualty statistics in the Urdu text that are NOT substantiated by the claims list.
2. Flag any speculative accusations or unverified criminal allegations.
3. Check for sub-judice matters (active court proceedings) or defamation hazards.
4. Pass the article only if all assertions are backed by evidence.

VERIFIED CLAIMS:
{claims_text}

ARTICLE DRAFT:
Headline: {headline_urdu}
Body: {body_urdu}
"""

    try:
        data = await _generate_json(client, prompt, _GeminiAuditResponse, 0.0)
        return GoldfishAuditResult(
            cluster_id=cluster_id,
            article_passed=data["article_passed"],
            issues_found=data.get("issues_found", []),
            corrected_body_urdu=data.get("corrected_body_urdu"),
            confidence=data.get("confidence", 0.95),
        )
    except Exception as e:
        logger.warning(f"Gemini audit failed ({e}), falling back to deterministic heuristics.")
        return None
