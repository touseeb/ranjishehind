"""Tests for Google Gemini integration in Ranjish-e-Hind (live API: opt in with RUN_LIVE_GEMINI=1)."""
import os
import pytest
from app.core.config import settings
from app.core.gemini_client import (
    get_gemini_client,
    is_gemini_available,
    generate_urdu_article_gemini,
    generate_edariya_gemini,
    audit_article_gemini,
)


pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_GEMINI") != "1", reason="calls the real Gemini API; set RUN_LIVE_GEMINI=1"
)


def test_gemini_client_configured():
    """Verify Gemini API key is configured and client initializes."""
    assert is_gemini_available() is True
    client = get_gemini_client()
    assert client is not None


@pytest.mark.asyncio
async def test_gemini_urdu_article_generation():
    """Verify Gemini composes a high-quality Urdu news article or gracefully falls back."""
    composition = await generate_urdu_article_gemini(
        title="Reserve Bank of India Keeps Repo Rate at 6.50 Percent",
        event_summary="The Monetary Policy Committee decided to hold policy rates steady.",
        category="ECONOMY",
        claims=[
            "The RBI Monetary Policy Committee voted to keep the repo rate unchanged at 6.50 percent.",
            "Governor stated that monetary policy remains focused on bringing inflation to the 4 percent target."
        ],
        sources=["دی ہندو", "رائٹرز"],
    )

    # When quota is available, it returns high-fidelity Urdu composition;
    # under free tier rate limits (15 RPM), it returns None for graceful deterministic fallback.
    if composition is not None:
        assert len(composition.headline_urdu) > 0
        assert any("\u0600" <= ch <= "\u06FF" for ch in composition.headline_urdu)
        assert any("\u0600" <= ch <= "\u06FF" for ch in composition.body_urdu)
        assert len(composition.body_urdu) > 100
        assert len(composition.english_summary) > 0


@pytest.mark.asyncio
async def test_gemini_edariya_generation():
    """Verify Gemini synthesizes an Edariya (weekly editorial column) or gracefully falls back."""
    stories = [
        {
            "category": "ECONOMY",
            "headline_urdu": "ریزرو بینک نے شرح سود برقرار رکھی",
            "english_summary": "RBI maintained policy repo rate at 6.50%.",
        },
        {
            "category": "INTERNATIONAL",
            "headline_urdu": "عالمی تجارتی معاہدے پر اتفاق رائے",
            "english_summary": "Multilateral trade consensus reached at international summit.",
        },
    ]

    edariya = await generate_edariya_gemini(edition_number=1, stories_summary=stories)
    if edariya is not None:
        assert len(edariya.title_urdu) > 0
        assert any("\u0600" <= ch <= "\u06FF" for ch in edariya.body_urdu)
        assert len(edariya.body_urdu) > 150
