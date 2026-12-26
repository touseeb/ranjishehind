"""Weekly edition: binds the week's published daily stories into one PDF. No AI, no feed polling."""
from __future__ import annotations
import re
import uuid
from datetime import datetime, date, time, timedelta, timezone
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger
import pytz

from app.core.config import settings
from app.models.edition import Edition, PublishedArticle, EditionStory
from app.models.automation import AutomationRun
from app.publishing.preflight import run_preflight, PreflightResult
from app.publishing.pdf_renderer import render_edition_pdf_bytes, urdu_date
from app.publishing.storage import upload_pdf

IST = pytz.timezone("Asia/Kolkata")


def to_ist(dt: datetime) -> datetime:
    """Postgres returns UTC; SQLite returns the stored IST clock time without a zone."""
    return dt.astimezone(IST) if dt.tzinfo else dt


# Two weeks, not one: a story published after an early "Publish edition now" still reaches the next edition
EDITION_WINDOW = timedelta(days=14)
SENSITIVE_AUDIT_TAGS = ("Defamation risk", "Casualty figures", "Sensitive legal")

_INDIC_SCRIPTS = re.compile(r"[\u0900-\u0dff]")  # Devanagari..Sinhala: Gemini sometimes slips these into Urdu words


def _is_mostly_urdu(text: str | None) -> bool:
    if _INDIC_SCRIPTS.search(text or ""):
        return False
    letters = [ch for ch in (text or "") if ch.isalpha()]
    urdu = sum(1 for ch in letters if "\u0600" <= ch <= "\u06ff" or "\u0750" <= ch <= "\u077f" or "\ufb50" <= ch <= "\ufeff")
    return bool(letters) and urdu / len(letters) >= 0.6


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    short = cleaned[:80] or "news"
    return f"{short}-{uuid.uuid4().hex[:6]}"


async def get_next_edition_number(session: AsyncSession) -> int:
    result = await session.execute(select(func.max(Edition.edition_number)))
    max_num = result.scalar()
    return (max_num or 0) + 1


def _record_stage(
    run: AutomationRun | None,
    stage: str,
    status: str,
    details: str = "",
) -> None:
    if run is None:
        return
    now_iso = datetime.now(timezone.utc).isoformat()
    run.current_stage = stage
    stages = dict(run.stage_statuses or {})
    prev = dict(stages.get(stage, {}))
    if status == "running" and "started_at" not in prev:
        prev["started_at"] = now_iso
    if status in {"completed", "failed", "skipped"}:
        prev["completed_at"] = now_iso
    prev["status"] = status
    if details:
        prev["details"] = details
    stages[stage] = prev
    run.stage_statuses = stages

    logs = list(run.logs or [])
    logs.append({
        "ts": now_iso,
        "stage": stage,
        "level": "ERROR" if status == "failed" else "INFO",
        "message": details or f"Stage {stage} -> {status}",
    })
    run.logs = logs[-100:]


async def publish_weekly_edition(
    session: AsyncSession,
    publish_date: date | None = None,
    idempotency_key: str | None = None,
    run: AutomationRun | None = None,
) -> tuple[Edition | None, PreflightResult]:
    """Collect the approved stories not yet in an edition, render the PDF, store it, and publish."""
    now_ist = datetime.now(IST)
    pub_date = publish_date or now_ist.date()
    resolved_idemp_key = idempotency_key or f"weekly-edition-{pub_date.isoformat()}"

    # 0. Idempotency check: never publish a duplicate edition for the same key or publish_date
    existing_ed_res = await session.execute(
        select(Edition).where(
            (Edition.idempotency_key == resolved_idemp_key) | (Edition.publish_date_ist == pub_date)
        )
    )
    existing_edition = existing_ed_res.scalar_one_or_none()
    if existing_edition and existing_edition.status == "PUBLISHED":
        logger.info(
            f"Idempotent skip: Edition #{existing_edition.edition_number} for {pub_date} is already PUBLISHED."
        )
        _record_stage(run, "COMPLETED", "skipped", f"Edition #{existing_edition.edition_number} already published.")
        return existing_edition, PreflightResult(
            passed=True,
            checks={"idempotent_skip": True},
            failures=[],
        )

    # 1. Collect the week's stories: approved, dated before edition day, and not in an earlier edition
    _record_stage(run, "COLLECT", "running", "Collecting the week's published stories")
    edition_day = IST.localize(datetime.combine(pub_date, time.min))
    already_in_print = (
        select(EditionStory.article_id)
        .join(Edition, Edition.id == EditionStory.edition_id)
        .where(Edition.status == "PUBLISHED")
    )
    articles = list((await session.execute(
        select(PublishedArticle)
        .where(
            PublishedArticle.status == "APPROVED",
            PublishedArticle.reviewed_by_editor.is_(True),
            PublishedArticle.published_at_ist >= edition_day - EDITION_WINDOW,
            PublishedArticle.published_at_ist < edition_day,
            PublishedArticle.id.not_in(already_in_print),
        )
        .order_by(PublishedArticle.published_at_ist.desc(), PublishedArticle.created_at)
    )).scalars())
    if not articles:
        msg = "No daily stories were published this week"
        logger.warning(msg)
        _record_stage(run, "COLLECT", "failed", msg)
        return existing_edition, PreflightResult(passed=False, failures=[msg])
    _record_stage(run, "COLLECT", "completed", f"Collected {len(articles)} stories")

    # 2. Assemble the edition and run the preflight gate
    _record_stage(run, "EDITION_ASSEMBLY", "running", "Assembling the edition")
    edition = existing_edition
    if edition is None:
        edition = Edition(edition_number=await get_next_edition_number(session), publish_date_ist=pub_date)
        session.add(edition)
    edition_num = edition.edition_number
    edition.status = "DRAFT"
    edition.idempotency_key = resolved_idemp_key
    # The headlines, so the archive can list and search them
    edition.editorial_intro_urdu = "\n".join(f"• {a.headline_urdu}" for a in articles)
    edition.editorial_intro_english_brief = f"{len(articles)} stories published during the week."
    await session.flush()

    if run is not None:
        run.edition_id = edition.id

    preflight = run_preflight(edition, articles)
    if not preflight.passed:
        logger.error(f"Pre-flight gate rejected edition {edition_num}: {preflight.failures}")
        edition.status = "REJECTED_PREFLIGHT"
        await session.commit()
        _record_stage(run, "EDITION_ASSEMBLY", "failed", "; ".join(preflight.failures))
        return edition, preflight

    _record_stage(run, "EDITION_ASSEMBLY", "completed", f"Preflight passed for Edition #{edition_num}")

    # 3. Render and validate the PDF in memory
    _record_stage(run, "PDF_RENDER", "running", f"Rendering and validating PDF for Edition #{edition_num}")
    try:
        pdf_bytes, checksum = render_edition_pdf_bytes(
            edition_number=edition_num,
            publish_date=pub_date.strftime("%d/%m/%Y"),
            edariya_urdu="",
            articles=[
                {
                    "category": a.category,
                    "headline_urdu": a.headline_urdu,
                    "subheadline_urdu": a.subheadline_urdu,
                    "body_urdu": a.body_urdu,
                    "sources_cited": a.sources_cited,
                    "date": urdu_date(to_ist(a.published_at_ist)),
                }
                for a in articles
            ],
        )
    except Exception as exc:
        edition.status = "FAILED"
        await session.commit()
        _record_stage(run, "PDF_RENDER", "failed", str(exc))
        raise

    _record_stage(
        run,
        "PDF_RENDER",
        "completed",
        f"Validated PDF ({len(pdf_bytes)} bytes, SHA256 {checksum[:12]}…)",
    )

    # 4. Upload PDF to persistent object storage BEFORE marking Edition as PUBLISHED
    _record_stage(run, "PDF_UPLOAD", "running", "Uploading PDF to persistent storage")
    try:
        stored = await upload_pdf(
            pdf_bytes=pdf_bytes,
            filename=f"edition_{edition_num:04d}.pdf",
            checksum=checksum,
            max_attempts=max(settings.CRON_MAX_RETRIES, 1),
        )
    except Exception as exc:
        edition.status = "FAILED"
        await session.commit()
        _record_stage(run, "PDF_UPLOAD", "failed", str(exc))
        raise

    _record_stage(run, "PDF_UPLOAD", "completed", f"Stored at {stored.url} ({stored.provider})")

    # 5. Link stories & commit PUBLISHED edition atomically
    _record_stage(run, "PUBLISH_COMMIT", "running", "Committing published edition and archive links")
    old_links_res = await session.execute(
        select(EditionStory).where(EditionStory.edition_id == edition.id)
    )
    for old_link in old_links_res.scalars().all():
        await session.delete(old_link)
    await session.flush()

    for idx, art in enumerate(articles):
        session.add(
            EditionStory(
                edition_id=edition.id,
                article_id=art.id,
                position=idx + 1,
                section_page=1 + (idx // 4),
                is_lead_story=(idx == 0),
            )
        )

    edition.pdf_url = stored.url
    edition.pdf_checksum = stored.checksum
    edition.pdf_size_bytes = stored.size_bytes
    edition.storage_provider = stored.provider
    edition.verification_summary = {"stories_published": len(articles), "compiled_from_daily": True}
    edition.status = "PUBLISHED"
    edition.published_at_ist = now_ist

    if run is not None:
        metrics = dict(run.metrics or {})
        metrics.update({
            "edition_number": edition_num,
            "stories_published": len(articles),
            "pdf_size_bytes": stored.size_bytes,
            "pdf_checksum": stored.checksum,
            "storage_provider": stored.provider,
        })
        run.metrics = metrics

    await session.commit()
    _record_stage(
        run,
        "PUBLISH_COMMIT",
        "completed",
        f"Published Edition #{edition_num} ({stored.provider}, SHA256 {stored.checksum[:12]}…)",
    )
    logger.info(f"Successfully published Edition {edition_num} (Provider: {stored.provider}, SHA256: {stored.checksum[:12]}…)")
    return edition, preflight
