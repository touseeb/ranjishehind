"""Public reader web routes for Ranjish-e-Hind."""
from __future__ import annotations
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from fastapi import APIRouter, Depends, Request, Form, HTTPException, status, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.models.edition import Edition, PublishedArticle, EditionStory
from app.models.cluster import StoryCluster
from app.models.claim import Claim
from app.models.subscriber import Subscriber, Correction, CorrectionReport
from loguru import logger
import pytz

router = APIRouter(tags=["public"])
TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
if not TEMPLATES_DIR.exists():
    TEMPLATES_DIR = Path.cwd() / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
IST = pytz.timezone("Asia/Kolkata")
# E.164, the form WhatsApp needs: a plus, the country code, then the number, 8 to 15 digits in all
WHATSAPP_NUMBER = re.compile(r"\+[1-9]\d{7,14}")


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
        select(Edition).where(
            Edition.edition_number == edition_number,
            Edition.status == "PUBLISHED",
        )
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
        select(PublishedArticle).where(
            PublishedArticle.slug == slug,
            PublishedArticle.status == "APPROVED",
        )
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
    submitted: bool = False,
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
        context={
            "corrections": corrections,
            "article_ref": report,
            "message": "Thank you. Your review request has been sent to the editorial desk." if submitted else None,
        },
    )


@router.post("/corrections/submit")
async def submit_correction(
    article_ref: str = Form(..., max_length=500),
    evidence: str = Form(..., max_length=10000),
    reporter_name: str | None = Form(None, max_length=200),
    reporter_email: str = Form(..., max_length=255),
    db: AsyncSession = Depends(get_db),
):
    """Store a public factual correction report for editorial review."""
    db.add(CorrectionReport(
        article_ref=article_ref.strip(),
        evidence=evidence.strip(),
        reporter_name=(reporter_name or "").strip() or None,
        reporter_email=reporter_email.strip().lower(),
    ))
    await db.commit()
    logger.info(f"Correction report received for '{article_ref[:100]}'")
    return RedirectResponse(url="/corrections?submitted=true", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/subscribe", response_class=HTMLResponse)
async def subscribe_page(request: Request):
    """Subscriber signup page."""
    return templates.TemplateResponse(request=request, name="public/subscribe.html")


@router.post("/subscribe", response_class=HTMLResponse)
async def handle_subscription(
    request: Request,
    email: str | None = Form(None, max_length=255),
    whatsapp_number: str | None = Form(None, max_length=40),
    db: AsyncSession = Depends(get_db),
):
    """Create or reactivate reader subscription."""
    email_clean = (email or "").strip().lower() or None
    # Spaces, dashes and brackets are only formatting, so "+91 98765-43210" and "+919876543210" are one reader
    phone_clean = re.sub(r"[\s().-]", "", whatsapp_number or "") or None
    if phone_clean and phone_clean.startswith("00"):
        phone_clean = "+" + phone_clean[2:]

    error = None
    if not email_clean and not phone_clean:
        error = "Please provide an email address or WhatsApp number."
    elif phone_clean and not WHATSAPP_NUMBER.fullmatch(phone_clean):
        error = "Enter the WhatsApp number with its country code, for example +91 98765 43210."
    if error:
        return templates.TemplateResponse(
            request=request,
            name="public/subscribe.html",
            context={"message": error, "error": True, "email": email, "whatsapp_number": whatsapp_number},
            status_code=400,
        )

    # Check if subscriber already exists
    existing = None
    if email_clean:
        res = await db.execute(select(Subscriber).where(Subscriber.email == email_clean))
        existing = res.scalar_one_or_none()
    if not existing and phone_clean:
        res = await db.execute(select(Subscriber).where(Subscriber.whatsapp_number == phone_clean))
        existing = res.scalar_one_or_none()

    if existing:
        if not existing.is_active:
            existing.is_active = True
            # Anyone can submit this form, so a re-subscribed address must be confirmed again by its owner.
            existing.is_confirmed = False
            await db.commit()
        msg = "Your subscription is active. You will receive upcoming editions."
    else:
        new_sub = Subscriber(
            email=email_clean,
            whatsapp_number=phone_clean,
            channel="WHATSAPP" if (phone_clean and not email_clean) else "EMAIL",
            is_confirmed=False,  # confirmation must come from the address owner before any delivery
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


@router.get("/robots.txt", response_class=Response)
async def robots_txt(request: Request):
    """Generate search engine crawler rules."""
    base_url = str(request.base_url).rstrip("/")
    content = f"""User-agent: *
Allow: /
Disallow: /admin
Disallow: /api/

Sitemap: {base_url}/sitemap.xml
"""
    return Response(content=content, media_type="text/plain")


@router.get("/sitemap.xml", response_class=Response)
async def sitemap_xml(request: Request, db: AsyncSession = Depends(get_db)):
    """Generate dynamic XML sitemap for Google and search crawlers."""
    base_url = str(request.base_url).rstrip("/")
    
    # Fetch published articles
    res = await db.execute(
        select(PublishedArticle.slug, PublishedArticle.updated_at_ist)
        .where(PublishedArticle.status == "APPROVED")
        .order_by(desc(PublishedArticle.updated_at_ist))
        .limit(500)
    )
    articles = res.all()
    
    # Fetch editions
    ed_res = await db.execute(
        select(Edition.edition_number, Edition.publish_date_ist)
        .where(Edition.status == "PUBLISHED")
        .order_by(desc(Edition.edition_number))
    )
    editions = ed_res.all()

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    xml_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        f'  <url><loc>{base_url}/</loc><lastmod>{now_str}</lastmod><changefreq>hourly</changefreq><priority>1.0</priority></url>',
        f'  <url><loc>{base_url}/archive</loc><lastmod>{now_str}</lastmod><changefreq>daily</changefreq><priority>0.8</priority></url>',
        f'  <url><loc>{base_url}/corrections</loc><lastmod>{now_str}</lastmod><changefreq>weekly</changefreq><priority>0.5</priority></url>',
        f'  <url><loc>{base_url}/subscribe</loc><lastmod>{now_str}</lastmod><changefreq>monthly</changefreq><priority>0.6</priority></url>',
    ]

    for ed_num, pub_date in editions:
        d_str = pub_date.strftime("%Y-%m-%d") if pub_date else now_str
        xml_lines.append(
            f'  <url><loc>{base_url}/edition/{ed_num}</loc><lastmod>{d_str}</lastmod><changefreq>weekly</changefreq><priority>0.9</priority></url>'
        )

    for slug, updated_at in articles:
        d_str = updated_at.strftime("%Y-%m-%d") if updated_at else now_str
        xml_lines.append(
            f'  <url><loc>{base_url}/article/{slug}</loc><lastmod>{d_str}</lastmod><changefreq>monthly</changefreq><priority>0.7</priority></url>'
        )

    xml_lines.append('</urlset>')
    return Response(content="\n".join(xml_lines), media_type="application/xml")
