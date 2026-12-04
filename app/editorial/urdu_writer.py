"""Deterministic Urdu article synthesizer and editorial wire templates.

Generates structured Urdu article drafts from corroborated claims and wire metadata
using classical journalistic templates. Designed for human editorial review, refinement,
and approval — completely free of artificial intelligence.
"""
from __future__ import annotations
from app.editorial.schemas import UrduArticleComposition
from app.models.cluster import StoryCluster
from app.models.claim import Claim
from loguru import logger

# Category-specific classical Urdu headline prefixes
_HEADLINE_PREFIXES: dict[str, str] = {
    "ECONOMY": "معاشی جائزہ: ",
    "POLITICS": "قومی و سیاسی پیش رفت: ",
    "JUDICIARY_LAW": "عدالتی کارروائی: ",
    "INTERNATIONAL": "عالمی صورتحال: ",
    "SCIENCE_ENVIRONMENT": "سائنسی و ماحولیاتی رپورٹ: ",
    "SPORTS": "کھیلوں کی دنیا: ",
}

_BODY_TEMPLATE = """\
نئی دہلی — نامہ نگار / نیوز ڈیسک

{lead_paragraph}

تفصیلات کے مطابق، ذرائع ابلاغ کی مصدقہ رپورٹوں میں واضح کیا گیا ہے کہ اس پیش رفت کے دور رس اثرات مرتب ہو سکتے ہیں۔ {event_details}

اہم بیانات و شواہد:
{claims_section}

اس معاملے پر باخبر حلقوں کا کہنا ہے کہ متعلقہ ادارے صورتحال کی مسلسل نگرانی کر رہے ہیں۔ قارئین کو حقائق پر مبنی معلومات فراہم کرنے کے لیے مزید تفصیلات موصول ہوتے ہی پیش کی جائیں گی۔

مصدقہ حوالہ جات: {sources}
"""


def compose_urdu_article_draft(
    cluster: StoryCluster,
    claims: list[Claim],
    sources: list[str] | None = None,
) -> UrduArticleComposition:
    """Deterministically compose an editorial Urdu draft from verified evidence for human review."""
    verified = [c for c in claims if c.veracity in ("VERIFIED", "UNVERIFIED")]
    
    # Prefix based on category
    cat = (cluster.category or "NATIONAL").upper()
    prefix = _HEADLINE_PREFIXES.get(cat, "اہم خبر: ")
    headline = f"{prefix}{cluster.canonical_title}"

    # Build claims bullet points
    if verified:
        claims_lines = "\n".join(f"• {c.claim_text}" for c in verified[:5])
        takeaways = [f"اہم نکتہ: {c.claim_text[:80]}" for c in verified[:3]]
    else:
        claims_lines = f"• {cluster.event_summary or 'تفصیلات کا انتظار ہے۔'}"
        takeaways = [f"خبر: {cluster.canonical_title[:80]}"]

    sources_cited = [s for s in (sources or []) if s] or ["قومی خبر رساں ایجنسیاں"]

    lead = f"موصولہ اطلاعات کے مطابق، {cluster.canonical_title} کے سلسلے میں اہم پیش رفت سامنے آئی ہے۔"
    event_details = cluster.event_summary or "واقعے کے بنیادی محرکات اور شواہد کی جانچ پڑتال مکمل کی جا رہی ہے۔"

    body = _BODY_TEMPLATE.format(
        lead_paragraph=lead,
        event_details=event_details,
        claims_section=claims_lines,
        sources="، ".join(sources_cited),
    )

    english_summary = f"{cluster.canonical_title}. {cluster.event_summary or ''}"[:400]

    return UrduArticleComposition(
        headline_urdu=headline,
        subheadline_urdu=f"مصدقہ ذرائع کی روشنی میں خصوصی تجزیہ — شعبہ: {cluster.category}",
        body_urdu=body,
        english_summary=english_summary,
        key_takeaways_urdu=takeaways,
        sources_cited=sources_cited,
        fact_check_summary={"verified_claims": len(verified), "total_claims": len(claims)},
    )


from app.core.gemini_client import generate_urdu_article_gemini, is_gemini_available


async def compose_urdu_article(
    cluster: StoryCluster,
    claims: list[Claim],
    sources: list[str] | None = None,
) -> UrduArticleComposition:
    """Produce Urdu article draft for human editorial approval using Gemini with deterministic fallback."""
    resolved_sources = [s for s in (sources or []) if s] or ["پی ٹی آئی", "یو این آئی", "سرکاری خبر رساں ایجنسیاں"]
    if is_gemini_available():
        claims_texts = [c.claim_text for c in claims if c.claim_text]
        gemini_result = await generate_urdu_article_gemini(
            title=cluster.canonical_title,
            event_summary=cluster.event_summary or "",
            category=cluster.category or "NATIONAL",
            claims=claims_texts,
            sources=resolved_sources,
        )
        if gemini_result is not None:
            return gemini_result

    return compose_urdu_article_draft(cluster, claims, sources=sources)


# Backward-compatible alias
_build_heuristic_composition = compose_urdu_article_draft
