import math
import re
from collections import Counter
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.cluster import StoryCluster, ClusterArticle
from app.models.source import RawArticle, Source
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


MATCH_WINDOW = timedelta(days=4)
# TF-IDF cosine thresholds, calibrated on real cross-outlet headline pairs (The Hindu, Indian Express,
# BBC, Google News; Dec 2026): 9 true matches, 0 false ones. The old title Jaccard found 6 pairs, 2 wrong.
MATCH_THRESHOLD = 0.38
FIGURE_MATCH_THRESHOLD = 0.18  # when both stories cite the same specific figure (71.85%, 6,000)

_STOPWORDS = frozenset("""
a an the of in on at to for from by with and or but is are was were be been being as it its this that these those
after before over under into about against between during amid says said say see will would can could may might has
have had not no new news live updates update latest today day week year years than more most also just how why what
who when where which while his her their our your he she they we you them him me my us all any some up out off down
per via vs
january february march april may june july august september october november december
monday tuesday wednesday thursday friday saturday sunday
""".split())  # dates say when, not which event: "session ... December" alone must not merge stories
_TOKEN_RE = re.compile(r"\d+(?:[.,]\d+)*|[a-z]+")
_TAG_RE = re.compile(r"<[^>]+>")


def story_tokens(title: str, summary: str = "") -> list[str]:
    """Content words of a headline plus the first 40 words of its summary, for story matching."""
    lead = " ".join(_TAG_RE.sub(" ", summary or "").split()[:40])
    words = []
    for w in _TOKEN_RE.findall(f"{title} {lead}".lower().replace("\u2019", "'")):
        if w in _STOPWORDS or (len(w) < 3 and not w[0].isdigit()):
            continue
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]  # fold plurals: "flights" ~ "flight"
        words.append(w)
    return words


def _is_specific_figure(token: str) -> bool:
    """Numbers like 71.85 or 6,000 identify a story; years and day-of-month numbers don't."""
    if not token[0].isdigit():
        return False
    if "." in token or "," in token:
        return True
    return len(token) >= 3 and not 1900 <= int(token) <= 2100


class ClusterIndex:
    """TF-IDF view of recent story clusters; build once per poll and reuse for every article.

    Rare shared words (names, places, figures) count far more than common ones, so different
    outlets' wording of the same event matches while unrelated stories sharing "Congress" or
    "December" do not.
    """

    def __init__(self, clusters: list[StoryCluster]):
        self._bags: dict = {}
        self._df: Counter = Counter()
        for cluster in clusters:
            self.add(cluster)

    def add(self, cluster: StoryCluster) -> None:
        bag = Counter(story_tokens(cluster.canonical_title, cluster.event_summary or ""))
        self._bags[cluster.id] = (cluster, bag)
        self._df.update(bag.keys())

    def best_match(self, tokens: list[str]) -> tuple[StoryCluster | None, float]:
        query = Counter(tokens)
        if not query:
            return None, 0.0
        n = len(self._bags) + 1

        def idf(t: str) -> float:
            return math.log((n + 1) / (self._df[t] + (t in query) + 1)) + 1

        q = {t: c * idf(t) for t, c in query.items()}
        q_norm = math.sqrt(sum(w * w for w in q.values()))
        best, best_score = None, 0.0
        for cluster, bag in self._bags.values():
            shared = query.keys() & bag.keys()
            if len(shared) < 2:
                continue
            b = {t: c * idf(t) for t, c in bag.items()}
            score = sum(q[t] * b[t] for t in shared) / (q_norm * math.sqrt(sum(w * w for w in b.values())))
            threshold = FIGURE_MATCH_THRESHOLD if any(_is_specific_figure(t) for t in shared) else MATCH_THRESHOLD
            if score >= threshold and score > best_score:
                best, best_score = cluster, score
        return best, best_score


async def load_cluster_index(session: AsyncSession) -> ClusterIndex:
    cutoff = datetime.now(timezone.utc) - MATCH_WINDOW
    result = await session.execute(
        select(StoryCluster)
        .where(StoryCluster.last_article_at >= cutoff)
        .order_by(desc(StoryCluster.last_article_at))
        .limit(1000)
    )
    return ClusterIndex(list(result.scalars().all()))


async def find_or_create_cluster(
    session: AsyncSession,
    raw_article: RawArticle,
    category: str | None = None,
    index: ClusterIndex | None = None,
) -> tuple[StoryCluster, bool]:
    """Attach an article to the matching recent story cluster, or start a new cluster."""
    now = datetime.now(timezone.utc)
    if index is None:
        index = await load_cluster_index(session)
    assigned_category = category or classify_category(raw_article.title, raw_article.content_clean)
    best_cluster, best_score = index.best_match(story_tokens(raw_article.title, raw_article.content_clean or ""))

    if best_cluster:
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

        # Count outlets, not feeds: The Hindu's national and Kerala feeds are one source, not two
        div_stmt = (
            select(func.count(func.distinct(Source.base_url)))
            .select_from(RawArticle)
            .join(Source, Source.id == RawArticle.source_id)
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
        index.add(new_cluster)
        logger.info(f"Created new cluster '{new_cluster.canonical_title[:40]}...' [{assigned_category}].")
        return new_cluster, True
