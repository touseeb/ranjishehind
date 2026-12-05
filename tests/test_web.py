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
from app.models.subscriber import CorrectionReport, Subscriber
from sqlalchemy import select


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
async def test_whatsapp_subscription_and_prompt():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # The popup is on reading pages, not on the subscribe page itself
        assert 'id="subscribe-prompt"' in (await client.get("/archive")).text
        assert 'id="subscribe-prompt"' not in (await client.get("/subscribe")).text

        no_country_code = await client.post("/subscribe", data={"whatsapp_number": "98765 43210"})
        assert no_country_code.status_code == 400
        assert "country code" in no_country_code.text
        assert "98765 43210" in no_country_code.text  # the reader's input is kept for correcting
        assert "rh-subscribed" not in no_country_code.text

        first = await client.post("/subscribe", data={"whatsapp_number": "+91 98765-43210"})
        assert "Successfully subscribed" in first.text
        assert "rh-subscribed" in first.text  # stops the popup for this reader
        same_number = await client.post("/subscribe", data={"whatsapp_number": "0091 (98765) 43210"})
        assert "subscription is active" in same_number.text

    async with AsyncSessionLocal() as session:
        sub = (await session.execute(select(Subscriber))).scalar_one()
        assert sub.whatsapp_number == "+919876543210"
        assert sub.channel == "WHATSAPP"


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
        assert "Verified" in art_resp.text


@pytest.mark.asyncio
async def test_unapproved_content_is_not_public():
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        cluster = StoryCluster(
            canonical_title="Held For Review",
            event_summary="Flagged for defamation risk.",
            category="NATIONAL",
            first_article_at=now,
            last_article_at=now,
        )
        session.add(cluster)
        await session.flush()
        session.add(PublishedArticle(
            cluster_id=cluster.id,
            slug="held-for-review-0001",
            category="NATIONAL",
            status="DRAFT",
            reviewed_by_editor=False,
            headline_urdu="زیر جائزہ خبر",
            body_urdu="یہ خبر ابھی مدیر کی منظوری کی منتظر ہے۔",
            english_summary="Awaiting editor approval.",
            published_at_ist=now,
            updated_at_ist=now,
        ))
        session.add(Edition(edition_number=7, publish_date_ist=date.today(), status="PENDING_REVIEW"))
        await session.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        assert (await client.get("/article/held-for-review-0001")).status_code == 404
        assert (await client.get("/edition/7")).status_code == 404
        assert "held-for-review-0001" not in (await client.get("/sitemap.xml")).text



@pytest.mark.asyncio
async def test_correction_report_stored_and_subscription_unconfirmed():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/corrections/submit",
            data={"article_ref": "/article/x", "evidence": "Wrong figure.", "reporter_email": "Reader@Example.com"},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert "sent to the editorial desk" in resp.text
        await client.post("/subscribe", data={"email": "someone@example.com"})

    async with AsyncSessionLocal() as session:
        report = (await session.execute(select(CorrectionReport))).scalar_one()
        assert report.reporter_email == "reader@example.com"
        sub = (await session.execute(select(Subscriber))).scalar_one()
        assert sub.is_confirmed is False
