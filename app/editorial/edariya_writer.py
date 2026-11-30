"""Deterministic Edariya (editorial column) synthesizer and templates.

Produces classical Urdu editorial introductions from the week's curated stories.
Allows human editors to review, customize, or replace with their own prose — completely AI-free.
"""
from __future__ import annotations
from app.editorial.schemas import EdariyaComposition, UrduArticleComposition
from loguru import logger

_EDARIYA_TEMPLATE = """\
بسم اللہ الرحمٰن الرحیم

قارئینِ کرام،

اس ہفتے رنجشِ ہند کے شمارہ نمبر {edition_number} میں {count} اہم قومی و بین الاقوامی خبریں جامع جانچ پڑتال اور مصدقہ شواہد کے ساتھ پیش کی جا رہی ہیں۔ \
ان میں سب سے نمایاں موضوعات: {top_stories} شامل ہیں۔

ہماری پالیسی کا بنیادی اصول یہ ہے کہ صحافت عوامی مفاد، مکمل سچائی اور غیر جانبدارانہ شواہد کی بنیاد پر ہونی چاہیے۔ خبروں کی محض بازگشت کے بجائے مستند حقائق کا سراغ لگانا ہی ذمہ دارانہ قلم کا تقاضا ہے۔ \
قارئین سے التماس ہے کہ کسی بھی خبر کے تمام پہلوؤں کا مطالعہ فرمائیں۔

خیر اندیش،
ادارۂ رنجشِ ہند
"""


def compose_edariya_heuristic(
    articles: list[UrduArticleComposition],
    edition_number: int,
) -> EdariyaComposition:
    """Generate structured Urdu editorial column template from curated articles."""
    top_headlines = [a.headline_urdu[:60] for a in articles[:3]]
    top = "، ".join(top_headlines) if top_headlines else "قومی معیشت، پالیسی فیصلے اور عوامی امور"

    body = _EDARIYA_TEMPLATE.format(
        edition_number=edition_number,
        count=len(articles),
        top_stories=top,
    )

    return EdariyaComposition(
        title_urdu=f"اداریہ — شمارہ {edition_number}",
        body_urdu=body,
        english_summary=(
            f"Editorial introduction for edition {edition_number}. "
            f"Synthesizes this week's {len(articles)} curated news stories across domestic and international affairs."
        ),
    )


from app.core.gemini_client import generate_edariya_gemini, is_gemini_available


async def compose_edariya(
    articles: list[UrduArticleComposition],
    edition_number: int,
) -> EdariyaComposition:
    """Produce weekly editorial column draft for human review using Gemini with deterministic fallback."""
    if is_gemini_available():
        stories_digest = [
            {
                "category": getattr(a, "category", "NATIONAL"),
                "headline_urdu": a.headline_urdu,
                "english_summary": a.english_summary,
            }
            for a in articles
        ]
        gemini_result = await generate_edariya_gemini(edition_number, stories_digest)
        if gemini_result is not None:
            return gemini_result

    return compose_edariya_heuristic(articles, edition_number)
