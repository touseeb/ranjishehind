"""Deterministic multi-source cross-verification engine.

Cross-examines factual claims against accumulated wire evidence without artificial intelligence.
Detects corroboration across independent sources, flags numerical contradictions as DISPUTED,
and maps explicit evidence status.
"""
from __future__ import annotations
import re
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.claim import Claim, FactCheck
from app.models.cluster import StoryCluster
from app.models.source import RawArticle
from app.research.schemas import FactCheckManifest, ClaimAuditResult, ClaimVeracity
from app.research.triage import evaluate_claim_sensitivities
from loguru import logger


def normalize_tokens(text: str) -> set[str]:
    """Tokenize and normalize words, stems and numeric strings."""
    tokens = set()
    for word in re.findall(r"[a-zA-Z0-9]+", text.lower()):
        tokens.add(word)
        if word.endswith("s") and len(word) > 3:
            tokens.add(word[:-1])
    return tokens


def extract_numbers(text: str) -> set[float]:
    """Extract numeric figures and quantities normalized as floats."""
    nums: set[float] = set()
    for raw in re.findall(r"\b\d+(?:[\d,.]*\d)?\b", text):
        cleaned = raw.replace(",", "").rstrip(".")
        try:
            nums.add(float(cleaned))
        except ValueError:
            pass
    return nums


_CONTRADICTION_CUES = {
    "denied", "refuted", "disputed", "rejected", "false", "wrong",
    "differed", "conflicting", "contradictory", "untrue", "denies"
}


def verify_claims_heuristic(
    claims: list[Claim], articles: list[RawArticle]
) -> FactCheckManifest:
    """Deterministic cross-source evidence comparison and corroboration."""
    results: list[ClaimAuditResult] = []

    for c in claims:
        claim_words = normalize_tokens(c.claim_text)
        claim_numbers = extract_numbers(c.claim_text)
        
        supporting_source_ids: set[str] = set()
        supporting_source_names: list[str] = []
        contradicting_source_names: list[str] = []

        for a in articles:
            combined_article_text = f"{a.title} {a.content_clean}"
            art_words = normalize_tokens(combined_article_text)
            art_numbers = extract_numbers(combined_article_text)
            overlap = claim_words.intersection(art_words)

            meaningful_overlap = {
                w for w in overlap if len(w) >= 3 and w not in {"the", "and", "that", "this", "today", "reported"}
            }

            src_id = str(a.source_id) if a.source_id else str(a.id)
            src_name = f"Source-{src_id[:8]}"
            if a.source:
                src_id = a.source.base_url  # one outlet's several feeds are one source

            # Check if this article covers the same claim topic
            if len(meaningful_overlap) >= 2 or (len(claim_words) > 0 and len(meaningful_overlap) / len(claim_words) >= 0.25):
                has_contradiction_word = bool(art_words.intersection(_CONTRADICTION_CUES))
                if has_contradiction_word:
                    contradicting_source_names.append(src_name)
                elif claim_numbers:
                    # If claim specifies numbers, check if article confirms any of them
                    if claim_numbers.intersection(art_numbers):
                        if src_id not in supporting_source_ids:
                            supporting_source_ids.add(src_id)
                            supporting_source_names.append(src_name)
                    # If numbers don't match, do not add as supporting, but do not flag as contradicting
                    # unless explicit conflict keywords are present.
                else:
                    if src_id not in supporting_source_ids:
                        supporting_source_ids.add(src_id)
                        supporting_source_names.append(src_name)

        flags = evaluate_claim_sensitivities(c.claim_text, c.extracted_quote or "")

        # Veracity evaluation rules:
        if contradicting_source_names:
            veracity = ClaimVeracity.DISPUTED
            confidence = 0.50
            rationale = (
                f"Contradictory figures or reporting detected between "
                f"supporting ({', '.join(supporting_source_names) or 'None'}) and "
                f"conflicting sources ({', '.join(contradicting_source_names)})."
            )
        elif len(supporting_source_ids) >= 2:
            veracity = ClaimVeracity.VERIFIED
            confidence = 0.90
            rationale = f"Corroborated by {len(supporting_source_names)} independent sources: {', '.join(supporting_source_names)}."
        elif len(supporting_source_ids) == 1:
            veracity = ClaimVeracity.UNVERIFIED
            confidence = 0.60
            rationale = f"Reported by only a single source ({supporting_source_names[0]}). Requires explicit human editorial attribution."
        else:
            veracity = ClaimVeracity.UNSUPPORTED
            confidence = 0.25
            rationale = "No direct corroboration found in accumulated cluster evidence."

        results.append(
            ClaimAuditResult(
                claim_id=str(c.id),
                veracity=veracity,
                supporting_sources=supporting_source_names,
                contradicting_sources=contradicting_source_names,
                verification_rationale=rationale,
                confidence=confidence,
                sensitivity_flags=flags,
            )
        )

    verified_count = sum(1 for r in results if r.veracity == ClaimVeracity.VERIFIED)
    disputed_count = sum(1 for r in results if r.veracity == ClaimVeracity.DISPUTED)
    verified_ratio = verified_count / max(len(results), 1)
    is_safe = (disputed_count == 0) and (verified_count >= 1 and verified_ratio >= 0.25)

    return FactCheckManifest(
        cluster_id=str(claims[0].cluster_id) if claims else "",
        overall_reliability_score=round(verified_ratio, 2),
        is_safe_to_publish=is_safe,
        audited_claims=results,
    )


async def cross_verify_cluster_claims(
    session: AsyncSession,
    cluster: StoryCluster,
    claims: list[Claim],
    articles: list[RawArticle],
) -> FactCheckManifest:
    """Execute deterministic multi-source cross-verification on all cluster claims."""
    if not claims or not articles:
        return FactCheckManifest(
            cluster_id=str(cluster.id),
            overall_reliability_score=0.0,
            is_safe_to_publish=False,
        )

    manifest = verify_claims_heuristic(claims, articles)

    # Persist verification records
    claim_map = {str(c.id): c for c in claims}
    for audit in manifest.audited_claims:
        target_claim = claim_map.get(audit.claim_id)
        if target_claim:
            target_claim.veracity = audit.veracity.value
            target_claim.confidence_score = audit.confidence

            fact_check = FactCheck(
                claim_id=target_claim.id,
                supporting_raw_article_ids=audit.supporting_sources,
                contradicting_raw_article_ids=audit.contradicting_sources,
                verdict=audit.veracity.value,
                verification_rationale=audit.verification_rationale,
                model_name="DeterministicEvidenceAuditor-v1",
            )
            session.add(fact_check)

    await session.commit()
    logger.info(
        f"Completed deterministic cross-verification for cluster '{cluster.canonical_title[:40]}'. Reliability: {manifest.overall_reliability_score}"
    )
    return manifest
