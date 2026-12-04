"""Admin dashboard, queue monitoring, source management, and manual override routes."""
from __future__ import annotations
import uuid
from datetime import datetime, date, timedelta, timezone
from pathlib import Path
from fastapi import APIRouter, Depends, Request, Form, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models.user import User
from app.models.source import Source, RawArticle
from app.models.cluster import StoryCluster
from app.models.claim import Claim, FactCheck
from app.models.edition import Edition, PublishedArticle
from app.models.subscriber import Subscriber, CorrectionReport
from app.models.automation import AutomationRun
from app.web.routes_auth import get_current_admin_user
from app.publishing.automation import (
    run_weekly_edition_job,
    run_feed_poll_job,
    retry_automation_run,
    get_next_scheduled_edition_ist,
)
from loguru import logger
import pytz

router = APIRouter(prefix="/admin", tags=["admin"])
TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
if not TEMPLATES_DIR.exists():
    TEMPLATES_DIR = Path.cwd() / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
IST = pytz.timezone("Asia/Kolkata")


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
async def admin_dashboard(
    request: Request,
    current_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Admin dashboard overview and system metrics."""
    # Compute counts
    sources_count = await db.scalar(select(func.count(Source.id))) or 0
    articles_count = await db.scalar(select(func.count(RawArticle.id))) or 0
    clusters_count = await db.scalar(select(func.count(StoryCluster.id))) or 0
    editions_count = await db.scalar(select(func.count(Edition.id))) or 0
    subscribers_count = await db.scalar(select(func.count(Subscriber.id))) or 0

    # Fetch recent clusters
    recent_clusters_res = await db.execute(
        select(StoryCluster)
        .order_by(desc(StoryCluster.last_article_at))
        .limit(10)
    )
    recent_clusters = list(recent_clusters_res.scalars().all())

    # Fetch recent editions
    recent_editions_res = await db.execute(
        select(Edition)
        .order_by(desc(Edition.edition_number))
        .limit(5)
    )
    recent_editions = list(recent_editions_res.scalars().all())

    # Fetch automation monitoring data
    recent_runs_res = await db.execute(
        select(AutomationRun)
        .order_by(desc(AutomationRun.started_at))
        .limit(10)
    )
    recent_runs = list(recent_runs_res.scalars().all())

    recent_reports = list((await db.execute(
        select(CorrectionReport).order_by(desc(CorrectionReport.created_at)).limit(10)
    )).scalars().all())

    last_success_res = await db.execute(
        select(AutomationRun)
        .where(
            AutomationRun.job_type == "WEEKLY_EDITION",
            AutomationRun.status == "SUCCEEDED",
        )
        .order_by(desc(AutomationRun.finished_at))
        .limit(1)
    )
    last_success_run = last_success_res.scalar_one_or_none()
    last_success_ist = (
        last_success_run.finished_at.astimezone(IST).strftime("%d %b %Y, %I:%M %p IST")
        if last_success_run and last_success_run.finished_at
        else "Never"
    )
    next_scheduled_ist = get_next_scheduled_edition_ist().strftime("%d %b %Y, %I:%M %p IST")

    return templates.TemplateResponse(
        request=request,
        name="admin/dashboard.html",
        context={
            "user": current_user,
            "metrics": {
                "sources": sources_count,
                "articles": articles_count,
                "clusters": clusters_count,
                "editions": editions_count,
                "subscribers": subscribers_count,
            },
            "recent_clusters": recent_clusters,
            "recent_editions": recent_editions,
            "recent_runs": recent_runs,
            "recent_reports": recent_reports,
            "last_success_ist": last_success_ist,
            "next_scheduled_ist": next_scheduled_ist,
            "ist_tz": IST,
            "now_ist": datetime.now(IST).strftime("%d %B %Y, %I:%M %p"),
        },
    )


@router.get("/sources", response_class=HTMLResponse)
async def manage_sources(
    request: Request,
    current_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """View and manage RSS/Atom ingestion sources."""
    result = await db.execute(select(Source).order_by(Source.name))
    sources = list(result.scalars().all())

    return templates.TemplateResponse(
        request=request,
        name="admin/sources.html",
        context={"user": current_user, "sources": sources},
    )


@router.post("/sources/add")
async def add_source(
    name: str = Form(...),
    base_url: str = Form(...),
    feed_url: str = Form(...),
    feed_type: str = Form("RSS"),
    current_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Add a new trusted news source."""
    new_source = Source(
        name=name.strip(),
        base_url=base_url.strip(),
        feed_url=feed_url.strip(),
        feed_type=feed_type.strip(),
        is_active=True,
    )
    db.add(new_source)
    await db.commit()
    logger.info(f"Admin {current_user.email} added new source '{name}'")
    return RedirectResponse(url="/admin/sources", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/sources/{source_id}/toggle")
async def toggle_source(
    source_id: str,
    current_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Toggle source is_active status."""
    uid = uuid.UUID(source_id)
    source = await db.get(Source, uid)
    if source:
        source.is_active = not source.is_active
        await db.commit()
        logger.info(f"Source '{source.name}' active status set to {source.is_active}")
    return RedirectResponse(url="/admin/sources", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/clusters", response_class=HTMLResponse)
async def list_clusters(
    request: Request,
    current_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Inspect story clusters and verification states."""
    result = await db.execute(
        select(StoryCluster)
        .order_by(desc(StoryCluster.last_article_at))
        .limit(50)
    )
    clusters = list(result.scalars().all())

    return templates.TemplateResponse(
        request=request,
        name="admin/clusters.html",
        context={"user": current_user, "clusters": clusters},
    )


@router.post("/trigger-poll")
async def trigger_ingestion_poll(
    current_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Manually trigger RSS feed polling."""
    logger.info(f"Admin {current_user.email} triggered manual feed poll.")
    await run_feed_poll_job(db, trigger_source="ADMIN_MANUAL")
    return RedirectResponse(url="/admin", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/publish-now")
async def trigger_manual_publish(
    current_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Manually trigger the weekly edition publication pipeline."""
    logger.info(f"Admin {current_user.email} triggered immediate edition publication.")
    # Publish the upcoming Sunday's edition (today if it's Sunday), sharing the scheduled run's key so the
    # Sunday cron skips it instead of printing a near-duplicate edition a day later.
    today_ist = datetime.now(IST).date()
    edition_date = today_ist + timedelta(days=(6 - today_ist.weekday()) % 7)
    result = await run_weekly_edition_job(
        session=db,
        trigger_source="ADMIN_MANUAL",
        publish_date=edition_date,
        idempotency_key=f"weekly-edition-{edition_date.isoformat()}",
        force_retry=True,
        poll_feeds=True,
    )
    if result.get("status") == "published":
        logger.info(f"Immediate publish successful: Edition #{result.get('edition_number')}")
    else:
        logger.error(f"Immediate publish did not complete: {result}")
    return RedirectResponse(url="/admin", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/jobs/{run_id}/retry")
async def retry_failed_job(
    run_id: str,
    current_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Manually retry a failed or pending-review automation run."""
    logger.info(f"Admin {current_user.email} triggered retry for automation run {run_id}.")
    await retry_automation_run(db, uuid.UUID(run_id), trigger_source="ADMIN_RETRY")
    return RedirectResponse(url="/admin", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/articles", response_class=HTMLResponse)
async def list_articles_desk(
    request: Request,
    current_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """List all candidate and published articles for human editorial review."""
    result = await db.execute(
        select(PublishedArticle)
        .order_by(desc(PublishedArticle.updated_at_ist))
        .limit(100)
    )
    articles = list(result.scalars().all())

    return templates.TemplateResponse(
        request=request,
        name="admin/articles.html",
        context={"user": current_user, "articles": articles},
    )


@router.get("/articles/{article_id}/edit", response_class=HTMLResponse)
async def edit_article_view(
    request: Request,
    article_id: str,
    current_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Display article editor interface for human review and revision."""
    uid = uuid.UUID(article_id)
    article = await db.get(PublishedArticle, uid)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    return templates.TemplateResponse(
        request=request,
        name="admin/article_edit.html",
        context={"user": current_user, "article": article},
    )


@router.post("/articles/{article_id}/edit")
async def update_article_content(
    article_id: str,
    headline_urdu: str = Form(...),
    subheadline_urdu: str = Form(""),
    body_urdu: str = Form(...),
    english_summary: str = Form(...),
    category: str = Form(...),
    status: str = Form("APPROVED"),
    editor_notes: str = Form(""),
    current_user: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Persist human editorial revisions and approval status."""
    uid = uuid.UUID(article_id)
    article = await db.get(PublishedArticle, uid)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    article.headline_urdu = headline_urdu.strip()
    article.subheadline_urdu = subheadline_urdu.strip() if subheadline_urdu else None
    article.body_urdu = body_urdu.strip()
    article.english_summary = english_summary.strip()
    article.category = category.strip()
    article.status = status.strip()
    article.editor_notes = editor_notes.strip() if editor_notes else None
    article.reviewed_by_editor = True
    article.updated_at_ist = datetime.now(timezone.utc)

    await db.commit()
    logger.info(f"Article '{article.slug}' updated by human editor {current_user.email} (Status: {article.status})")

    return RedirectResponse(url="/admin/articles", status_code=303)
