import json
import uuid
from pathlib import Path
import pytest
import respx
from httpx import Response
from sqlalchemy import select
from app.core.database import AsyncSessionLocal, engine, Base
from app.ingestion.extractor import extract_article_content
from app.ingestion.deduplicator import clean_url, compute_simhash, is_near_duplicate
from app.ingestion.clusterer import ClusterIndex, find_or_create_cluster, story_tokens
from app.ingestion.feed_poller import poll_single_source, _outlet_tokens, _split_aggregator_title, _ROUNDUP_RE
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


# Real headlines and summaries from The Hindu, Indian Express, BBC and Google News, captured 2026-12-04.
HEADLINES = json.loads((Path(__file__).parent / "data" / "headlines_2026-12-04.json").read_text())


def _match_against_rest(title: str) -> str | None:
    query = next(h for h in HEADLINES if h["title"] == title)
    index = ClusterIndex([
        StoryCluster(id=uuid.uuid4(), canonical_title=h["title"], event_summary=h["summary"])
        for h in HEADLINES if h is not query
    ])
    match, _ = index.best_match(story_tokens(query["title"], query["summary"]))
    return match.canonical_title if match else None


@pytest.mark.parametrize("query, accepted", [
    ("Emergency at Russia's main nuclear research centre leaves five dead",
     {"Five killed in explosion at Russian nuclear centre, officials say",
      "What we know about deadly accident at Russian nuclear centre"}),
    ("India's SpiceJet to halt scheduled flights for six days amid cash crunch",
     {"SpiceJet announces \u2018temporary pause\u2019 in flight services"}),
    ("US job market shrinks as economy loses 6,000 jobs",
     {"Surprise 6,000 fall in US jobs in November ahead of Fed rate decision"}),
    ("Parliament to reconvene for winter session from December 21-30 | India News",
     {"Extended Monsoon Session prorogued, 10-day Winter Session from December 21"}),
])
def test_same_event_from_different_outlets_is_matched(query, accepted):
    assert _match_against_rest(query) in accepted


def test_state_assembly_session_is_not_merged_with_parliament_session():
    # Regression from a live replay: before Google News' copy arrived, Indian Express' winter-session
    # story matched The Hindu's Assam assembly story on "session ... December" alone.
    query = next(h for h in HEADLINES if h["title"].startswith("Extended Monsoon Session prorogued"))
    pool = [h for h in HEADLINES if h is not query and not h["title"].startswith("Parliament to reconvene")]
    index = ClusterIndex([StoryCluster(id=uuid.uuid4(), canonical_title=h["title"], event_summary=h["summary"]) for h in pool])
    match, _ = index.best_match(story_tokens(query["title"], query["summary"]))
    assert match is None or not match.canonical_title.startswith("Assam session advanced")


def test_shared_specific_figure_matches_differently_worded_headlines():
    match = _match_against_rest("\u2018Historic turnout\u2019: Ladakh polls see 71.85% voting, now over to December 6")
    assert match and match.startswith("Ladakh registers voter turnout of 71.85%")


@pytest.mark.parametrize("query, must_not_match", [
    ("Election Commission set to visit Manipur on December 10-11",
     "PM Modi to visit Canada on December 11-12 to seal trade deal"),
    ("\u2018Many were happy to see Modi lose in April\u2019: PM\u2019s Rajya Sabha address on delimitation | Key points",
     "\u2018Many Many Happy Returns\u2019 movie review: A messy romantic comedy which redeems itself with a late flourish"),
])
def test_unrelated_stories_sharing_common_words_stay_apart(query, must_not_match):
    assert _match_against_rest(query) != must_not_match


def test_aggregator_publisher_is_recognised_as_direct_outlet():
    title, publisher = _split_aggregator_title("Ladakh records 71.85% turnout - The Indian Express")
    assert (title, publisher) == ("Ladakh records 71.85% turnout", "The Indian Express")
    direct = {_outlet_tokens("Indian Express (National)"), _outlet_tokens("BBC News (World & South Asia)")}
    assert any(_outlet_tokens(publisher) <= d or d <= _outlet_tokens(publisher) for d in direct)
    assert any(_outlet_tokens("BBC") <= d for d in direct)
    assert not any(_outlet_tokens("Hindustan Times") <= d or d <= _outlet_tokens("Hindustan Times") for d in direct)


@pytest.mark.parametrize("title, is_roundup", [
    ("India News Live Updates, 4 December 2026: Mamata Banerjee promises action", True),
    ("HT Evening News Brief December 4: Amarinder Singh rejoins Congress", True),
    ("PM Modi in Tirupati highlights: PM Modi, Andhra CM offer prayers", True),
    ("LIVE: Parliament winter session begins", True),
    ("Report highlights rising unemployment among graduates", False),
    ("Ladakh registers voter turnout of 71.85% in eight hill councils", False),
])
def test_roundup_pages_are_recognised(title, is_roundup):
    assert bool(_ROUNDUP_RE.search(title)) is is_roundup
