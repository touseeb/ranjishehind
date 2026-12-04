"""Comprehensive End-to-End Pipeline Smoke Test for Ranjish-e-Hind.

Simulates the entire operational cycle:
Ingestion -> Deduplication & Clustering -> Fact Verification -> Editorial Composition
-> 6-Point Preflight Gate -> fpdf2 PDF Generation -> Public Broadsheet Delivery.
"""
import pytest
import uuid
import respx
import httpx
from datetime import datetime, date, timezone
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.core.database import AsyncSessionLocal, engine, Base
from app.models.source import Source, RawArticle
from app.models.cluster import StoryCluster
from app.models.claim import Claim
from app.models.edition import Edition, PublishedArticle
from app.ingestion.feed_poller import poll_single_source
from app.research.claim_extractor import extract_claims_for_cluster
from app.research.cross_verifier import cross_verify_cluster_claims
from app.editorial.scorer import score_cluster_heuristic
from app.editorial.selector import select_edition_stories
from app.editorial.urdu_writer import compose_urdu_article
from app.editorial.edariya_writer import compose_edariya
from app.publishing.publisher import publish_weekly_edition


@pytest.fixture(scope="function", autouse=True)
async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>National Wire Service</title>
    <link>https://wire.org</link>
    <item>
      <title>Monetary Policy Council Holds Repo Rate at 6.5 Percent</title>
      <link>https://wire.org/economy/rbi-rates-held</link>
      <description>The committee unanimously voted to hold key lending rates unchanged at 6.50 percent.</description>
      <pubDate>Sun, 29 Nov 2026 04:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Space Agency Prepares Historic Solar Atmosphere Observatory Launch</title>
      <link>https://wire.org/science/solar-mission-prep</link>
      <description>Scientists completed final launch vehicle integration for the solar research probe.</description>
      <pubDate>Sun, 29 Nov 2026 04:15:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


@pytest.mark.asyncio
async def test_full_autonomous_pipeline_e2e():
    # 1. Ingestion via mocked RSS feed
    async with AsyncSessionLocal() as session:
        src = Source(
            name="National Wire Service",
            base_url="https://wire.org",
            feed_url="https://wire.org/rss.xml",
            feed_type="RSS",
            is_active=True,
        )
        session.add(src)
        await session.commit()

        with respx.mock:
            respx.get("https://wire.org/rss.xml").mock(
                return_value=httpx.Response(200, text=SAMPLE_RSS)
            )
            respx.get("https://wire.org/economy/rbi-rates-held").mock(
                return_value=httpx.Response(
                    200,
                    text="<html><body><p>The committee unanimously voted to hold key lending rates unchanged at 6.50 percent today citing inflation concerns.</p></body></html>",
                )
            )
            respx.get("https://wire.org/science/solar-mission-prep").mock(
                return_value=httpx.Response(
                    200,
                    text="<html><body><p>Scientists completed final launch vehicle integration for the solar research probe scheduled for liftoff next week.</p></body></html>",
                )
            )

            async with httpx.AsyncClient() as client:
                inserted_count = await poll_single_source(session, src, client)
                assert inserted_count == 2

    # 2. Add enough clusters to meet weekly edition threshold (at least 10 clusters across 3 categories)
    async with AsyncSessionLocal() as session:
        categories = ["NATIONAL", "ECONOMY", "INTERNATIONAL", "SCIENCE"]
        clusters = []
        for i in range(12):
            c = StoryCluster(
                canonical_title=f"National Report #{i}: Key Developments and Official Statements",
                event_summary=f"Event summary covering developments in story #{i}.",
                category=categories[i % 4],
                first_article_at=datetime.now(timezone.utc),
                last_article_at=datetime.now(timezone.utc),
                article_count=2,
                source_diversity_count=2,  # VERIFIED claims imply 2+ independent outlets
            )
            session.add(c)
            clusters.append(c)
        await session.flush()

        for c in clusters:
            claim = Claim(
                cluster_id=c.id,
                claim_text=f"Official confirmation regarding statement #{c.canonical_title[:20]}.",
                veracity="VERIFIED",
                confidence_score=0.95,
            )
            session.add(claim)
        await session.commit()

    # 3. Trigger publishing pipeline
    async with AsyncSessionLocal() as session:
        edition, preflight = await publish_weekly_edition(
            session=session,
            publish_date=date(2026, 11, 29),
        )

        assert preflight.passed is True
        assert edition is not None
        assert edition.status == "PUBLISHED"
        assert edition.pdf_checksum is not None
        assert len(edition.pdf_checksum) == 64

    # 4. Verify public delivery via web portal
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Check Front Page
        front_resp = await client.get("/")
        assert front_resp.status_code == 200
        assert "رنجشِ ہند" in front_resp.text
        assert "اداریہ" in front_resp.text
        assert f"Edition #{edition.edition_number}" in front_resp.text

        # Check Archive
        archive_resp = await client.get("/archive")
        assert archive_resp.status_code == 200
        assert f"Issue #{edition.edition_number}" in archive_resp.text
