"""Phase 6 tests: Public web routes and reader portal."""
import pytest
import uuid
from datetime import datetime, date, timezone
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.core.database import AsyncSessionLocal, engine, Base
from app.models.cluster import StoryCluster
from app.models.claim import Claim
from app.models.edition import Edition, PublishedArticle, EditionStory


@pytest.fixture(scope="function", autouse=True)
async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.mark.asyncio
async def test_front_page_empty_state():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/")
        assert resp.status_code == 200
        assert "رنجشِ ہند" in resp.text
        assert "Front Page" in resp.text


@pytest.mark.asyncio
async def test_archive_route():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/archive")
        assert resp.status_code == 200
        assert "محفوظ خانہ" in resp.text


@pytest.mark.asyncio
async def test_corrections_route():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/corrections")
        assert resp.status_code == 200
        assert "تصحیح و درستی" in resp.text


@pytest.mark.asyncio
async def test_subscription_flow():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # GET subscribe page
        get_resp = await client.get("/subscribe")
        assert get_resp.status_code == 200
        assert "ہفتہ وار اشاعت حاصل کریں" in get_resp.text

        # POST email subscription
        post_resp = await client.post(
            "/subscribe",
            data={"email": "reader@example.com", "whatsapp_number": ""},
        )
        assert post_resp.status_code == 200
        assert "Successfully subscribed" in post_resp.text


@pytest.mark.asyncio
async def test_published_edition_and_article_view():
    async with AsyncSessionLocal() as session:
        # 1. Create a cluster
        cluster = StoryCluster(
            canonical_title="Historic Economic Reform Passed",
            event_summary="The parliament passed comprehensive economic reforms today.",
            category="ECONOMY",
            first_article_at=datetime.now(timezone.utc),
            last_article_at=datetime.now(timezone.utc),
        )
        session.add(cluster)
        await session.flush()

        # 2. Create claims
        claim = Claim(
            cluster_id=cluster.id,
            claim_text="Parliament voted with two-thirds majority.",
            veracity="VERIFIED",
            confidence_score=0.98,
        )
        session.add(claim)

        # 3. Create published article
        now = datetime.now(timezone.utc)
        article = PublishedArticle(
            cluster_id=cluster.id,
            slug="historic-economic-reform-passed-1234",
            category="ECONOMY",
            is_breaking=False,
            headline_urdu="پارلیمنٹ میں تاریخی معاشی اصلاحات منظور",
            subheadline_urdu="دو تہائی اکثریت سے قانون سازی مکمل",
            body_urdu="نئی دہلی: پارلیمنٹ کے ایوان نے آج تاریخی معاشی بل کثرت رائے سے منظور کر لیا ہے۔",
            english_summary="Historic economic reform bill passed in parliament.",
            key_takeaways_urdu=["دو تہائی اکثریت سے منظوری", "اقتصادی شعبے میں انقلابی تبدیلیاں"],
            sources_cited=["دی ہندو", "پی ٹی آئی"],
            published_at_ist=now,
            updated_at_ist=now,
        )
        session.add(article)
        await session.flush()

        # 4. Create published edition
        edition = Edition(
            edition_number=1,
            publish_date_ist=date.today(),
            status="PUBLISHED",
            editorial_intro_urdu="یہ پہلے شمارے کا اداریہ ہے۔",
            editorial_intro_english_brief="Editorial overview of edition 1.",
            published_at_ist=now,
        )
        session.add(edition)
        await session.flush()

        # 5. Link article to edition
        link = EditionStory(
            edition_id=edition.id,
            article_id=article.id,
            position=1,
            is_lead_story=True,
        )
        session.add(link)
        await session.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Front page should now show the published edition and headline
        home_resp = await client.get("/")
        assert home_resp.status_code == 200
        assert "پارلیمنٹ میں تاریخی معاشی اصلاحات منظور" in home_resp.text
        assert "Edition #1" in home_resp.text

        # Article page view
        art_resp = await client.get(f"/article/{article.slug}")
        assert art_resp.status_code == 200
        assert "پارلیمنٹ میں تاریخی معاشی اصلاحات منظور" in art_resp.text
        assert "Parliament voted with two-thirds majority" in art_resp.text
        assert "VERIFIED" in art_resp.text
