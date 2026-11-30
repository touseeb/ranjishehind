"""Deterministic multi-factor story ranking algorithm.

Calculates an explainable weighted composite score based on:
National Significance (0.30) + International Relevance (0.20) + Public Impact (0.25)
+ Urgency/Severity (0.15) + Source Diversity (0.10).
"""
from __future__ import annotations
import re
from app.models.cluster import StoryCluster
from app.editorial.schemas import StoryScore
from loguru import logger

# Keywords that boost each dimension
_NATIONAL_KEYWORDS = {
    "india", "parliament", "supreme", "court", "government", "cabinet",
    "election", "elections", "budget", "rbi", "policy", "rupee", "delhi", "state", "centre"
}
_INTERNATIONAL_KEYWORDS = {
    "china", "pakistan", "us", "united", "states", "un", "nato", "russia",
    "global", "world", "bilateral", "treaty", "sanctions", "ceasefire", "geopolitics"
}
_IMPACT_KEYWORDS = {
    "millions", "crore", "lakh", "killed", "dead", "deaths", "flood", "earthquake",
    "disaster", "strike", "protest", "arrest", "conviction", "verdict", "inflation"
}
_URGENCY_KEYWORDS = {
    "breaking", "urgent", "latest", "today", "hours", "overnight", "emergency",
    "crisis", "attack", "blast", "fire", "collapsed"
}


def _keyword_score(text: str, keywords: set[str]) -> float:
    """Return 0.0–1.0 based on proportion of matched keywords in text."""
    tokens = set(re.findall(r"[a-zA-Z]+", text.lower()))
    matched = tokens.intersection(keywords)
    return min(len(matched) / max(len(keywords) * 0.15, 1), 1.0)


def score_cluster_heuristic(cluster: StoryCluster, article_count: int = 1) -> StoryScore:
    """Score a cluster deterministically from its metadata."""
    combined = f"{cluster.canonical_title} {cluster.event_summary or ''}"

    national = _keyword_score(combined, _NATIONAL_KEYWORDS)
    international = _keyword_score(combined, _INTERNATIONAL_KEYWORDS)
    impact = _keyword_score(combined, _IMPACT_KEYWORDS)
    urgency = _keyword_score(combined, _URGENCY_KEYWORDS)
    diversity = min(article_count / 5.0, 1.0)

    # Category bonuses
    cat = (cluster.category or "").upper()
    if cat in {"POLITICS", "NATIONAL"}:
        national = min(national + 0.3, 1.0)
    elif cat == "ECONOMY":
        impact = min(impact + 0.2, 1.0)
    elif cat == "INTERNATIONAL":
        international = min(international + 0.3, 1.0)
    elif cat == "BREAKING":
        urgency = min(urgency + 0.4, 1.0)

    aggregate = round(
        0.30 * national +
        0.20 * international +
        0.25 * impact +
        0.15 * urgency +
        0.10 * diversity,
        3,
    )

    breakdown = {
        "formula": "0.30*National + 0.20*Global + 0.25*Impact + 0.15*Urgency + 0.10*Diversity",
        "category": cat,
        "article_count": article_count,
        "national_raw": national,
        "international_raw": international,
        "impact_raw": impact,
        "urgency_raw": urgency,
        "diversity_raw": diversity,
    }

    return StoryScore(
        cluster_id=str(cluster.id),
        national_significance=round(national, 3),
        international_relevance=round(international, 3),
        public_impact=round(impact, 3),
        urgency_severity=round(urgency, 3),
        source_diversity_factor=round(diversity, 3),
        aggregate_score=aggregate,
        scoring_notes=breakdown,
    )


async def score_cluster(cluster: StoryCluster, article_count: int = 1) -> StoryScore:
    """Calculate transparent deterministic score for story cluster."""
    return score_cluster_heuristic(cluster, article_count)
