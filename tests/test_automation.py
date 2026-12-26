"""Phase 6 comprehensive tests: Research wiring, Vercel Cron, idempotency, storage, recovery, and monitoring."""
from __future__ import annotations
import uuid
from datetime import datetime, date, timezone
from unittest.mock import patch
import httpx
import pytest
import respx
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select, func

from app.main import app
from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine, Base, normalize_database_url
from app.core.security import hash_password
from app.models.user import User
from app.models.source import Source, RawArticle
from app.models.cluster import StoryCluster
from app.models.claim import Claim, FactCheck
from app.models.score import StoryScore
from app.models.edition import Edition, PublishedArticle, EditionStory
from app.models.automation import AutomationRun
from app.ingestion.feed_poller import poll_single_source
from app.research.pipeline import research_and_verify_clusters
from app.publishing.pdf_renderer import render_edition_pdf_bytes, validate_pdf_bytes
from app.publishing.storage import upload_pdf, StorageConfigurationError
from app.publishing.publisher import publish_weekly_edition
from app.publishing.automation import (
    run_weekly_edition_job,
    get_next_scheduled_edition_ist,
    get_week_sunday_ist,
)


@pytest.fixture(scope="function", autouse=True)
async def init_db(monkeypatch, tmp_path):
    # Keep automation tests deterministic and fast without external Gemini calls or repo writes
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    monkeypatch.setattr(settings, "REQUIRE_HUMAN_APPROVAL", False)
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "local")
    monkeypatch.setattr("app.publishing.storage.EDITIONS_DIR", tmp_path / "editions_pdf")
    monkeypatch.delenv("VERCEL", raising=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


async def _seed_verified_clusters(session, count: int = 12) -> list[StoryCluster]:
    """Helper to seed corroborated multi-source clusters across diverse categories."""
    s1 = Source(name="The Hindu", base_url="https://thehindu.com", feed_url="https://thehindu.com/rss")
    s2 = Source(name="Reuters", base_url="https://reuters.com", feed_url="https://reuters.com/rss")
    session.add_all([s1, s2])
    await session.flush()

    categories = ["NATIONAL", "ECONOMY", "INTERNATIONAL", "SPORTS"]
    clusters = []
    for i in range(count):
        c = StoryCluster(
            canonical_title=f"Corroborated National Policy Development Story {i}",
            event_summary=f"Detailed confirmed summary for development {i} with 100 crore allocation.",
            category=categories[i % 4],
            first_article_at=datetime.now(timezone.utc),
            last_article_at=datetime.now(timezone.utc),
            article_count=2,
            source_diversity_count=2,
        )
        session.add(c)
        await session.flush()

        claim = Claim(
            cluster_id=c.id,
            claim_text=f"Officials confirmed 100 crore allocation for policy development {i}.",
            veracity="VERIFIED",
            confidence_score=0.92,
        )
        session.add(claim)
        clusters.append(c)

    await session.commit()
    return clusters


@pytest.mark.asyncio
async def test_cron_authentication_and_unauthorized_requests(monkeypatch):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Missing CRON_SECRET config fails closed (503)
        monkeypatch.setattr(settings, "CRON_SECRET", None)
        resp = await client.get("/api/cron/weekly-edition")
        assert resp.status_code == 503

        # 2. Missing Authorization header -> 401
        monkeypatch.setattr(settings, "CRON_SECRET", "super-secret-cron-token")
        resp_no_auth = await client.get("/api/cron/weekly-edition")
        assert resp_no_auth.status_code == 401

        # 3. Wrong Bearer token -> 401
        resp_bad_auth = await client.get(
            "/api/cron/weekly-edition",
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert resp_bad_auth.status_code == 401

        # 4. Non-Bearer scheme -> 401
        resp_basic = await client.post(
            "/api/cron/poll-feeds",
            headers={"Authorization": "Basic abc123"},
        )
        assert resp_basic.status_code == 401

        # 5. Valid Bearer token succeeds
        resp_ok = await client.get(
            "/api/cron/poll-feeds",
            headers={"Authorization": "Bearer super-secret-cron-token"},
        )
        assert resp_ok.status_code == 200
        assert resp_ok.json()["status"] == "succeeded"


@pytest.mark.asyncio
async def test_cron_rss_polling_and_multi_source_research_pipeline():
    rss_source_1 = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Wire One</title>
      <item>
        <title>Central Bank Holds Repo Rate Steady at 6.5 Percent</title>
        <link>https://wire1.test/rbi-repo-65?utm_source=feed</link>
        <description>The Monetary Policy Committee voted to hold the repo rate at 6.5 percent today.</description>
        <pubDate>TODAY 04:00:00 GMT</pubDate>
      </item>
    </channel></rss>""".replace("TODAY", datetime.now(timezone.utc).strftime("%a, %d %b %Y"))

    rss_source_2 = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Wire Two</title>
      <item>
        <title>Repo Rate Held Steady at 6.5 Percent by Central Bank</title>
        <link>https://wire2.test/rbi-holds-65</link>
        <description>Central bank officials confirmed the repo rate remains at 6.5 percent for stability.</description>
        <pubDate>TODAY 04:10:00 GMT</pubDate>
      </item>
      <item>
        <title>Unconfirmed Rumor About Secret Project Without Corroboration</title>
        <link>https://wire2.test/single-source-rumor</link>
        <description>An anonymous post claimed 999 million units were moved overnight.</description>
        <pubDate>TODAY 04:15:00 GMT</pubDate>
      </item>
    </channel></rss>""".replace("TODAY", datetime.now(timezone.utc).strftime("%a, %d %b %Y"))

    async with AsyncSessionLocal() as session:
        s1 = Source(name="Wire One", base_url="https://wire1.test", feed_url="https://wire1.test/rss.xml", is_active=True)
        s2 = Source(name="Wire Two", base_url="https://wire2.test", feed_url="https://wire2.test/rss.xml", is_active=True)
        session.add_all([s1, s2])
        await session.commit()

        with respx.mock:
            respx.get("https://wire1.test/rss.xml").mock(return_value=httpx.Response(200, text=rss_source_1))
            respx.get("https://wire2.test/rss.xml").mock(return_value=httpx.Response(200, text=rss_source_2))

            async with httpx.AsyncClient() as client:
                c1 = await poll_single_source(session, s1, client)
                c2 = await poll_single_source(session, s2, client)
                assert c1 == 1
                assert c2 == 2

        clusters = (await session.execute(select(StoryCluster))).scalars().all()
        assert len(clusters) == 2  # Two articles clustered together + 1 single-source cluster

        # Run production research pipeline
        summary = await research_and_verify_clusters(session, list(clusters))
        assert summary.claims_extracted > 0
        assert summary.claims_verified >= 1

        # Corroborated multi-source cluster passes; single-source cluster is rejected
        eligible_titles = [c.canonical_title for c in summary.eligible_clusters]
        assert any("Repo Rate" in t for t in eligible_titles)
        assert not any("Unconfirmed Rumor" in t for t in eligible_titles)
        assert len(summary.rejected_clusters) == 1

        # Verify FactCheck rows were persisted in production DB
        fc_count = await session.scalar(select(func.count(FactCheck.id)))
        assert fc_count > 0


@pytest.mark.asyncio
async def test_disputed_claims_block_story_publication():
    async with AsyncSessionLocal() as session:
        s1 = Source(name="Source A", base_url="https://a.test", feed_url="https://a.test/rss")
        s2 = Source(name="Source B", base_url="https://b.test", feed_url="https://b.test/rss")
        session.add_all([s1, s2])
        await session.flush()

        cluster = StoryCluster(
            canonical_title="Contested Industrial Output Figures",
            event_summary="Conflicting official and independent figures reported.",
            category="ECONOMY",
            first_article_at=datetime.now(timezone.utc),
            last_article_at=datetime.now(timezone.utc),
            article_count=2,
            source_diversity_count=2,
        )
        session.add(cluster)
        await session.flush()

        session.add_all([
            Claim(cluster_id=cluster.id, claim_text="Output rose by 12 percent.", veracity="VERIFIED", confidence_score=0.9),
            Claim(cluster_id=cluster.id, claim_text="Independent audit disputed 12 percent figure.", veracity="DISPUTED", confidence_score=0.5),
        ])
        await session.commit()

        summary = await research_and_verify_clusters(session, [cluster])
        assert len(summary.eligible_clusters) == 0
        assert "Unresolved factual conflict" in summary.rejected_clusters[str(cluster.id)]


@pytest.mark.asyncio
async def test_duplicate_cron_execution_and_idempotency(monkeypatch):
    monkeypatch.setattr(settings, "CRON_SECRET", "cron-secret-xyz")
    async with AsyncSessionLocal() as session:
        await _seed_verified_clusters(session, count=12)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # First cron execution publishes edition
        resp1 = await client.get(
            "/api/cron/weekly-edition",
            headers={"Authorization": "Bearer cron-secret-xyz"},
        )
        assert resp1.status_code == 200
        data1 = resp1.json()
        assert data1["status"] == "published"
        assert data1["edition_number"] == 1
        assert data1["pdf_checksum"]

        # Second cron execution in same week is idempotently skipped
        resp2 = await client.get(
            "/api/cron/weekly-edition",
            headers={"Authorization": "Bearer cron-secret-xyz"},
        )
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert data2["status"] == "skipped_duplicate"
        assert data2["idempotency_key"] == data1["idempotency_key"]

    # Confirm only 1 Edition and 12 StoryScores exist in DB
    async with AsyncSessionLocal() as session:
        ed_count = await session.scalar(select(func.count(Edition.id)))
        score_count = await session.scalar(select(func.count(StoryScore.id)))
        assert ed_count == 1
        assert score_count == 12


@pytest.mark.asyncio
async def test_concurrent_running_lock_prevents_duplicate_execution():
    async with AsyncSessionLocal() as session:
        week_date = get_week_sunday_ist()
        key = f"weekly-edition-{week_date.isoformat()}"
        session.add(
            AutomationRun(
                job_type="WEEKLY_EDITION",
                idempotency_key=key,
                status="RUNNING",
                trigger_source="VERCEL_CRON",
                current_stage="RESEARCH",
                started_at=datetime.now(timezone.utc),
            )
        )
        await session.commit()

        result = await run_weekly_edition_job(session, trigger_source="VERCEL_CRON", poll_feeds=False)
        assert result["status"] == "skipped_in_progress"


def test_pdf_bytes_generation_and_validation():
    pdf_bytes, checksum = render_edition_pdf_bytes(
        edition_number=7,
        publish_date="06/12/2026",
        edariya_urdu="یہ ہفتہ وار اداریہ ہے۔",
        articles=[{
            "category": "NATIONAL",
            "headline_urdu": "اہم قومی خبر",
            "subheadline_urdu": "ذیلی سرخی",
            "body_urdu": "نئی دہلی: مصدقہ تفصیلات کے مطابق کارروائی مکمل ہو گئی ہے۔",
            "sources_cited": ["The Hindu", "Reuters"],
        }],
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert b"%%EOF" in pdf_bytes[-1024:]
    assert len(checksum) == 64

    with pytest.raises(ValueError):
        validate_pdf_bytes(b"not a pdf")
    with pytest.raises(ValueError):
        validate_pdf_bytes(b"%PDF-1.7" + b"0" * 1500)  # missing %%EOF


@pytest.mark.asyncio
async def test_persistent_storage_vercel_blob_and_s3_uploads(monkeypatch):
    sample_pdf = b"%PDF-1.7\n" + b"x" * 1500 + b"\n%%EOF\n"
    checksum = validate_pdf_bytes(sample_pdf)

    # 1. Vercel Blob upload (OIDC store connection, as Vercel now provisions)
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "auto")
    monkeypatch.setattr(settings, "VERCEL_BLOB_READ_WRITE_TOKEN", None)
    monkeypatch.setattr(settings, "BLOB_STORE_ID", "store_AbC123")
    monkeypatch.setenv("VERCEL_OIDC_TOKEN", "oidc-test-token")
    with respx.mock:
        route = respx.put("https://vercel.com/api/blob/", params={"pathname": "editions/edition_0002.pdf"}).mock(
            return_value=httpx.Response(
                200,
                json={"url": "https://abc.public.blob.vercel-storage.com/editions/edition_0002.pdf", "pathname": "editions/edition_0002.pdf"},
            )
        )
        stored = await upload_pdf(sample_pdf, "edition_0002.pdf", checksum)
        assert route.called
        sent = route.calls[0].request.headers
        assert sent["authorization"] == "Bearer oidc-test-token"
        assert sent["x-vercel-blob-store-id"] == "AbC123"
        assert sent["x-vercel-blob-access"] == "public"
        assert stored.provider == "vercel_blob"
        assert stored.url.endswith("edition_0002.pdf")
        assert stored.size_bytes == len(sample_pdf)

    # 2. S3-compatible upload (SigV4)
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "s3")
    monkeypatch.setattr(settings, "S3_BUCKET", "ranjish-pdfs")
    monkeypatch.setattr(settings, "S3_ENDPOINT_URL", "https://r2.example.com")
    monkeypatch.setattr(settings, "S3_ACCESS_KEY_ID", "AKIAEXAMPLE")
    monkeypatch.setattr(settings, "S3_SECRET_ACCESS_KEY", "SECRETEXAMPLE")
    monkeypatch.setattr(settings, "S3_REGION", "auto")
    monkeypatch.setattr(settings, "S3_PUBLIC_BASE_URL", "https://cdn.ranjish.org")
    with respx.mock:
        s3_route = respx.put("https://r2.example.com/ranjish-pdfs/editions/edition_0002.pdf").mock(
            return_value=httpx.Response(200)
        )
        stored_s3 = await upload_pdf(sample_pdf, "edition_0002.pdf", checksum)
        assert s3_route.called
        sent_headers = s3_route.calls[0].request.headers
        assert sent_headers["authorization"].startswith("AWS4-HMAC-SHA256 ")
        assert "x-amz-content-sha256" in sent_headers
        assert stored_s3.provider == "s3"
        assert stored_s3.url == "https://cdn.ranjish.org/editions/edition_0002.pdf"

    # 3. Vercel without configured storage fails loudly
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "auto")
    monkeypatch.setattr(settings, "VERCEL_BLOB_READ_WRITE_TOKEN", None)
    monkeypatch.setattr(settings, "BLOB_STORE_ID", None)
    monkeypatch.setattr(settings, "S3_BUCKET", None)
    with pytest.raises(StorageConfigurationError):
        await upload_pdf(sample_pdf, "edition_0002.pdf", checksum)


@pytest.mark.asyncio
async def test_failed_upload_prevents_publishing_and_supports_retry_recovery(monkeypatch):
    monkeypatch.setattr(settings, "CRON_SECRET", "cron-secret-retry")
    async with AsyncSessionLocal() as session:
        await _seed_verified_clusters(session, count=12)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Simulate storage upload failure -> Edition MUST NOT be PUBLISHED
        with patch("app.publishing.publisher.upload_pdf", side_effect=RuntimeError("S3 outage 503")):
            fail_resp = await client.get(
                "/api/cron/weekly-edition",
                headers={"Authorization": "Bearer cron-secret-retry"},
            )
        assert fail_resp.status_code == 500
        fail_data = fail_resp.json()
        assert fail_data["status"] == "failed"
        assert fail_data["error_stage"] == "PDF_UPLOAD"

    async with AsyncSessionLocal() as session:
        ed = (await session.execute(select(Edition))).scalar_one()
        assert ed.status != "PUBLISHED"
        run = (await session.execute(select(AutomationRun))).scalar_one()
        assert run.status == "FAILED"
        assert run.error_stage == "PDF_UPLOAD"
        assert run.attempt_count == 1

    # 2. Retry failed run via protected /api/cron/retry-failed -> succeeds & publishes
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        retry_resp = await client.get(
            "/api/cron/retry-failed",
            headers={"Authorization": "Bearer cron-secret-retry"},
        )
        assert retry_resp.status_code == 200
        retry_data = retry_resp.json()
        assert retry_data["status"] == "published"
        assert retry_data["edition_number"] == 1

    async with AsyncSessionLocal() as session:
        ed = (await session.execute(select(Edition))).scalar_one()
        assert ed.status == "PUBLISHED"
        assert ed.pdf_url is not None
        run = (await session.execute(select(AutomationRun))).scalar_one()
        assert run.status == "SUCCEEDED"
        assert run.attempt_count == 2


@pytest.mark.asyncio
async def test_database_failure_does_not_create_falsely_published_edition():
    async with AsyncSessionLocal() as session:
        await _seed_verified_clusters(session, count=12)

    async with AsyncSessionLocal() as session:
        original_commit = session.commit
        call_count = 0

        async def fail_final_commit():
            nonlocal call_count
            call_count += 1
            # Commit #1 creates AutomationRun; commit #2 publishes Edition in publish_weekly_edition
            if call_count == 2:
                raise RuntimeError("Simulated Postgres connection drop")
            await original_commit()

        with patch.object(session, "commit", side_effect=fail_final_commit):
            res = await run_weekly_edition_job(session, trigger_source="VERCEL_CRON", poll_feeds=False)

        assert res["status"] == "failed"

    async with AsyncSessionLocal() as session:
        pub_count = await session.scalar(select(func.count(Edition.id)).where(Edition.status == "PUBLISHED"))
        assert pub_count == 0
        run = (await session.execute(select(AutomationRun))).scalar_one()
        assert run.status == "FAILED"


@pytest.mark.asyncio
async def test_human_approval_status_transitions(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_HUMAN_APPROVAL", True)
    async with AsyncSessionLocal() as session:
        await _seed_verified_clusters(session, count=12)

        # First run drafts articles & halts at PENDING_REVIEW
        res1 = await run_weekly_edition_job(
            session,
            trigger_source="VERCEL_CRON",
            publish_date=date(2026, 12, 6),
            poll_feeds=False,
        )
        assert res1["status"] == "pending_review"

        ed = (await session.execute(select(Edition))).scalar_one()
        assert ed.status == "PENDING_REVIEW"

        # Editor approves all drafted articles
        articles = (await session.execute(select(PublishedArticle))).scalars().all()
        assert len(articles) == 12
        for art in articles:
            art.status = "APPROVED"
            art.reviewed_by_editor = True
        await session.commit()

        # Re-running transitions PENDING_REVIEW -> PUBLISHED without overwriting editor approvals
        res2 = await run_weekly_edition_job(
            session,
            trigger_source="ADMIN_RETRY",
            publish_date=date(2026, 12, 6),
            force_retry=True,
            poll_feeds=False,
        )
        assert res2["status"] == "published"
        ed2 = (await session.execute(select(Edition))).scalar_one()
        assert ed2.status == "PUBLISHED"


@pytest.mark.asyncio
async def test_admin_monitoring_visibility_and_manual_retry():
    async with AsyncSessionLocal() as session:
        user = User(
            email="monitor@ranjish.org",
            password_hash=hash_password("monitor-pass-123"),
            full_name="Chief Editor",
            role="ADMIN",
            is_active=True,
        )
        session.add(user)
        failed_run = AutomationRun(
            job_type="WEEKLY_EDITION",
            idempotency_key="weekly-edition-2026-12-06",
            status="FAILED",
            trigger_source="VERCEL_CRON",
            current_stage="PDF_UPLOAD",
            error_stage="PDF_UPLOAD",
            error_message="Simulated transient object storage error",
            attempt_count=1,
            max_attempts=3,
            started_at=datetime.now(timezone.utc),
        )
        session.add(failed_run)
        await session.commit()
        run_id = str(failed_run.id)

        await _seed_verified_clusters(session, count=12)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        login_res = await client.post(
            "/admin/login",
            data={"email": "monitor@ranjish.org", "password": "monitor-pass-123"},
            follow_redirects=False,
        )
        cookies = {"access_token": login_res.cookies["access_token"]}

        dash = await client.get("/admin", cookies=cookies)
        assert dash.status_code == 200
        assert "Automation runs" in dash.text
        assert "weekly-edition-2026-12-06" in dash.text
        assert "Simulated transient object storage error" in dash.text
        assert "Retry" in dash.text

        # Trigger manual retry from admin dashboard
        retry_res = await client.post(
            f"/admin/jobs/{run_id}/retry",
            cookies=cookies,
            follow_redirects=False,
        )
        assert retry_res.status_code == 303

    async with AsyncSessionLocal() as session:
        updated_run = await session.get(AutomationRun, uuid.UUID(run_id))
        assert updated_run.status == "SUCCEEDED"
        assert updated_run.attempt_count == 2
        ed = (await session.execute(select(Edition))).scalar_one()
        assert ed.status == "PUBLISHED"
        assert get_next_scheduled_edition_ist().weekday() == 6


def test_postgres_url_normalization():
    url1, args1 = normalize_database_url("postgres://u:p@ep-cool.neon.tech/neondb?sslmode=require&channel_binding=require")
    assert url1 == "postgresql+asyncpg://u:p@ep-cool.neon.tech/neondb"
    assert args1 == {"ssl": "require"}

    url2, args2 = normalize_database_url("postgresql://u:p@localhost:5432/ranjish")
    assert url2 == "postgresql+asyncpg://u:p@localhost:5432/ranjish"
    assert args2 == {}


@pytest.mark.asyncio
async def test_insufficient_verified_stories_does_not_publish():
    async with AsyncSessionLocal() as session:
        await _seed_verified_clusters(session, count=4)
        res = await run_weekly_edition_job(
            session,
            trigger_source="VERCEL_CRON",
            publish_date=date(2026, 12, 6),
            poll_feeds=False,
        )
        assert res["status"] == "failed"

        pub_count = await session.scalar(select(func.count(Edition.id)).where(Edition.status == "PUBLISHED"))
        assert pub_count == 0
        run = (await session.execute(select(AutomationRun))).scalar_one()
        assert run.status == "FAILED"




@pytest.mark.asyncio
async def test_cron_request_exposes_vercel_oidc_token_to_storage(monkeypatch):
    from app.publishing.storage import vercel_oidc_token

    async def fake_job(**kwargs):
        return {"status": "published", "oidc": vercel_oidc_token.get()}

    monkeypatch.setattr(settings, "CRON_SECRET", "cron-secret-oidc")
    monkeypatch.setattr("app.web.routes_cron.run_weekly_edition_job", fake_job)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(
            "/api/cron/weekly-edition",
            headers={"Authorization": "Bearer cron-secret-oidc", "x-vercel-oidc-token": "per-request-token"},
        )
    assert resp.json()["oidc"] == "per-request-token"


@pytest.mark.asyncio
async def test_flagged_story_is_held_while_rest_of_edition_publishes(monkeypatch):
    import app.publishing.publisher as publisher
    from app.editorial.schemas import GoldfishAuditResult

    flagged: dict = {}
    real_audit = publisher.audit_article_heuristic

    def audit(comp, claims, cluster_id):
        if cluster_id == flagged.get("id"):
            return GoldfishAuditResult(cluster_id=cluster_id, article_passed=False,
                                       issues_found=["Casualty figures present: needs a bulletin check."])
        return real_audit(comp, claims, cluster_id)

    monkeypatch.setattr(publisher, "audit_article_heuristic", audit)
    async with AsyncSessionLocal() as session:
        clusters = await _seed_verified_clusters(session, count=12)
        flagged["id"] = str(clusters[0].id)
        edition, preflight = await publish_weekly_edition(session, publish_date=date(2026, 12, 6))

        assert preflight.passed and edition.status == "PUBLISHED"
        assert edition.verification_summary["held_for_review"] == 1
        held = (await session.execute(
            select(PublishedArticle).where(PublishedArticle.cluster_id == clusters[0].id)
        )).scalar_one()
        assert held.status == "DRAFT"
        assert (await session.execute(select(EditionStory).where(EditionStory.article_id == held.id))).first() is None


@pytest.mark.asyncio
async def test_english_fallback_draft_is_left_out_when_gemini_is_on(monkeypatch):
    import app.publishing.publisher as publisher
    from app.editorial.schemas import UrduArticleComposition

    english: dict = {}

    async def compose(cluster, claims, sources=None):
        if str(cluster.id) == english.get("id"):  # what the template produces when Gemini fails
            return UrduArticleComposition(headline_urdu="اہم خبر: Officials confirmed the allocation",
                                          body_urdu="Officials confirmed the allocation for the policy today.",
                                          english_summary="x", sources_cited=["PTI"])
        return UrduArticleComposition(headline_urdu=f"سرکاری پالیسی میں پیش رفت {cluster.canonical_title[-2:]}",
                                      body_urdu="حکام نے پالیسی کے لیے 100 کروڑ روپے مختص کرنے کی تصدیق کی ہے۔",
                                      english_summary="Allocation confirmed.", sources_cited=["PTI"])

    monkeypatch.setattr(publisher, "compose_urdu_article", compose)
    monkeypatch.setattr(publisher, "is_gemini_available", lambda: True)
    async with AsyncSessionLocal() as session:
        clusters = await _seed_verified_clusters(session, count=12)
        english["id"] = str(clusters[3].id)
        edition, preflight = await publish_weekly_edition(session, publish_date=date(2026, 12, 6))

        assert preflight.passed and edition.status == "PUBLISHED"
        assert edition.verification_summary["not_drafted"] == 1
        assert (await session.execute(
            select(PublishedArticle).where(PublishedArticle.cluster_id == clusters[3].id)
        )).scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_publish_now_targets_upcoming_sunday_edition(monkeypatch):
    from app.core.security import create_access_token
    from app.publishing.automation import IST

    captured: dict = {}

    async def fake_job(**kwargs):
        captured.update(kwargs)
        return {"status": "published"}

    monkeypatch.setattr("app.web.routes_admin.run_weekly_edition_job", fake_job)
    async with AsyncSessionLocal() as session:
        session.add(User(email="desk@ranjish.org", password_hash=hash_password("desk-pass-12345"), full_name="Desk", role="ADMIN"))
        await session.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        client.cookies.set("access_token", create_access_token(subject="desk@ranjish.org", role="ADMIN"))
        resp = await client.post("/admin/publish-now", follow_redirects=False)

    assert resp.status_code == 303
    edition_date = captured["publish_date"]
    today = datetime.now(IST).date()
    assert edition_date.weekday() == 6 and 0 <= (edition_date - today).days <= 6
    assert captured["idempotency_key"] == f"weekly-edition-{edition_date.isoformat()}"


@pytest.mark.asyncio
async def test_daily_poll_retries_this_weeks_failed_edition(monkeypatch):
    monkeypatch.setattr(settings, "CRON_SECRET", "cron-secret-daily")
    retried: list = []

    async def fake_poll(session, trigger_source):
        return {"status": "succeeded"}

    async def fake_retry(session, run_id, trigger_source):
        retried.append(run_id)
        return {"status": "published"}

    monkeypatch.setattr("app.web.routes_cron.run_feed_poll_job", fake_poll)
    monkeypatch.setattr("app.web.routes_cron.retry_automation_run", fake_retry)
    key = f"weekly-edition-{get_week_sunday_ist().isoformat()}"
    async with AsyncSessionLocal() as session:
        run = AutomationRun(job_type="WEEKLY_EDITION", idempotency_key=key, status="FAILED",
                            trigger_source="VERCEL_CRON", attempt_count=1, max_attempts=3)
        session.add(run)
        await session.commit()
        run_id = run.id

    transport = ASGITransport(app=app)
    headers = {"Authorization": "Bearer cron-secret-daily"}
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/cron/poll-feeds", headers=headers)
        assert resp.json()["edition_retry"] == {"status": "published"}
        assert retried == [run_id]

        async with AsyncSessionLocal() as session:
            (await session.get(AutomationRun, run_id)).attempt_count = 3
            await session.commit()
        resp = await client.get("/api/cron/poll-feeds", headers=headers)
        assert "edition_retry" not in resp.json()
        assert retried == [run_id]


@pytest.mark.asyncio
async def test_gemini_rate_limiter_waits_for_a_free_slot(monkeypatch):
    import app.core.gemini_client as gc

    clock, slept = [1000.0], []

    async def fake_sleep(seconds):
        slept.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr(gc.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(gc.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(gc.settings, "GEMINI_REQUESTS_PER_MINUTE", 2)
    monkeypatch.setattr(gc, "_request_times", __import__("collections").deque())

    await gc._acquire_rate_slot()
    await gc._acquire_rate_slot()
    assert slept == []
    await gc._acquire_rate_slot()  # third call in the same minute must wait for the oldest slot to expire
    assert len(slept) == 1 and 59 < slept[0] <= 60.1
