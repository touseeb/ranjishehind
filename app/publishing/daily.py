"""Daily Kerala desk: up to four Kerala stories a day in Urdu, each reported by two or more outlets."""
from __future__ import annotations
import asyncio
import re
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from loguru import logger

from app.core.database import AsyncSessionLocal
from app.core.gemini_client import is_gemini_available
from app.editorial.auditor import audit_article_heuristic
from app.editorial.scorer import score_cluster_heuristic
from app.editorial.urdu_writer import compose_urdu_article
from app.ingestion.feed_poller import poll_all_active_sources
from app.models.automation import AutomationRun
from app.models.claim import Claim
from app.models.cluster import ClusterArticle, StoryCluster
from app.models.edition import PublishedArticle
from app.models.source import RawArticle, Source
from app.core.config import settings
from app.publishing.publisher import IST, SENSITIVE_AUDIT_TAGS, _is_mostly_urdu, _record_stage, _slugify
from app.research.pipeline import research_and_verify_clusters

KERALA = "KERALA"
DAILY_TARGET = 4
CANDIDATE_WINDOW = timedelta(hours=36)
RUN_LOCK = timedelta(minutes=15)

# Lottery results are not news. Sexual-offence stories need an editor: Indian law bars identifying the victims.
_SKIP_RE = re.compile(r"\b(lottery|horoscope|gold (rate|price)|pocso|rape[ds]?|rapist|sexual\w*|molest\w*)\b", re.IGNORECASE)

_KERALA_RE = re.compile(
    r"\b(Kerala|Thiruvananthapuram|Kollam|Pathanamthitta|Alappuzha|Kottayam|Idukki|Ernakulam|Kochi|Thrissur|Palakkad"
    r"|Malappuram|Kozhikode|Wayanad|Kannur|Kasaragod|Sabarimala)", re.IGNORECASE)

KERALA_SOURCES = [
    {"name": name, "base_url": base, "feed_url": feed, "tier": "TIER_3_REGIONAL", "trust_weight": 1.20, "feed_type": "RSS"}
    for name, base, feed in (
        ("The Hindu (Kerala)", "https://www.thehindu.com", "https://www.thehindu.com/news/national/kerala/feeder/default.rss"),
        ("Mathrubhumi English (Kerala)", "https://english.mathrubhumi.com", "https://english.mathrubhumi.com/rss/news/kerala"),
        ("Onmanorama (Kerala)", "https://www.onmanorama.com", "https://www.onmanorama.com/news/kerala.feeds.onmrss.xml"),
        ("The New Indian Express (Kerala)", "https://www.newindianexpress.com", "https://www.newindianexpress.com/states/kerala/rssfeed/?id=170"),
        ("Times of India (Kochi)", "https://timesofindia.indiatimes.com", "https://timesofindia.indiatimes.com/rssfeeds/878156304.cms"),
        ("Times of India (Thiruvananthapuram)", "https://timesofindia.indiatimes.com", "https://timesofindia.indiatimes.com/rssfeeds/3942693.cms"),
        ("The News Minute (Kerala)", "https://www.thenewsminute.com", "https://www.thenewsminute.com/stories.rss?section=kerala"),
    )
]


async def _active_kerala_sources(session: AsyncSession) -> list[Source]:
    """Register any missing Kerala feed, then return the ones an editor has not switched off."""
    urls = [s["feed_url"] for s in KERALA_SOURCES]
    known = {s.feed_url: s for s in (await session.execute(select(Source).where(Source.feed_url.in_(urls)))).scalars()}
    for item in KERALA_SOURCES:
        if item["feed_url"] not in known:
            known[item["feed_url"]] = Source(**item, is_active=True)
            session.add(known[item["feed_url"]])
    await session.commit()
    return [s for s in known.values() if s.is_active]


def _is_kerala_story(articles, kerala_outlets: dict) -> bool:
    """Kerala feeds also run national news, so one of them is not proof: two must carry it, or a headline must name a Kerala place."""
    outlets = {kerala_outlets[a.source_id] for a in articles if a.source_id in kerala_outlets}
    return len(outlets) >= 2 or any(_KERALA_RE.search(a.title) for a in articles)


async def publish_daily_kerala(session: AsyncSession, run: AutomationRun | None = None) -> dict:
    """Top today's Kerala stories up to DAILY_TARGET. Safe to call again: it only fills what is missing."""
    now_ist = datetime.now(IST)
    today = now_ist.replace(hour=0, minute=0, second=0, microsecond=0)
    published_today = len((await session.execute(
        select(PublishedArticle.id).where(
            PublishedArticle.category == KERALA,
            PublishedArticle.status == "APPROVED",
            PublishedArticle.published_at_ist >= today,
        )
    )).all())
    missing = DAILY_TARGET - published_today
    if missing <= 0:
        return {"published": 0, "total_today": published_today, "held": 0}

    _record_stage(run, "DISCOVERY", "running", "Polling Kerala feeds")
    sources = await _active_kerala_sources(session)
    ingested = await poll_all_active_sources(session, sources)
    _record_stage(run, "DISCOVERY", "completed", f"Ingested {ingested} new Kerala articles")

    clusters = list((await session.execute(
        select(StoryCluster)
        .where(
            StoryCluster.is_archived.is_(False),
            StoryCluster.source_diversity_count >= 2,
            StoryCluster.last_article_at >= datetime.now(timezone.utc) - CANDIDATE_WINDOW,
            StoryCluster.id.in_(
                select(ClusterArticle.cluster_id)
                .join(RawArticle, RawArticle.id == ClusterArticle.raw_article_id)
                .where(RawArticle.source_id.in_([s.id for s in sources]))
            ),
            StoryCluster.id.not_in(select(PublishedArticle.cluster_id)),
        )
        .options(selectinload(StoryCluster.claims))
        .order_by(StoryCluster.last_article_at.desc())
        .limit(40)
    )).scalars())
    # Check every outlet's wording: one may mention the POCSO case that another's headline leaves out
    wording = await session.execute(
        select(ClusterArticle.cluster_id, RawArticle.title, RawArticle.content_clean, RawArticle.source_id)
        .join(RawArticle, RawArticle.id == ClusterArticle.raw_article_id)
        .where(ClusterArticle.cluster_id.in_([c.id for c in clusters]))
    )
    articles = {c.id: [] for c in clusters}
    for row in wording:
        articles[row.cluster_id].append(row)
    kerala_outlets = {s.id: s.base_url for s in sources}
    clusters = [
        c for c in clusters
        if _is_kerala_story(articles[c.id], kerala_outlets)
        and not any(_SKIP_RE.search(f"{a.title} {a.content_clean}") for a in articles[c.id])
    ]
    research = await research_and_verify_clusters(session, clusters)
    ranked = sorted(
        research.eligible_clusters,
        key=lambda c: score_cluster_heuristic(c, article_count=max(c.source_diversity_count, c.article_count)).aggregate_score,
        reverse=True,
    )
    _record_stage(run, "RESEARCH", "completed", f"{len(ranked)} of {len(clusters)} Kerala stories confirmed by 2+ outlets")

    published = held = 0
    _record_stage(run, "WRITING_AUDIT", "running", "Writing Urdu stories")
    # One AI request per missing story; a replacement (two at most) is written only when a draft is unusable.
    queue = ranked[: missing + 2]
    claims_by_cluster = {
        c.id: list((await session.execute(select(Claim).where(Claim.cluster_id == c.id))).scalars()) for c in queue
    }
    while queue and published < missing:
        size = missing - published
        batch, queue = queue[:size], queue[size:]
        drafts = await asyncio.gather(
            *(compose_urdu_article(c, claims_by_cluster[c.id], sources=research.cluster_sources.get(str(c.id))) for c in batch),
            return_exceptions=True,
        )
        for cluster, comp in zip(batch, drafts):
            if isinstance(comp, BaseException):
                logger.warning(f"Daily draft failed for '{cluster.canonical_title[:40]}': {comp}")
                continue
            if is_gemini_available() and not (_is_mostly_urdu(comp.headline_urdu) and _is_mostly_urdu(comp.body_urdu)):
                logger.warning(f"Daily draft is not clean Urdu: '{comp.headline_urdu[:60]}'")
                continue
            claims = claims_by_cluster[cluster.id]
            audit = audit_article_heuristic(comp, claims, str(cluster.id))
            hold = settings.REQUIRE_HUMAN_APPROVAL or any(t in i for i in audit.issues_found for t in SENSITIVE_AUDIT_TAGS)
            session.add(PublishedArticle(
                cluster_id=cluster.id,
                slug=_slugify(cluster.canonical_title),
                category=KERALA,
                status="DRAFT" if hold else "APPROVED",
                reviewed_by_editor=not hold,
                headline_urdu=comp.headline_urdu,
                subheadline_urdu=comp.subheadline_urdu,
                body_urdu=comp.body_urdu,
                english_summary=comp.english_summary,
                key_takeaways_urdu=comp.key_takeaways_urdu,
                # The outlets that actually carried the story, not the model's own list
                sources_cited=research.cluster_sources.get(str(cluster.id)) or comp.sources_cited,
                fact_check_summary={
                    **(comp.fact_check_summary or {}),
                    "audit_passed": audit.article_passed,
                    "audit_issues": audit.issues_found,
                    "verified_claims": sum(1 for c in claims if c.veracity == "VERIFIED"),
                    "total_claims": len(claims),
                },
                published_at_ist=now_ist,
                updated_at_ist=now_ist,
            ))
            if hold:
                held += 1
            else:
                published += 1
    await session.commit()
    _record_stage(run, "WRITING_AUDIT", "completed", f"Published {published} Kerala stories, {held} held for an editor")
    return {"published": published, "total_today": published_today + published, "held": held}


async def run_daily_kerala_job(session: AsyncSession, trigger_source: str = "VERCEL_CRON") -> dict:
    """Run the daily desk under a per-day lock and record it in the automation log."""
    now = datetime.now(timezone.utc)
    key = f"daily-kerala-{datetime.now(IST).date().isoformat()}"
    run = (await session.execute(select(AutomationRun).where(AutomationRun.idempotency_key == key))).scalar_one_or_none()
    if run is None:
        run = AutomationRun(
            job_type="DAILY_KERALA", idempotency_key=key, trigger_source=trigger_source,
            max_attempts=max(settings.CRON_MAX_RETRIES, 1), started_at=now,
        )
        session.add(run)
    else:
        started = run.started_at if run.started_at.tzinfo else run.started_at.replace(tzinfo=timezone.utc)
        if run.status == "RUNNING" and now - started < RUN_LOCK:
            return {"status": "skipped_in_progress", "idempotency_key": key}
        run.attempt_count += 1
        run.status, run.trigger_source, run.started_at = "RUNNING", trigger_source, now
        run.finished_at = run.error_stage = run.error_message = None
    await session.commit()
    run_id = run.id

    try:
        result = await publish_daily_kerala(session, run)
        # A quiet day with nothing confirmed is a failure worth retrying at the evening run.
        run.status = "SUCCEEDED" if result["total_today"] else "FAILED"
        run.error_message = None if result["total_today"] else "No Kerala story was confirmed by two outlets"
        run.current_stage = "COMPLETED" if result["total_today"] else run.current_stage
        run.metrics = result
        run.finished_at = datetime.now(timezone.utc)
        await session.commit()
        return {"status": run.status.lower(), "run_id": str(run_id), "idempotency_key": key, **result}
    except Exception as exc:
        logger.error(f"Daily Kerala job failed: {exc}")
        stage = run.current_stage
        await session.rollback()
        async with AsyncSessionLocal() as err_session:
            failed = await err_session.get(AutomationRun, run_id)
            if failed:
                failed.status, failed.error_stage, failed.error_message = "FAILED", stage, str(exc)[:2000]
                failed.finished_at = datetime.now(timezone.utc)
                await err_session.commit()
        return {"status": "failed", "run_id": str(run_id), "idempotency_key": key, "error": str(exc)}
