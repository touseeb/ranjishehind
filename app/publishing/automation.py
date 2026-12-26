"""Automated job orchestration, idempotency locking, schedule tracking, and recovery."""
from __future__ import annotations
import uuid
from datetime import datetime, date, timedelta, timezone
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger
import pytz

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.automation import AutomationRun
from app.models.edition import Edition
from app.ingestion.feed_poller import poll_all_active_sources
from app.publishing.publisher import publish_weekly_edition, _record_stage

IST = pytz.timezone("Asia/Kolkata")
RUNNING_LOCK_TTL = timedelta(minutes=15)


def get_week_sunday_ist(reference_ist: datetime | None = None) -> date:
    """Return the Sunday IST edition date for the current Sun-Sat publication week."""
    now_ist = reference_ist or datetime.now(IST)
    days_since_sunday = (now_ist.weekday() + 1) % 7
    return (now_ist - timedelta(days=days_since_sunday)).date()


def get_next_scheduled_edition_ist(reference_ist: datetime | None = None) -> datetime:
    """Return the next scheduled weekly publication timestamp (Sunday 05:00 AM IST)."""
    now_ist = reference_ist or datetime.now(IST)
    days_ahead = (6 - now_ist.weekday()) % 7
    candidate = now_ist.replace(hour=5, minute=0, second=0, microsecond=0) + timedelta(days=days_ahead)
    if candidate <= now_ist:
        candidate += timedelta(days=7)
    return candidate


async def run_weekly_edition_job(
    session: AsyncSession,
    trigger_source: str = "VERCEL_CRON",
    publish_date: date | None = None,
    idempotency_key: str | None = None,
    force_retry: bool = False,
    poll_feeds: bool = True,
) -> dict:
    """Execute or safely resume the idempotent weekly edition job with persistent monitoring."""
    now_utc = datetime.now(timezone.utc)
    now_ist = datetime.now(IST)
    target_date = publish_date or get_week_sunday_ist(now_ist)
    resolved_key = idempotency_key or f"weekly-edition-{target_date.isoformat()}"
    next_run_utc = get_next_scheduled_edition_ist(now_ist).astimezone(timezone.utc)

    # Check existing AutomationRun for idempotency / concurrency / retry
    existing_res = await session.execute(
        select(AutomationRun).where(AutomationRun.idempotency_key == resolved_key)
    )
    run = existing_res.scalar_one_or_none()

    if run is not None:
        if run.status == "SUCCEEDED":
            return {
                "status": "skipped_duplicate",
                "run_id": str(run.id),
                "idempotency_key": resolved_key,
                "edition_id": str(run.edition_id) if run.edition_id else None,
                "message": "Weekly edition already published for this idempotency key.",
            }

        started = run.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if run.status == "RUNNING" and (now_utc - started) < RUNNING_LOCK_TTL:
            return {
                "status": "skipped_in_progress",
                "run_id": str(run.id),
                "idempotency_key": resolved_key,
                "message": "Weekly edition job is currently running.",
            }

        if not force_retry and run.attempt_count >= run.max_attempts:
            return {
                "status": "max_retries_exceeded",
                "run_id": str(run.id),
                "idempotency_key": resolved_key,
                "attempt_count": run.attempt_count,
                "message": "Maximum automatic retry attempts reached; trigger manual retry from Admin.",
            }

        run.attempt_count += 1
        run.status = "RUNNING"
        run.trigger_source = trigger_source
        run.error_message = None
        run.error_stage = None
        run.finished_at = None
        run.started_at = now_utc
        run.next_scheduled_at = next_run_utc
        _record_stage(run, "RETRY", "running", f"Attempt {run.attempt_count}/{run.max_attempts} via {trigger_source}")
        await session.commit()
    else:
        run = AutomationRun(
            job_type="WEEKLY_EDITION",
            idempotency_key=resolved_key,
            status="RUNNING",
            trigger_source=trigger_source,
            current_stage="INIT",
            max_attempts=max(settings.CRON_MAX_RETRIES, 1),
            started_at=now_utc,
            next_scheduled_at=next_run_utc,
        )
        _record_stage(run, "INIT", "completed", f"Started via {trigger_source} for {target_date}")
        session.add(run)
        await session.commit()

    run_id = run.id

    try:
        edition, preflight = await publish_weekly_edition(
            session=session,
            publish_date=target_date,
            idempotency_key=resolved_key,
            run=run,
            poll_feeds=poll_feeds,
        )

        if preflight.passed and edition and edition.status == "PUBLISHED":
            run.status = "SUCCEEDED"
            run.edition_id = edition.id
            run.current_stage = "COMPLETED"
            run.finished_at = datetime.now(timezone.utc)
            await session.commit()
            return {
                "status": "published",
                "run_id": str(run.id),
                "idempotency_key": resolved_key,
                "edition_id": str(edition.id),
                "edition_number": edition.edition_number,
                "pdf_url": edition.pdf_url,
                "pdf_checksum": edition.pdf_checksum,
            }

        # Preflight rejection or pending human review
        if edition and edition.status == "PENDING_REVIEW":
            run.status = "PENDING_REVIEW"
        else:
            run.status = "FAILED"
            run.error_stage = run.current_stage
            run.error_message = "; ".join(preflight.failures) if preflight.failures else "Preflight rejected"

        run.finished_at = datetime.now(timezone.utc)
        await session.commit()
        return {
            "status": run.status.lower(),
            "run_id": str(run.id),
            "idempotency_key": resolved_key,
            "edition_id": str(edition.id) if edition else None,
            "failures": preflight.failures,
        }

    except Exception as exc:
        logger.error(f"Weekly edition job failed at stage {run.current_stage}: {exc}")
        failed_stage = run.current_stage
        await session.rollback()

        # Persist failure state cleanly in a fresh transaction
        async with AsyncSessionLocal() as err_session:
            err_run = await err_session.get(AutomationRun, run_id)
            if err_run:
                err_run.status = "FAILED"
                err_run.error_stage = failed_stage
                err_run.error_message = str(exc)[:2000]
                err_run.finished_at = datetime.now(timezone.utc)
                _record_stage(err_run, failed_stage, "failed", str(exc)[:500])
                await err_session.commit()

        return {
            "status": "failed",
            "run_id": str(run_id),
            "idempotency_key": resolved_key,
            "error_stage": failed_stage,
            "error": str(exc),
        }


async def run_feed_poll_job(
    session: AsyncSession,
    trigger_source: str = "VERCEL_CRON",
) -> dict:
    """Execute an audited RSS/Atom ingestion job and record execution history."""
    now_utc = datetime.now(timezone.utc)
    now_ist = datetime.now(IST)
    # 15-minute idempotency bucket prevents rapid duplicate cron invocations
    bucket = now_utc.strftime("%Y%m%d-%H") + f"-{now_utc.minute // 15}"
    key = f"feed-poll-{bucket}"

    existing = (
        await session.execute(select(AutomationRun).where(AutomationRun.idempotency_key == key))
    ).scalar_one_or_none()
    if existing and existing.status == "SUCCEEDED":
        return {
            "status": "skipped_duplicate",
            "run_id": str(existing.id),
            "idempotency_key": key,
        }

    if existing is None:
        run = AutomationRun(
            job_type="FEED_POLL",
            idempotency_key=key,
            status="RUNNING",
            trigger_source=trigger_source,
            current_stage="DISCOVERY",
            started_at=now_utc,
            next_scheduled_at=get_next_scheduled_edition_ist(now_ist).astimezone(timezone.utc),
        )
        session.add(run)
        await session.commit()
    else:
        run = existing
        run.status = "RUNNING"
        run.attempt_count += 1
        await session.commit()

    run_id = run.id
    try:
        ingested = await poll_all_active_sources(session)
        run.status = "SUCCEEDED"
        run.current_stage = "COMPLETED"
        run.metrics = {"articles_ingested": ingested}
        run.finished_at = datetime.now(timezone.utc)
        _record_stage(run, "DISCOVERY", "completed", f"Ingested {ingested} new articles")
        await session.commit()
        return {
            "status": "succeeded",
            "run_id": str(run.id),
            "idempotency_key": key,
            "articles_ingested": ingested,
        }
    except Exception as exc:
        await session.rollback()
        async with AsyncSessionLocal() as err_session:
            err_run = await err_session.get(AutomationRun, run_id)
            if err_run:
                err_run.status = "FAILED"
                err_run.error_stage = "DISCOVERY"
                err_run.error_message = str(exc)[:2000]
                err_run.finished_at = datetime.now(timezone.utc)
                await err_session.commit()
        return {
            "status": "failed",
            "run_id": str(run_id),
            "idempotency_key": key,
            "error": str(exc),
        }


async def retry_automation_run(
    session: AsyncSession,
    run_id: uuid.UUID,
    trigger_source: str = "ADMIN_RETRY",
) -> dict:
    """Manually retry a failed or pending-review AutomationRun."""
    run = await session.get(AutomationRun, run_id)
    if not run:
        return {"status": "not_found"}

    if run.job_type == "WEEKLY_EDITION":
        # Derive target_date from idempotency_key if formatted as weekly-edition-YYYY-MM-DD
        target_date = None
        if run.idempotency_key.startswith("weekly-edition-"):
            try:
                target_date = date.fromisoformat(run.idempotency_key.removeprefix("weekly-edition-"))
            except ValueError:
                target_date = None
        return await run_weekly_edition_job(
            session=session,
            trigger_source=trigger_source,
            publish_date=target_date,
            idempotency_key=run.idempotency_key,
            force_retry=True,
            poll_feeds=True,
        )

    if run.job_type == "FEED_POLL":
        return await run_feed_poll_job(session=session, trigger_source=trigger_source)

    if run.job_type == "DAILY_KERALA":
        from app.publishing.daily import run_daily_kerala_job
        return await run_daily_kerala_job(session=session, trigger_source=trigger_source)

    return {"status": "unsupported_job_type", "job_type": run.job_type}
