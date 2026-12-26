import re
from calendar import timegm
from datetime import datetime, timezone
import httpx
import feedparser
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger

from app.models.source import Source, RawArticle
from app.ingestion.extractor import extract_article_content
from app.ingestion.deduplicator import clean_url, compute_simhash, is_near_duplicate
from app.ingestion.clusterer import ClusterIndex, find_or_create_cluster, load_cluster_index

# Newest items read per feed per poll; with one cron poll a day, 15 missed most of each outlet's coverage.
MAX_ITEMS_PER_POLL = 100
_AGGREGATOR_HOST = "news.google.com"
# Live blogs and news briefs bundle dozens of stories, so they would "corroborate" almost anything.
_ROUNDUP_RE = re.compile(
    r"\b(live updates?|live blog|live coverage|news brief|news highlights|morning brief|evening brief|top headlines)\b"
    r"|\bhighlights\s*[:|]|^live\b|\blive\s*:",
    re.IGNORECASE,
)


def _outlet_tokens(name: str) -> frozenset[str]:
    """'The Hindu (National)' -> {'hindu'}, 'BBC News' -> {'bbc'}."""
    return frozenset(re.findall(r"[a-z]+", re.sub(r"\(.*?\)", " ", name.lower()))) - {"the", "news"}


def _split_aggregator_title(title: str) -> tuple[str, str]:
    """Google News titles end with ' - Publisher'; return (headline, publisher)."""
    head, sep, publisher = title.rpartition(" - ")
    return (head.strip(), publisher.strip()) if sep and head.strip() else (title, "")


async def poll_single_source(
    session: AsyncSession,
    source: Source,
    http_client: httpx.AsyncClient,
    direct_outlets: frozenset[frozenset[str]] = frozenset(),
    index: ClusterIndex | None = None,
) -> int:
    """Fetch and ingest new articles from a single registered feed source."""
    logger.info(f"Polling feed: {source.name} ({source.feed_url})")
    new_articles_count = 0

    try:
        response = await http_client.get(
            source.feed_url,
            headers={"User-Agent": "Ranjish-e-Hind/1.0 (+https://ranjish.org/bot)"},
            timeout=15.0,
            follow_redirects=True,
        )
        if response.status_code != 200:
            source.last_error_message = f"HTTP {response.status_code}"
            return 0

        feed = feedparser.parse(response.text)
        if not feed.entries:
            source.last_error_message = "Feed contained 0 entries"
            return 0

        is_aggregator = _AGGREGATOR_HOST in source.feed_url
        for entry in feed.entries[:MAX_ITEMS_PER_POLL]:
            raw_url = getattr(entry, "link", None)
            if not raw_url:
                continue

            title = getattr(entry, "title", "").strip()
            if is_aggregator:
                title, publisher = _split_aggregator_title(title)
                outlet = _outlet_tokens(publisher)
                # An outlet we also poll directly must not count twice (directly + via the aggregator) as independent sources.
                if outlet and any(outlet <= d or d <= outlet for d in direct_outlets):
                    continue
            if _ROUNDUP_RE.search(title):
                continue

            cleaned_link = clean_url(raw_url)
            
            # Check if article URL already exists
            existing_stmt = select(RawArticle.id).where(RawArticle.url == cleaned_link)
            if (await session.execute(existing_stmt)).scalar_one_or_none():
                continue

            summary = getattr(entry, "summary", "") or getattr(entry, "description", "")
            
            # Get full HTML body or fall back to summary
            content_raw = summary
            author = getattr(entry, "author", None)
            
            extracted = extract_article_content(content_raw, fallback_title=title)
            body_clean = extracted.body_text or summary
            if len(body_clean) < 50:
                body_clean = f"{title}. {body_clean}"

            simhash_val = compute_simhash(body_clean)

            # Check near-duplicates in last 24h
            simhash_stmt = select(RawArticle.simhash_64).where(RawArticle.simhash_64.is_not(None)).limit(100)
            recent_hashes = (await session.execute(simhash_stmt)).scalars().all()
            if any(is_near_duplicate(simhash_val, h, threshold=3) for h in recent_hashes):
                logger.debug(f"Skipping near-duplicate article: {title}")
                continue

            parsed_pub = getattr(entry, "published_parsed", None) or getattr(entry, "updated_parsed", None)
            published_at = (
                datetime.fromtimestamp(timegm(parsed_pub), tz=timezone.utc)
                if parsed_pub
                else datetime.now(timezone.utc)
            )

            raw_article = RawArticle(
                source_id=source.id,
                url=cleaned_link,
                title=title,
                author=author or extracted.author,
                content_raw=content_raw,
                content_clean=body_clean,
                simhash_64=simhash_val,
                published_at_source=published_at,
            )
            session.add(raw_article)
            await session.flush()

            # Assign to deterministic story cluster using keyword topic classifier
            await find_or_create_cluster(session, raw_article, index=index)
            new_articles_count += 1

        source.last_polled_at = datetime.now(timezone.utc)
        source.last_error_message = None
        await session.commit()
        logger.info(f"Finished polling {source.name}: Ingested {new_articles_count} new articles.")
        return new_articles_count

    except Exception as e:
        source.last_error_message = str(e)
        await session.commit()
        logger.error(f"Error polling {source.name}: {e}")
        return 0


async def poll_all_active_sources(session: AsyncSession, sources: list[Source] | None = None) -> int:
    """Poll the given sources, or every active news source in the database."""
    if sources is None:
        stmt = select(Source).where(Source.is_active.is_(True))
        sources = (await session.execute(stmt)).scalars().all()
    if not sources:
        logger.warning("No active sources found to poll.")
        return 0

    direct_outlets = frozenset(
        o for s in sources if _AGGREGATOR_HOST not in s.feed_url if (o := _outlet_tokens(s.name))
    )
    index = await load_cluster_index(session)
    total_ingested = 0
    async with httpx.AsyncClient() as http_client:
        for source in sources:
            count = await poll_single_source(session, source, http_client, direct_outlets, index)
            total_ingested += count

    return total_ingested
