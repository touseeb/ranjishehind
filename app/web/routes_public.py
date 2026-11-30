"""Public reader web routes for Ranjish-e-Hind."""
from __future__ import annotations
import uuid
from datetime import datetime, timezone
from pathlib import Path
from fastapi import APIRouter, Depends, Request, Form, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models.edition import Edition, PublishedArticle, EditionStory
from app.models.cluster import StoryCluster
from app.models.claim import Claim
from app.models.subscriber import Subscriber, Correction
from loguru import logger
import pytz

router = APIRouter(tags=["public"])
TEMPLATES_DIR = Path(__file__).parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
IST = pytz.timezone("Asia/Kolkata")


@router.get("/", response_class=HTMLResponse)
async def home_broadsheet(request: Request, db: AsyncSession = Depends(get_db)):
    """Render the latest published broadsheet edition."""
    # Find latest published edition
    result = await db.execute(
        select(Edition)
        .where(Edition.status == "PUBLISHED")
        .order_by(desc(Edition.edition_number))
        .limit(1)
    )
    edition = result.scalar_one_or_none()

    articles = []
    if edition:
        links_res = await db.execute(
            select(EditionStory)
            .where(EditionStory.edition_id == edition.id)
            .options(selectinload(EditionStory.article))
            .order_by(EditionStory.position.asc())
        )
        links = links_res.scalars().all()
        articles = [link.article for link in links if link.article]

    return templates.TemplateResponse(
        request=request,
        name="public/index.html",
        context={"edition": edition, "articles": articles},
    )


@router.get("/edition/{edition_number}", response_class=HTMLResponse)
async def view_edition(edition_number: int, request: Request, db: AsyncSession = Depends(get_db)):
    """Render a specific historical edition broadsheet."""
    result = await db.execute(
        select(Edition).where(Edition.edition_number == edition_number)
    )
    edition = result.scalar_one_or_none()
    if not edition:
        raise HTTPException(status_code=404, detail="Edition not found")

    links_res = await db.execute(
        select(EditionStory)
        .where(EditionStory.edition_id == edition.id)
        .options(selectinload(EditionStory.article))
        .order_by(EditionStory.position.asc())
    )
    links = links_res.scalars().all()
    articles = [link.article for link in links if link.article]

    return templates.TemplateResponse(
        request=request,
        name="public/index.html",
        context={"edition": edition, "articles": articles},
    )


@router.get("/article/{slug}", response_class=HTMLResponse)
async def view_article(slug: str, request: Request, db: AsyncSession = Depends(get_db)):
    """Render single article reading view with evidence and fact-checks."""
    result = await db.execute(
        select(PublishedArticle).where(PublishedArticle.slug == slug)
    )
    article = result.scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    # Increment view count
    article.view_count += 1
    await db.commit()

    # Load claims for this cluster
    claims_res = await db.execute(
        select(Claim).where(Claim.cluster_id == article.cluster_id)
    )
    claims = list(claims_res.scalars().all())

    return templates.TemplateResponse(
        request=request,
        name="public/article.html",
        context={"article": article, "claims": claims},
    )


@router.get("/archive", response_class=HTMLResponse)
async def view_archive(
    request: Request,
    q: str | None = None,
    category: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Search and browse historical editions."""
    stmt = (
        select(Edition)
        .where(Edition.status == "PUBLISHED")
        .order_by(desc(Edition.edition_number))
    )
    if q:
        stmt = stmt.where(
            or_(
                Edition.editorial_intro_urdu.ilike(f"%{q}%"),
                Edition.editorial_intro_english_brief.ilike(f"%{q}%"),
            )
        )
    result = await db.execute(stmt)
    editions = list(result.scalars().all())

    return templates.TemplateResponse(
        request=request,
        name="public/archive.html",
        context={
            "editions": editions,
            "query": q,
            "selected_cat": category,
        },
    )


@router.get("/corrections", response_class=HTMLResponse)
async def view_corrections(
    request: Request,
    report: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Transparent corrections ledger."""
    result = await db.execute(
        select(Correction)
        .options(selectinload(Correction.article))
        .order_by(desc(Correction.announced_at_ist))
    )
    corrections = list(result.scalars().all())

    return templates.TemplateResponse(
        request=request,
        name="public/corrections.html",
        context={"corrections": corrections, "article_ref": report},
    )


@router.post("/corrections/submit", response_class=HTMLResponse)
async def submit_correction(
    request: Request,
    article_ref: str = Form(...),
    evidence: str = Form(...),
    reporter_name: str | None = Form(None),
    reporter_email: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    """Receive public factual correction report."""
    logger.info(
        f"Correction submitted by {reporter_email} for '{article_ref}': {evidence[:100]}..."
    )
    return templates.TemplateResponse(
        request=request,
        name="public/corrections.html",
        context={
            "corrections": [],
            "message": "Thank you. Your factual review request has been logged and assigned to the editorial verification desk.",
        },
    )


@router.get("/subscribe", response_class=HTMLResponse)
async def subscribe_page(request: Request):
    """Subscriber signup page."""
    return templates.TemplateResponse(request=request, name="public/subscribe.html")


@router.post("/subscribe", response_class=HTMLResponse)
async def handle_subscription(
    request: Request,
    email: str | None = Form(None),
    whatsapp_number: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
):
    """Create or reactivate reader subscription."""
    if not email and not whatsapp_number:
        return templates.TemplateResponse(
            request=request,
            name="public/subscribe.html",
            context={"message": "Please provide an email address or WhatsApp number."},
        )

    # Clean inputs
    email_clean = email.strip().lower() if email else None
    phone_clean = whatsapp_number.strip() if whatsapp_number else None

    # Check if subscriber already exists
    existing = None
    if email_clean:
        res = await db.execute(select(Subscriber).where(Subscriber.email == email_clean))
        existing = res.scalar_one_or_none()
    if not existing and phone_clean:
        res = await db.execute(select(Subscriber).where(Subscriber.whatsapp_number == phone_clean))
        existing = res.scalar_one_or_none()

    if existing:
        existing.is_active = True
        existing.is_confirmed = True
        await db.commit()
        msg = "Your subscription is active! You will receive upcoming editions."
    else:
        new_sub = Subscriber(
            email=email_clean,
            whatsapp_number=phone_clean,
            channel="WHATSAPP" if (phone_clean and not email_clean) else "EMAIL",
            is_confirmed=True,
            is_active=True,
        )
        db.add(new_sub)
        await db.commit()
        msg = "Successfully subscribed to Ranjish-e-Hind weekly delivery."

    return templates.TemplateResponse(
        request=request,
        name="public/subscribe.html",
        context={"message": msg},
    )
