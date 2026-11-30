import pytest
import respx
from httpx import Response
from sqlalchemy import select
from app.core.database import AsyncSessionLocal, engine, Base
from app.ingestion.extractor import extract_article_content
from app.ingestion.deduplicator import clean_url, compute_simhash, is_near_duplicate
from app.ingestion.clusterer import compute_text_similarity, find_or_create_cluster
from app.ingestion.feed_poller import poll_single_source
from app.models.source import Source, RawArticle
from app.models.cluster import StoryCluster


@pytest.fixture(scope="function", autouse=True)
async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


def test_clean_url():
    url_with_tracking = "https://example.com/news/story?utm_source=twitter&utm_medium=social&id=123#comments"
    cleaned = clean_url(url_with_tracking)
    assert cleaned == "https://example.com/news/story?id=123"


def test_simhash_deduplication():
    text_original = (
        "The Supreme Court of India today reserved its judgment on petitions "
        "challenging the electoral scheme after a marathon hearing of five days."
    )
    text_near_copy = (
        "The Supreme Court of India today reserved its judgment on petitions "
        "challenging the electoral scheme after a marathon hearing lasting five days."
    )
    text_different = (
        "The meteorological department has predicted heavy rainfall across the "
        "southern coastal districts over the upcoming weekend."
    )

    hash1 = compute_simhash(text_original)
    hash2 = compute_simhash(text_near_copy)
    hash3 = compute_simhash(text_different)

    assert is_near_duplicate(hash1, hash2, threshold=5) is True
    assert is_near_duplicate(hash1, hash3, threshold=5) is False


def test_article_extractor_fallback():
    raw_html = "<html><body><h1>Test Headline</h1><p>This is a paragraph of verified news text.</p></body></html>"
    extracted = extract_article_content(raw_html, fallback_title="Fallback Title")
    assert extracted.body_text != ""
    assert "paragraph of verified news" in extracted.body_text or "Test Headline" in extracted.title


@pytest.mark.asyncio
async def test_semantic_clustering():
    async with AsyncSessionLocal() as session:
        # Create a source
        src = Source(
            name="Test Wire",
            base_url="https://test.wire",
            feed_url="https://test.wire/rss",
        )
        session.add(src)
        await session.flush()

        # Create two related articles from different reports
        art1 = RawArticle(
            source_id=src.id,
            url="https://test.wire/art1",
            title="Supreme Court Constitutional Bench Reserves Judgment on Electoral Bonds",
            content_raw="The Supreme Court bench reserved verdict on electoral bonds petitions.",
            content_clean="The Supreme Court bench reserved verdict on electoral bonds petitions.",
        )
        session.add(art1)
        await session.flush()

        cluster1, is_new1 = await find_or_create_cluster(session, art1, category="JUDICIARY_LAW")
        assert is_new1 is True
        assert cluster1.article_count == 1

        art2 = RawArticle(
            source_id=src.id,
            url="https://test.wire/art2",
            title="Electoral Bonds Case: Supreme Court Bench Reserves Verdict",
            content_raw="Hearing concluded in electoral bonds case before the Supreme Court bench.",
            content_clean="Hearing concluded in electoral bonds case before the Supreme Court bench.",
        )
        session.add(art2)
        await session.flush()

        cluster2, is_new2 = await find_or_create_cluster(session, art2, category="JUDICIARY_LAW")
        # Should link to the same cluster because titles share significant words
        assert is_new2 is False
        assert cluster2.id == cluster1.id
        assert cluster2.article_count == 2
        await session.commit()


@pytest.mark.asyncio
async def test_mocked_feed_polling():
    sample_rss = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Test National News</title>
        <link>https://example.com</link>
        <description>Test news feed</description>
        <item>
          <title>Cabinet Approves Landmark Agricultural Infrastructure Fund</title>
          <link>https://example.com/agri-fund?utm_source=rss</link>
          <description>The union cabinet chaired by the Prime Minister has approved the scheme.</description>
          <pubDate>Sun, 29 Nov 2026 10:00:00 GMT</pubDate>
        </item>
      </channel>
    </rss>
    """

    async with AsyncSessionLocal() as session:
        src = Source(
            name="Mocked Feed",
            base_url="https://mock.com",
            feed_url="https://mock.com/rss.xml",
        )
        session.add(src)
        await session.commit()

        with respx.mock(base_url="https://mock.com") as respx_mock:
            respx_mock.get("/rss.xml").mock(return_value=Response(200, text=sample_rss))

            import httpx
            async with httpx.AsyncClient() as client:
                count = await poll_single_source(session, src, client)
                assert count == 1

        # Verify database record
        stmt = select(RawArticle).where(RawArticle.url == "https://example.com/agri-fund")
        art = (await session.execute(stmt)).scalar_one_or_none()
        assert art is not None
        assert "Cabinet Approves Landmark" in art.title
