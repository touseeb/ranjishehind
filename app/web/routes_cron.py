"""Protected Vercel Cron endpoints for scheduled ingestion, weekly publishing, and retry."""
from __future__ import annotations
import hmac
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.models.automation import AutomationRun
from app.publishing.daily import run_daily_kerala_job
from app.publishing.automation import (
    RUNNING_LOCK_TTL,
    get_week_sunday_ist,
    run_weekly_edition_job,
    run_feed_poll_job,
    retry_automation_run,
)

router = APIRouter(prefix="/api/cron", tags=["cron"])


def verify_cron_secret(request: Request) -> None:
    """Authenticate Vercel Cron or external scheduler requests using CRON_SECRET."""
    expected = (settings.CRON_SECRET or "").strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CRON_SECRET is not configured.",
        )

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authorization token.",
        )

    provided = auth_header[len("Bearer "):].strip()
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid cron authorization token.",
        )


def _needs_retry(run: AutomationRun) -> bool:
    """A failed run, or one stuck RUNNING past its lock (the serverless request was killed), with attempts left."""
    started = run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=timezone.utc)
    stalled = run.status == "RUNNING" and datetime.now(timezone.utc) - started > RUNNING_LOCK_TTL
    return (run.status == "FAILED" or stalled) and run.attempt_count < run.max_attempts


@router.api_route("/weekly-edition", methods=["GET", "POST"])
async def cron_weekly_edition(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Trigger idempotent weekly edition discovery, research, verification, PDF upload, and publishing."""
    verify_cron_secret(request)
    result = await run_weekly_edition_job(
        session=db,
        trigger_source="VERCEL_CRON",
        poll_feeds=True,
    )
    http_status = 500 if result.get("status") == "failed" else 200
    return JSONResponse(content=result, status_code=http_status)


@router.api_route("/daily-kerala", methods=["GET", "POST"])
async def cron_daily_kerala(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Publish today's Kerala stories; the evening call tops up a short or failed morning run."""
    verify_cron_secret(request)
    result = await run_daily_kerala_job(session=db)
    return JSONResponse(content=result, status_code=500 if result["status"] == "failed" else 200)


@router.api_route("/poll-feeds", methods=["GET", "POST"])
async def cron_poll_feeds(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Trigger RSS/Atom source polling and story clustering."""
    verify_cron_secret(request)
    result = await run_feed_poll_job(session=db, trigger_source="VERCEL_CRON")

    # Unattended recovery: if this week's edition failed (e.g. too few verified stories at 05:00 Sunday),
    # retry it after each daily poll until it publishes or exhausts its attempts.
    week_key = f"weekly-edition-{get_week_sunday_ist().isoformat()}"
    edition_run = (
        await db.execute(select(AutomationRun).where(AutomationRun.idempotency_key == week_key))
    ).scalar_one_or_none()
    if edition_run and _needs_retry(edition_run):
        result["edition_retry"] = await retry_automation_run(
            session=db, run_id=edition_run.id, trigger_source="VERCEL_CRON_RETRY"
        )

    http_status = 500 if result.get("status") == "failed" else 200
    return JSONResponse(content=result, status_code=http_status)


@router.api_route("/retry-failed", methods=["GET", "POST"])
async def cron_retry_failed(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Safely resume the most recent failed automation run if within retry budget."""
    verify_cron_secret(request)
    res = await db.execute(
        select(AutomationRun)
        .where(
            AutomationRun.status == "FAILED",
            AutomationRun.attempt_count < AutomationRun.max_attempts,
        )
        .order_by(desc(AutomationRun.started_at))
        .limit(1)
    )
    failed_run = res.scalar_one_or_none()
    if not failed_run:
        return JSONResponse(content={"status": "no_failed_runs"}, status_code=200)

    result = await retry_automation_run(
        session=db,
        run_id=failed_run.id,
        trigger_source="VERCEL_CRON_RETRY",
    )
    http_status = 500 if result.get("status") == "failed" else 200
    return JSONResponse(content=result, status_code=http_status)
