"""Phase 5 tests: Publishing automation, scheduler, pre-flight gate, PDF generation, notifiers."""
import pytest
import uuid
from datetime import datetime, date, timezone
from pathlib import Path
from app.core.database import AsyncSessionLocal, engine, Base
from app.models.cluster import StoryCluster
from app.models.claim import Claim
from app.models.edition import Edition, PublishedArticle
from app.models.subscriber import Subscriber
from app.publishing.scheduler import build_scheduler, IST
from app.publishing.preflight import run_preflight, PreflightResult
from app.publishing.pdf_renderer import render_edition_pdf
from app.publishing.publisher import publish_weekly_edition


@pytest.fixture(scope="function", autouse=True)
async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


def test_scheduler_configuration():
    async def dummy():
        pass

    scheduler = build_scheduler(poll_feeds_fn=dummy, publish_edition_fn=dummy)
    job_ids = {j.id for j in scheduler.get_jobs()}
    assert "feed_polling" in job_ids
    assert "weekly_edition" in job_ids

    # Check weekly edition trigger
    edition_job = scheduler.get_job("weekly_edition")
    assert "Asia/Kolkata" in str(edition_job.trigger.timezone)


def test_preflight_gate_rejection_insufficient_stories():
    edition = Edition(
        edition_number=1,
        publish_date_ist=date.today(),
        editorial_intro_urdu="اداریہ متن",
    )
    # Only 3 articles (minimum 10 required)
    articles = [
        PublishedArticle(
            cluster_id=uuid.uuid4(),
            slug=f"slug-{i}",
            category="NATIONAL",
            headline_urdu=f"سرخی {i}",
            body_urdu=f"تفصیلات خبر نمبر {i} میں بیان کی گئی ہیں۔",
            english_summary=f"Summary {i}",
            status="APPROVED",
            reviewed_by_editor=True,
            published_at_ist=datetime.now(timezone.utc),
            updated_at_ist=datetime.now(timezone.utc),
        )
        for i in range(3)
    ]
    result = run_preflight(edition, articles)
    assert result.passed is False
    assert result.checks["story_count"] is False
    assert any("Insufficient stories" in f for f in result.failures)


def test_preflight_gate_rejection_missing_edariya():
    edition = Edition(
        edition_number=1,
        publish_date_ist=date.today(),
        editorial_intro_urdu=None,  # Missing edariya
    )
    categories = ["NATIONAL", "ECONOMY", "INTERNATIONAL", "SPORTS"]
    articles = [
        PublishedArticle(
            cluster_id=uuid.uuid4(),
            slug=f"slug-{i}",
            category=categories[i % 4],
            headline_urdu=f"سرخی {i}",
            body_urdu=f"تفصیلات خبر نمبر {i} میں بیان کی گئی ہیں۔",
            english_summary=f"Summary {i}",
            status="APPROVED",
            reviewed_by_editor=True,
            published_at_ist=datetime.now(timezone.utc),
            updated_at_ist=datetime.now(timezone.utc),
        )
        for i in range(12)
    ]
    result = run_preflight(edition, articles)
    assert result.passed is False
    assert result.checks["edariya_present"] is False


def test_preflight_gate_passes_when_valid():
    edition = Edition(
        edition_number=1,
        publish_date_ist=date.today(),
        editorial_intro_urdu="اداریہ کا باقاعدہ اردو متن یہاں موجود ہے۔",
    )
    categories = ["NATIONAL", "ECONOMY", "INTERNATIONAL", "SCIENCE"]
    articles = [
        PublishedArticle(
            cluster_id=uuid.uuid4(),
            slug=f"slug-valid-{i}",
            category=categories[i % 4],
            headline_urdu=f"سرخی نمبر {i}",
            body_urdu=f"اردو متن کی تفصیلات یہاں موجود ہیں برائے خبر نمبر {i}۔",
            english_summary=f"English summary for story {i}",
            status="APPROVED",
            reviewed_by_editor=True,
            published_at_ist=datetime.now(timezone.utc),
            updated_at_ist=datetime.now(timezone.utc),
        )
        for i in range(15)
    ]
    result = run_preflight(edition, articles)
    assert result.passed is True
    assert len(result.failures) == 0


def test_pdf_renderer_creates_valid_file(tmp_path):
    output_file = tmp_path / "test_edition.pdf"
    articles_data = [
        {
            "category": "NATIONAL",
            "headline_urdu": "بھارت میں معاشی نمو کی رفتار مستحکم",
            "subheadline_urdu": "ریزرو بینک کی تازہ ترین جائزہ رپورٹ",
            "body_urdu": "نئی دہلی: ملک میں اقتصادی سرگرمیوں میں بہتری کے اشارے ملے ہیں۔ مالیاتی پالیسی کمیٹی نے پالیسی شرحوں کو برقرار رکھنے کا فیصلہ کیا ہے۔",
            "sources_cited": ["دی ہندو", "رائٹرز"],
        },
        {
            "category": "ECONOMY",
            "headline_urdu": "اسٹاک مارکیٹ میں تاریخی اضافہ",
            "subheadline_urdu": "سینسر اور نفٹی بلند ترین سطح پر",
            "body_urdu": "ممبئی: کاروباری ہفتے کے آغاز پر سرمایہ کاروں کے اعتماد میں اضافہ دیکھا گیا۔ مختلف شعبوں کے حصص میں تیزی رہی۔",
            "sources_cited": ["پی ٹی آئی"],
        },
    ]

    pdf_path, checksum = render_edition_pdf(
        edition_number=42,
        publish_date="29/11/2026",
        edariya_urdu="یہ رنجش ہند کا ہفتہ وار اداریہ ہے جس میں اہم قومی و بین الاقوامی معاملات کا جائزہ لیا گیا ہے۔",
        articles=articles_data,
        output_path=output_file,
    )

    assert pdf_path.exists()
    assert pdf_path.stat().st_size > 1000
    # Check PDF magic bytes (%PDF-)
    content = pdf_path.read_bytes()
    assert content.startswith(b"%PDF-")
    assert len(checksum) == 64


def test_preflight_gate_rejection_unapproved_articles():
    """Verify that human editorial approval is strictly required by the pre-flight gate."""
    edition = Edition(
        edition_number=1,
        publish_date_ist=date.today(),
        editorial_intro_urdu="اداریہ کا باقاعدہ اردو متن یہاں موجود ہے۔",
    )
    categories = ["NATIONAL", "ECONOMY", "INTERNATIONAL", "SCIENCE"]
    articles = [
        PublishedArticle(
            cluster_id=uuid.uuid4(),
            slug=f"slug-valid-{i}",
            category=categories[i % 4],
            headline_urdu=f"سرخی نمبر {i}",
            body_urdu=f"اردو متن کی تفصیلات یہاں موجود ہیں برائے خبر نمبر {i}۔",
            english_summary=f"English summary for story {i}",
            status="DRAFT" if i == 0 else "APPROVED",
            reviewed_by_editor=False if i == 0 else True,
            published_at_ist=datetime.now(timezone.utc),
            updated_at_ist=datetime.now(timezone.utc),
        )
        for i in range(12)
    ]
    result = run_preflight(edition, articles)
    assert result.passed is False
    assert result.checks["human_editorial_approval"] is False
    assert any("Human editorial approval missing" in f for f in result.failures)


@pytest.mark.asyncio
async def test_publish_weekly_edition_e2e():
    async with AsyncSessionLocal() as session:
        # Create 12 story clusters across multiple categories
        categories = ["NATIONAL", "ECONOMY", "INTERNATIONAL", "SPORTS"]
        clusters = []
        for i in range(12):
            c = StoryCluster(
                canonical_title=f"Significant National Story {i}",
                event_summary=f"Key facts and context regarding event {i}.",
                category=categories[i % 4],
                first_article_at=datetime.now(timezone.utc),
                last_article_at=datetime.now(timezone.utc),
            )
            session.add(c)
            clusters.append(c)
        await session.flush()

        # Add at least one verified claim per cluster
        for c in clusters:
            claim = Claim(
                cluster_id=c.id,
                claim_text=f"Verified statement for cluster {c.canonical_title}.",
                veracity="VERIFIED",
                confidence_score=0.95,
            )
            session.add(claim)
        await session.flush()

        # Run publication pipeline
        edition, preflight = await publish_weekly_edition(
            session=session,
            publish_date=date(2026, 11, 29),
            candidate_clusters=clusters,
        )

        assert preflight.passed is True
        assert edition is not None
        assert edition.status == "PUBLISHED"
        assert edition.pdf_checksum is not None
        assert len(edition.pdf_checksum) == 64
        assert edition.edition_number >= 1


@pytest.mark.parametrize("text, ok", [
    ("لداخ میں 71.85 فیصد ٹرن آؤٹ ریکارڈ", True),
    ("انকাؤنٹر کا فلسفہ مجرمانہ ہے", False),  # Bengali letters slipped into an Urdu word
    ("مدن मित्रा کا کولکتہ میں انتقال", False),  # Devanagari name
    ("اہم خبر: Tech companies issue urgent call", False),  # English template fallback
])
def test_urdu_quality_gate(text, ok):
    from app.publishing.publisher import _is_mostly_urdu
    assert _is_mostly_urdu(text) is ok
