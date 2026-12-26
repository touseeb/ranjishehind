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


def test_preflight_gate_rejects_an_empty_edition():
    result = run_preflight(Edition(edition_number=1, publish_date_ist=date.today()), [])
    assert result.passed is False
    assert result.checks["story_count"] is False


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


@pytest.mark.parametrize("text, ok", [
    ("لداخ میں 71.85 فیصد ٹرن آؤٹ ریکارڈ", True),
    ("انকাؤنٹر کا فلسفہ مجرمانہ ہے", False),  # Bengali letters slipped into an Urdu word
    ("مدن मित्रा کا کولکتہ میں انتقال", False),  # Devanagari name
    ("اہم خبر: Tech companies issue urgent call", False),  # English template fallback
])
def test_urdu_quality_gate(text, ok):
    from app.publishing.publisher import _is_mostly_urdu
    assert _is_mostly_urdu(text) is ok


@pytest.mark.parametrize("text, fixed", [
    ("سبریمাল", "سبریمال"),  # Bengali
    ("نظر انداز نہیں کیا جا सकता", "نظر انداز نہیں کیا جا سکتا"),  # Hindi
    ("کیرالہ میں بارش", "کیرالہ میں بارش"),
    ("यह पूरा वाक्य हिंदी में है और इसे उर्दू नहीं माना जा सकता", None),  # a Hindi draft must still be rejected
])
def test_stray_indic_letters_are_respelled(text, fixed):
    from app.core.gemini_client import repair_stray_indic
    from app.publishing.publisher import _is_mostly_urdu
    assert repair_stray_indic(text) == (fixed or text)
    assert _is_mostly_urdu(repair_stray_indic(text)) is (fixed is not None)
