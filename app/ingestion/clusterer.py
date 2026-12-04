import uuid
import re
from datetime import datetime, timezone, timedelta
from typing import Optional
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.cluster import StoryCluster, ClusterArticle
from app.models.source import RawArticle
from loguru import logger

# Deterministic topic dictionaries for rule-based categorization
CATEGORY_KEYWORDS: dict[str, set[str]] = {
    "ECONOMY": {
        "rbi", "repo", "rate", "inflation", "gdp", "economy", "economic", "market", "sensex", "nifty",
        "rupee", "bank", "banking", "fiscal", "budget", "tax", "trade", "exports", "imports",
        "stocks", "revenue", "bonds", "forex", "finance", "treasury", "commerce"
    },
    "POLITICS": {
        "parliament", "election", "elections", "minister", "cabinet", "bjp", "congress", "aap",
        "bill", "ordinance", "governor", "assembly", "legislation", "opposition", "poll", "polls",
        "voter", "campaign", "party", "politicians"
    },
    "JUDICIARY_LAW": {
        "court", "supreme", "judge", "bench", "verdict", "bail", "petition", "hearing", "tribunal",
        "lawyer", "justice", "plea", "affidavit", "cbi", "fir", "judiciary", "sub judice"
    },
    "INTERNATIONAL": {
        "un", "china", "russia", "pakistan", "bangladesh", "treaty", "diplomatic", "bilateral",
        "sanctions", "nato", "ukraine", "gaza", "israel", "summit", "foreign", "embassy",
        "border", "ceasefire", "geopolitics", "global"
    },
    "SCIENCE_ENVIRONMENT": {
        "isro", "nasa", "space", "satellite", "rocket", "orbit", "climate", "monsoon", "earthquake",
        "cyclone", "forest", "wildlife", "pollution", "emission", "solar", "research", "scientists",
        "quantum", "astronomy", "environment"
    },
    "SPORTS": {
        "cricket", "bcci", "ipl", "match", "olympics", "medal", "hockey", "football", "badminton",
        "tournament", "championship", "coach", "wicket", "stadium", "athlete"
    },
}


def classify_category(title: str, text: str = "", default_category: str = "NATIONAL") -> str:
    """Classify story category using deterministic keyword matching."""
    combined = f"{title} {text}".lower()
    tokens = set(re.findall(r"[a-zA-Z]+", combined))

    best_cat = default_category
    best_matches = 0

    for cat, keywords in CATEGORY_KEYWORDS.items():
        matches = len(tokens.intersection(keywords))
        if matches > best_matches:
            best_matches = matches
            best_cat = cat

    return best_cat if best_matches >= 1 else default_category


def compute_text_similarity(text1: str, text2: str) -> float:
    """Compute word token Jaccard similarity between two texts."""
    words1 = set(re.findall(r"\w+", text1.lower()))
    words2 = set(re.findall(r"\w+", text2.lower()))
    if not words1 or not words2:
        return 0.0
    intersection = words1.intersection(words2)
    union = words1.union(words2)
    return len(intersection) / len(union)


async def find_or_create_cluster(
    session: AsyncSession,
    raw_article: RawArticle,
    category: str | None = None,
    similarity_threshold: float = 0.35,
) -> tuple[StoryCluster, bool]:
    """Find matching story cluster within the last 5 days or create a new cluster.

    Uses deterministic token overlap and metadata matching.
    """
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=7)
    
    assigned_category = category or classify_category(raw_article.title, raw_article.content_clean)

    # Query recent clusters
    stmt = (
        select(StoryCluster)
        .where(StoryCluster.last_article_at >= cutoff)
        .order_by(desc(StoryCluster.last_article_at))
        .limit(50)
    )
    result = await session.execute(stmt)
    recent_clusters = result.scalars().all()

    best_cluster: Optional[StoryCluster] = None
    best_score: float = 0.0

    for cluster in recent_clusters:
        # Compare titles
        title_sim = compute_text_similarity(raw_article.title, cluster.canonical_title)
        # Extra bonus if categories match
        cat_bonus = 0.10 if cluster.category == assigned_category else 0.0
        score = title_sim + cat_bonus

        if score > best_score:
            best_score = score
            best_cluster = cluster

    if best_cluster and best_score >= similarity_threshold:
        # Attach to existing cluster
        best_cluster.last_article_at = raw_article.published_at_source or now
        best_cluster.article_count += 1

        link = ClusterArticle(
            cluster_id=best_cluster.id,
            raw_article_id=raw_article.id,
            similarity_score=round(best_score, 3),
        )
        session.add(link)
        await session.flush()

        # Recompute distinct source count for accurate multi-source diversity tracking
        div_stmt = (
            select(func.count(func.distinct(RawArticle.source_id)))
            .join(ClusterArticle, ClusterArticle.raw_article_id == RawArticle.id)
            .where(ClusterArticle.cluster_id == best_cluster.id)
        )
        distinct_sources = (await session.execute(div_stmt)).scalar() or 1
        best_cluster.source_diversity_count = max(distinct_sources, 1)

        logger.info(
            f"Attached article '{raw_article.title[:40]}...' to cluster '{best_cluster.canonical_title[:40]}' "
            f"(Score: {best_score:.2f}, Sources: {best_cluster.source_diversity_count})"
        )
        return best_cluster, False
    else:
        # Create new cluster
        new_cluster = StoryCluster(
            canonical_title=raw_article.title,
            event_summary=raw_article.content_clean[:600],
            category=assigned_category,
            first_article_at=raw_article.published_at_source or now,
            last_article_at=raw_article.published_at_source or now,
            article_count=1,
            source_diversity_count=1,
        )
        session.add(new_cluster)
        await session.flush()

        link = ClusterArticle(
            cluster_id=new_cluster.id,
            raw_article_id=raw_article.id,
            similarity_score=1.000,
        )
        session.add(link)
        logger.info(f"Created new cluster '{new_cluster.canonical_title[:40]}...' [{assigned_category}].")
        return new_cluster, True
