"""Production research pipeline orchestration.

Connects story clusters -> linked raw articles -> claim extraction ->
multi-source cross-verification -> factual eligibility gating -> StoryScore persistence.
"""
from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from loguru import logger

from app.models.cluster import StoryCluster, ClusterArticle
from app.models.claim import Claim, FactCheck
from app.models.source import RawArticle
from app.models.score import StoryScore as StoryScoreModel
from app.models.edition import PublishedArticle
from app.editorial.schemas import StoryScore as StoryScoreSchema
from app.research.claim_extractor import extract_claims_for_cluster
from app.research.cross_verifier import cross_verify_cluster_claims


@dataclass
class ClusterResearchReport:
    cluster_id: str
    eligible: bool
    rejection_reason: str | None = None
    claims_total: int = 0
    claims_verified: int = 0
    claims_disputed: int = 0
    claims_unverified: int = 0
    claims_unsupported: int = 0
    source_names: list[str] = field(default_factory=list)


@dataclass
class ResearchBatchSummary:
    clusters_inspected: int = 0
    claims_extracted: int = 0
    claims_verified: int = 0
    eligible_clusters: list[StoryCluster] = field(default_factory=list)
    rejected_clusters: dict[str, str] = field(default_factory=dict)
    cluster_sources: dict[str, list[str]] = field(default_factory=dict)
    cluster_reports: dict[str, ClusterResearchReport] = field(default_factory=dict)


def evaluate_cluster_verification(
    cluster: StoryCluster,
    claims: list[Claim],
    source_names: list[str],
) -> ClusterResearchReport:
    """Enforce evidence & factual-conflict policy for a researched story cluster."""
    cid = str(cluster.id)
    verified = sum(1 for c in claims if c.veracity == "VERIFIED")
    disputed = sum(1 for c in claims if c.veracity == "DISPUTED")
    unverified = sum(1 for c in claims if c.veracity == "UNVERIFIED")
    unsupported = sum(1 for c in claims if c.veracity == "UNSUPPORTED")
    sensitive_unverified = [c for c in claims if c.is_sensitive and c.veracity != "VERIFIED"]

    rejection_reason: str | None = None
    if disputed > 0:
        rejection_reason = f"Unresolved factual conflict: {disputed} DISPUTED claim(s)"
    elif not claims:
        rejection_reason = "Insufficient evidence: no factual claims extracted"
    elif verified == 0:
        rejection_reason = "Insufficient corroboration: 0 VERIFIED claims across independent sources"
    elif sensitive_unverified:
        rejection_reason = f"Unverified sensitive claims ({len(sensitive_unverified)}) require corroboration"

    return ClusterResearchReport(
        cluster_id=cid,
        eligible=rejection_reason is None,
        rejection_reason=rejection_reason,
        claims_total=len(claims),
        claims_verified=verified,
        claims_disputed=disputed,
        claims_unverified=unverified,
        claims_unsupported=unsupported,
        source_names=source_names,
    )


async def research_and_verify_clusters(
    session: AsyncSession,
    clusters: list[StoryCluster],
) -> ResearchBatchSummary:
    """Run claim extraction and cross-verification for candidate clusters and filter ineligible stories."""
    summary = ResearchBatchSummary(clusters_inspected=len(clusters))

    for cluster in clusters:
        cid = str(cluster.id)

        # Check if a human editor explicitly rejected this cluster's article
        existing_art_res = await session.execute(
            select(PublishedArticle).where(PublishedArticle.cluster_id == cluster.id)
        )
        existing_art = existing_art_res.scalar_one_or_none()
        if existing_art and existing_art.status == "REJECTED":
            summary.rejected_clusters[cid] = "Rejected by human editor"
            continue

        # Load linked raw articles with source metadata
        art_res = await session.execute(
            select(RawArticle)
            .join(ClusterArticle, ClusterArticle.raw_article_id == RawArticle.id)
            .where(ClusterArticle.cluster_id == cluster.id)
            .options(selectinload(RawArticle.source))
        )
        articles = list(art_res.scalars().all())
        source_names = sorted({a.source.name for a in articles if a.source and a.source.name})
        summary.cluster_sources[cid] = source_names

        # Load existing claims
        claims_res = await session.execute(
            select(Claim).where(Claim.cluster_id == cluster.id).options(selectinload(Claim.fact_checks))
        )
        claims = list(claims_res.scalars().all())

        # Wire production claim extraction & cross-verification whenever raw articles exist
        if articles:
            prior_count = len(claims)
            if not claims:
                claims = await extract_claims_for_cluster(session, cluster, articles)
                summary.claims_extracted += max(len(claims) - prior_count, 0)
                # Reload with fact_checks relationship populated
                claims_res = await session.execute(
                    select(Claim).where(Claim.cluster_id == cluster.id).options(selectinload(Claim.fact_checks))
                )
                claims = list(claims_res.scalars().all())

            # Re-verify if any claim lacks fact-check history or source count grew
            needs_verification = any(not c.fact_checks for c in claims) or (
                cluster.source_diversity_count > 1 and all(c.veracity == "UNVERIFIED" for c in claims)
            )
            if claims and needs_verification:
                await cross_verify_cluster_claims(session, cluster, claims, articles)
                claims_res = await session.execute(
                    select(Claim).where(Claim.cluster_id == cluster.id)
                )
                claims = list(claims_res.scalars().all())

        report = evaluate_cluster_verification(cluster, claims, source_names)
        summary.cluster_reports[cid] = report
        summary.claims_verified += report.claims_verified

        if report.eligible:
            summary.eligible_clusters.append(cluster)
        else:
            summary.rejected_clusters[cid] = report.rejection_reason or "Failed verification gate"
            logger.info(
                f"Cluster '{cluster.canonical_title[:45]}' excluded from publication: {report.rejection_reason}"
            )

    return summary


async def persist_story_scores(session: AsyncSession, scores: list[StoryScoreSchema]) -> None:
    """Upsert deterministic StoryScore rows into the database for ranking auditability."""
    now = datetime.now(timezone.utc)
    for s in scores:
        cid = uuid.UUID(str(s.cluster_id))
        existing_res = await session.execute(
            select(StoryScoreModel).where(StoryScoreModel.cluster_id == cid)
        )
        row = existing_res.scalar_one_or_none()
        if row:
            row.national_significance = s.national_significance
            row.international_relevance = s.international_relevance
            row.public_impact = s.public_impact
            row.urgency_severity = s.urgency_severity
            row.source_diversity_factor = s.source_diversity_factor
            row.aggregate_score = s.aggregate_score
            row.scoring_notes = s.scoring_notes
            row.scored_at = now
        else:
            session.add(
                StoryScoreModel(
                    cluster_id=cid,
                    national_significance=s.national_significance,
                    international_relevance=s.international_relevance,
                    public_impact=s.public_impact,
                    urgency_severity=s.urgency_severity,
                    source_diversity_factor=s.source_diversity_factor,
                    aggregate_score=s.aggregate_score,
                    scoring_notes=s.scoring_notes,
                    scored_at=now,
                )
            )
    await session.flush()
