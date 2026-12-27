"""Public reader web routes for Ranjish-e-Hind."""
from __future__ import annotations
import hashlib
import uuid
from datetime import datetime, timedelta
from email.utils import format_datetime
from xml.sax.saxutils import escape
from pathlib import Path
from fastapi import APIRouter, Depends, Request, Form, HTTPException, status, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import get_db
from app.publishing.pdf_renderer import urdu_date
from app.publishing.publisher import IST, to_ist
from app.models.edition import Edition, PublishedArticle, EditionStory
from app.models.cluster import StoryCluster
from app.models.claim import Claim
from app.models.subscriber import Correction, CorrectionReport
from app.web.photos import OTHER, PHOTOS, photos_for
from loguru import logger
from markupsafe import Markup

router = APIRouter(tags=["public"])
TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
if not TEMPLATES_DIR.exists():
    TEMPLATES_DIR = Path.cwd() / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
STATIC_DIR = TEMPLATES_DIR.parent / "static"
SITE_URL = settings.SITE_URL.rstrip("/")
# Changes whenever the CSS or JS changes, so browsers can keep each version for a year
templates.env.globals["asset_version"] = hashlib.sha256(
    b"".join((STATIC_DIR / f).read_bytes() for f in ("css/styles.css", "js/site.js"))
).hexdigest()[:10]


templates.env.filters["ist"] = to_ist
templates.env.filters["urdu_date"] = lambda d: urdu_date(to_ist(d) if isinstance(d, datetime) else d)
templates.env.globals["site_url"] = SITE_URL
# Chrome drops letters when a Nastaliq line breaks between two words this font kerns together, so each word stands alone
templates.env.filters["words"] = lambda s: Markup(" ").join(Markup('<span class="w">{}</span>').format(w) for w in s.split())
templates.env.globals["photos_for"] = photos_for
templates.env.globals["all_photos"] = [*PHOTOS, OTHER]


def iso_ist(dt: datetime) -> str:
    local = to_ist(dt)
    return (local if local.tzinfo else IST.localize(local)).isoformat(timespec="seconds")


templates.env.filters["iso"] = iso_ist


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

    recent = list((await db.execute(
        select(PublishedArticle)
        .where(PublishedArticle.category == "KERALA", PublishedArticle.status == "APPROVED")
        .order_by(desc(PublishedArticle.published_at_ist), PublishedArticle.created_at)
        .limit(10)
    )).scalars())
    latest_day = to_ist(recent[0].published_at_ist).date() if recent else None
    daily = [a for a in recent if to_ist(a.published_at_ist).date() == latest_day][:4]
    earlier = [a for a in recent if a not in daily]

    articles = []
    if edition and not daily:  # with daily news on the page, the edition is one link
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
        context={"edition": edition, "articles": articles, "daily": daily, "earlier": earlier},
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

    more = list((await db.execute(
        select(PublishedArticle)
        .where(PublishedArticle.status == "APPROVED", PublishedArticle.id != article.id)
        .order_by(desc(PublishedArticle.published_at_ist))
        .limit(4)
    )).scalars())

    return templates.TemplateResponse(
        request=request,
        name="public/article.html",
        context={"article": article, "claims": claims, "more": more},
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
            "message": "Thank you. Your report has been saved." if submitted else None,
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


@router.get("/about", response_class=HTMLResponse)
async def about(request: Request):
    """Who runs the paper and how stories are chosen and written."""
    return templates.TemplateResponse(request=request, name="public/about.html")


@router.get("/robots.txt", response_class=Response)
async def robots_txt():
    """Search engine crawler rules."""
    return Response(f"User-agent: *\nAllow: /\nDisallow: /api/\n\nSitemap: {SITE_URL}/sitemap.xml\n", media_type="text/plain")


@router.get("/sitemap.xml", response_class=Response)
async def sitemap_xml(db: AsyncSession = Depends(get_db)):
    """Every public page, with Google News tags on stories from the last two days (the most Google News accepts)."""
    articles = (await db.execute(
        select(PublishedArticle.slug, PublishedArticle.headline_urdu, PublishedArticle.published_at_ist, PublishedArticle.updated_at_ist)
        .where(PublishedArticle.status == "APPROVED")
        .order_by(desc(PublishedArticle.published_at_ist))
        .limit(45000)  # a sitemap may list 50,000 addresses
    )).all()
    editions = (await db.execute(
        select(Edition.edition_number, Edition.publish_date_ist)
        .where(Edition.status == "PUBLISHED")
        .order_by(desc(Edition.edition_number))
    )).all()

    def entry(path: str, lastmod: str | None = None, extra: str = "") -> str:
        return f"<url><loc>{SITE_URL}{path}</loc>{f'<lastmod>{lastmod}</lastmod>' if lastmod else ''}{extra}</url>"

    fresh_after = (datetime.now(IST) - timedelta(days=2)).isoformat(timespec="seconds")
    urls = [
        entry("/", iso_ist(articles[0].published_at_ist) if articles else None),
        entry("/archive", editions[0].publish_date_ist.isoformat() if editions else None),
        entry("/corrections"),
        entry("/about"),
    ]
    urls += [entry(f"/edition/{number}", day.isoformat()) for number, day in editions]
    for a in articles:
        published = iso_ist(a.published_at_ist)
        news = (
            "<news:news><news:publication><news:name>Ranjish-e-Hind</news:name><news:language>ur</news:language></news:publication>"
            f"<news:publication_date>{published}</news:publication_date><news:title>{escape(a.headline_urdu)}</news:title></news:news>"
        ) if published >= fresh_after else ""
        urls.append(entry(f"/article/{a.slug}", iso_ist(a.updated_at_ist), news))
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
        ' xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">\n' + "\n".join(urls) + "\n</urlset>"
    )
    return Response(xml, media_type="application/xml")


@router.get("/feed.xml", response_class=Response)
async def rss_feed(db: AsyncSession = Depends(get_db)):
    """RSS feed of the latest stories, for news apps and search engines."""
    articles = (await db.execute(
        select(PublishedArticle)
        .where(PublishedArticle.status == "APPROVED")
        .order_by(desc(PublishedArticle.published_at_ist))
        .limit(30)
    )).scalars()
    items = "\n".join(
        f"<item><title>{escape(a.headline_urdu)}</title><link>{SITE_URL}/article/{a.slug}</link>"
        f"<guid>{SITE_URL}/article/{a.slug}</guid><description>{escape(a.subheadline_urdu or a.headline_urdu)}</description>"
        f"<pubDate>{format_datetime(datetime.fromisoformat(iso_ist(a.published_at_ist)))}</pubDate></item>"
        for a in articles
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
        f"<title>رنجشِ ہند</title><link>{SITE_URL}/</link><description>کیرالہ کی خبریں روزانہ اردو میں</description><language>ur</language>"
        f'<atom:link href="{SITE_URL}/feed.xml" rel="self" type="application/rss+xml"/>\n{items}\n</channel></rss>'
    )
    return Response(xml, media_type="application/rss+xml")
