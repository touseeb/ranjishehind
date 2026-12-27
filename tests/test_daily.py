"""Daily Kerala desk: corroboration, idempotency, skipped topics, and the reader page."""
from datetime import datetime, timezone
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

import app.publishing.daily as daily
from app.core.database import AsyncSessionLocal, Base, engine
from app.editorial.schemas import UrduArticleComposition
from app.ingestion.clusterer import find_or_create_cluster
from app.main import app
from app.models.edition import PublishedArticle
from app.models.source import RawArticle
from app.publishing.pdf_renderer import urdu_date

FEEDS = daily.KERALA_SOURCES
STORIES = [
    # (feed indexes that carry it, headline)
    ((0, 1), "Idukki dam shutters opened after heavy rain, officials alert Periyar residents"),
    ((0, 3), "Kochi Metro extends service to Kakkanad with eleven stations"),
    ((1, 2), "Kozhikode beach hospital inaugurates cardiac wing for patients"),
    ((0, 1), "Wayanad township hands over houses to landslide survivors"),
    ((1, 3), "Thrissur pooram exhibition ground dispute settled by devaswom board"),
    ((4, 5), "Alappuzha houseboat owners protest licence charges"),  # both feeds are Times of India
    ((2,), "Kannur airport adds Muscat flights"),
    ((0, 1), "Kerala lottery Karunya winning numbers announced"),
]


@pytest.fixture
async def desk(monkeypatch):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async def fake_poll(session, sources):
        by_url = {s.feed_url: s for s in sources}
        if (await session.execute(select(RawArticle.id).limit(1))).first():
            return 0
        for n, (feeds, title) in enumerate(STORIES):
            for i in feeds:
                art = RawArticle(
                    source_id=by_url[FEEDS[i]["feed_url"]].id, url=f"https://x.test/{n}/{i}", title=title,
                    content_raw=title, content_clean=f"{title}. {title}.", published_at_source=datetime.now(timezone.utc),
                )
                session.add(art)
                await session.flush()
                await find_or_create_cluster(session, art)
        await session.commit()
        return len(STORIES)

    drafted = []

    async def fake_compose(cluster, claims, sources=None):
        drafted.append(cluster.canonical_title)
        return UrduArticleComposition(
            headline_urdu="کیرالہ کی خبر", body_urdu="یہ کیرالہ کی ایک تصدیق شدہ خبر ہے۔ " * 5,
            english_summary=cluster.canonical_title, sources_cited=["model guess"],
        )

    monkeypatch.setattr(daily, "poll_all_active_sources", fake_poll)
    monkeypatch.setattr(daily, "compose_urdu_article", fake_compose)
    return drafted


async def test_daily_desk_publishes_four_corroborated_stories_once(desk):
    async with AsyncSessionLocal() as session:
        first = await daily.run_daily_kerala_job(session)
        again = await daily.run_daily_kerala_job(session)
        arts = list((await session.execute(select(PublishedArticle))).scalars())

    assert (first["status"], first["published"]) == ("succeeded", 4)
    assert (again["published"], again["total_today"]) == (0, 4)
    assert len(arts) == 4
    assert len(desk) == 4  # one AI request per story, none on the second run
    summaries = " ".join(a.english_summary for a in arts)
    assert not any(word in summaries for word in ("houseboat", "Muscat", "lottery"))
    assert all(a.category == "KERALA" and len(a.sources_cited) == 2 for a in arts)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        home = await client.get("/")
        story = await client.get(f"/article/{arts[0].slug}")
        health = await client.get("/api/health")
        font = await client.get("/static/fonts/NotoNaskhArabic-Regular.woff2")
    today = urdu_date(datetime.now(daily.IST))
    assert home.text.count(f">{today}</time>") == 4 and f">{today}</time>" in story.text
    assert home.text.count("data-share=") == 4 and "کیرالہ کی تازہ خبریں" in home.text
    assert f'data-share="/article/{arts[0].slug}"' in story.text
    assert "s-maxage=300" in home.headers["cache-control"]
    assert "s-maxage" not in health.headers.get("cache-control", "")
    assert "immutable" in font.headers["cache-control"]


def test_national_story_in_one_kerala_feed_is_not_kerala_news():
    from types import SimpleNamespace as Row
    outlets = {"toi-tvm": "toi", "toi-kochi": "toi", "hindu-kerala": "hindu"}

    def check(title, *feeds):
        return daily._is_kerala_story([Row(title=title, source_id=f) for f in feeds], outlets)

    drought = "Centre raises job guarantee to 175 days in drought-hit areas of five States"
    assert not check(drought, "toi-tvm", "mint")
    assert not check(drought, "toi-tvm", "toi-kochi", "mint")  # two feeds, one outlet
    assert check("Four youths drown in Bhavani river at Attappadi", "toi-tvm", "hindu-kerala")
    assert check("Keralam Maritime Board opens minor ports", "hindu-kerala", "ht")


async def test_flagged_story_waits_for_an_editor_and_is_replaced(desk, monkeypatch):
    from app.editorial.schemas import GoldfishAuditResult

    audited = []

    def audit(comp, claims, cluster_id):
        issues = [] if audited else ["Casualty figures present: needs a bulletin check."]
        audited.append(cluster_id)
        return GoldfishAuditResult(cluster_id=cluster_id, article_passed=not issues, issues_found=issues)

    monkeypatch.setattr(daily, "audit_article_heuristic", audit)
    async with AsyncSessionLocal() as session:
        result = await daily.run_daily_kerala_job(session)
        held = (await session.execute(select(PublishedArticle).where(PublishedArticle.status == "DRAFT"))).scalar_one()
    assert (result["published"], result["held"]) == (4, 1)
    assert str(held.cluster_id) == audited[0] and held.reviewed_by_editor is False


async def test_daily_cron_needs_the_secret(monkeypatch):
    monkeypatch.setattr("app.web.routes_cron.settings.CRON_SECRET", "s3cret")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/api/cron/daily-kerala")).status_code == 401
