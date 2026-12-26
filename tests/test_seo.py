"""What search engines read: canonical addresses, news data, sitemap, feed and error pages."""
import json
import re
from datetime import datetime, timedelta
from xml.etree import ElementTree

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.core.database import AsyncSessionLocal, Base, engine
from app.main import app
from app.models.cluster import StoryCluster
from app.models.edition import PublishedArticle
from app.publishing.publisher import IST

SITE = settings.SITE_URL
HEADLINE = 'کیرالہ: وزیر کا "بڑا" اعلان </script> & ردِعمل'
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "n": "http://www.google.com/schemas/sitemap-news/0.9"}


@pytest.fixture
async def client():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    now = datetime.now(IST)
    async with AsyncSessionLocal() as session:
        for slug, when, headline in (("fresh", now, HEADLINE), ("old", now - timedelta(days=5), "پرانی خبر")):
            cluster = StoryCluster(canonical_title=slug, event_summary="x", first_article_at=when, last_article_at=when)
            session.add(cluster)
            await session.flush()
            session.add(PublishedArticle(
                cluster_id=cluster.id, slug=slug, category="KERALA", headline_urdu=headline, subheadline_urdu="ذیلی سرخی",
                body_urdu=f"پہلا پیراگراف۔\n\n{headline}", english_summary="English summary.",
                published_at_ist=when, updated_at_ist=when,
            ))
        await session.commit()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://preview.test") as c:
        yield c


def _ld(html: str) -> dict:
    """Every JSON-LD node on the page, by type. Fails if a headline breaks out of the script tag."""
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    return {node["@type"]: node for b in blocks for node in json.loads(b)["@graph"]}


async def test_article_page_describes_itself_to_search_engines(client):
    html = (await client.get("/article/fresh")).text
    story = _ld(html)["NewsArticle"]
    assert story["headline"] == HEADLINE and story["url"] == f"{SITE}/article/fresh"
    assert datetime.fromisoformat(story["datePublished"]).utcoffset() == timedelta(hours=5, minutes=30)
    assert story["description"].startswith("ذیلی سرخی پہلا پیراگراف")
    assert f'<link rel="canonical" href="{SITE}/article/fresh">' in html
    assert len(re.findall(r"<h1\b", html)) == 1
    assert '<a class="ur-display" href="/article/old">' in html  # stories link to each other


async def test_duplicate_and_search_addresses_are_not_indexed(client):
    assert f'rel="canonical" href="{SITE}/corrections"' in (await client.get("/corrections?report=fresh")).text
    assert 'content="noindex, follow"' in (await client.get("/archive?q=x")).text
    assert "noindex" not in (await client.get("/archive")).text


async def test_every_page_has_its_own_title_and_one_h1(client):
    pages = [(await client.get(p)).text for p in ("/", "/archive", "/corrections", "/about", "/article/fresh", "/article/old")]
    assert len({re.search(r"<title>(.*?)</title>", p, re.S)[1] for p in pages}) == len(pages)
    assert len({re.search(r'<meta name="description" content="(.*?)"', p, re.S)[1] for p in pages}) == len(pages)
    assert all(len(re.findall(r"<h1\b", p)) == 1 for p in pages)


async def test_sitemap_and_feed(client):
    urls = {u.find("s:loc", NS).text: u for u in ElementTree.fromstring((await client.get("/sitemap.xml")).content)}
    assert {f"{SITE}/", f"{SITE}/about", f"{SITE}/article/fresh", f"{SITE}/article/old"} <= set(urls)
    assert urls[f"{SITE}/article/fresh"].find("n:news/n:title", NS).text == HEADLINE
    assert urls[f"{SITE}/article/old"].find("n:news", NS) is None  # Google News takes two days only
    items = ElementTree.fromstring((await client.get("/feed.xml")).content).findall("channel/item")
    assert [i.find("title").text for i in items] == [HEADLINE, "پرانی خبر"]


async def test_crawlers_can_use_head_and_get_a_real_404(client):
    assert [(await client.head(p)).status_code for p in ("/", "/article/fresh", "/sitemap.xml")] == [200, 200, 200]
    missing = await client.get("/article/nope")
    assert missing.status_code == 404 and "یہ صفحہ موجود نہیں" in missing.text
    assert (await client.get("/api/nope")).json() == {"detail": "Not Found"}
