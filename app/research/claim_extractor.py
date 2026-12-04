"""Deterministic, rule-based factual claim extractor.

Extracts discrete verifiable claims, direct quotes, and numerical assertions from news reports
without any artificial intelligence or external API dependencies.
"""
from __future__ import annotations
import re
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.cluster import StoryCluster
from app.models.claim import Claim
from app.models.source import RawArticle
from app.research.schemas import StoryClaimsManifest, AtomicClaim, ExtractedEntity, EntityType
from app.research.triage import evaluate_claim_sensitivities
from loguru import logger

# Attribution cue verbs indicating quoted or official statements
ATTRIBUTION_VERBS = {
    "said", "stated", "announced", "declared", "confirmed", "reported",
    "claimed", "alleged", "ruled", "directed", "ordered", "voted", "testified"
}


def extract_direct_quotes(text: str) -> list[str]:
    """Extract quoted strings from text."""
    quotes = re.findall(r'["“«]([^"”»]{10,250})["”»]', text)
    return [q.strip() for q in quotes if len(q.strip()) > 10]


def extract_claims_heuristic(articles: list[RawArticle]) -> StoryClaimsManifest:
    """Extract verifiable factual claims using deterministic NLP heuristics."""
    all_claims: list[AtomicClaim] = []
    claim_idx = 1
    seen_texts: set[str] = set()

    for art in articles:
        combined = f"{art.title}. {art.content_clean}"
        sentences = re.split(r"(?<=[.!?])\s+", combined)

        for sent in sentences:
            sent_clean = sent.strip()
            if len(sent_clean) < 25 or sent_clean.startswith("http") or sent_clean in seen_texts:
                continue

            # Prioritize sentences with numbers, currencies, quotes, or key action verbs
            has_numbers = bool(re.search(r"\b\d+[\d,.]*\b", sent_clean))
            has_quote = any(q in sent_clean for q in ('"', '“', '”', '«', '»'))
            words_lower = set(re.findall(r"[a-z]+", sent_clean.lower()))
            has_attribution = bool(words_lower.intersection(ATTRIBUTION_VERBS))

            if has_numbers or has_quote or has_attribution or len(all_claims) < 4:
                seen_texts.add(sent_clean)
                entities = []
                for entity in re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b", sent_clean):
                    if len(entity) > 3 and entity.lower() not in {"the", "this", "that", "today", "yesterday"}:
                        entities.append(ExtractedEntity(name=entity, type=EntityType.ORGANIZATION, context=sent_clean[:60]))

                # Check for speaker / attribution
                speaker = None
                if entities:
                    speaker = entities[0].name

                extracted_quote = None
                quotes = extract_direct_quotes(sent_clean)
                if quotes:
                    extracted_quote = quotes[0]

                claim = AtomicClaim(
                    claim_id=f"C{claim_idx}",
                    claim_statement=sent_clean,
                    speaker=speaker,
                    is_quote=has_quote,
                    source_sentence=sent_clean,
                    entities=entities[:3],
                )
                all_claims.append(claim)
                claim_idx += 1

                if len(all_claims) >= 12:
                    break
        if len(all_claims) >= 12:
            break

    summary = articles[0].content_clean[:400] if articles else "Event summary"
    return StoryClaimsManifest(
        event_summary=summary,
        cluster_category=articles[0].source.name if (articles and articles[0].source) else "GENERAL",
        atomic_claims=all_claims,
        timeline_milestones=["Reported by accredited news sources."],
    )


async def extract_claims_for_cluster(
    session: AsyncSession,
    cluster: StoryCluster,
    articles: list[RawArticle],
) -> list[Claim]:
    """Decompose cluster articles into atomic claims and persist to database."""
    if not articles:
        return []

    manifest = extract_claims_heuristic(articles)
    existing_res = await session.execute(select(Claim).where(Claim.cluster_id == cluster.id))
    existing_claims = list(existing_res.scalars().all())
    existing_texts = {c.claim_text.strip() for c in existing_claims}

    saved_claims: list[Claim] = list(existing_claims)
    new_count = 0

    for item in manifest.atomic_claims:
        if item.claim_statement.strip() in existing_texts:
            continue
        existing_texts.add(item.claim_statement.strip())

        # Check sensitivity
        flags = evaluate_claim_sensitivities(item.claim_statement, item.source_sentence or "")
        is_sensitive = len(flags) > 0

        claim_record = Claim(
            cluster_id=cluster.id,
            claim_text=item.claim_statement,
            named_entities=[e.model_dump() for e in item.entities],
            extracted_quote=item.source_sentence if item.is_quote else None,
            speaker_or_actor=item.speaker,
            veracity="UNVERIFIED",  # Initial state prior to multi-source cross-verification
            confidence_score=0.75,
            is_sensitive=is_sensitive,
        )
        session.add(claim_record)
        saved_claims.append(claim_record)
        new_count += 1

    await session.commit()
    logger.info(f"Extracted {new_count} new deterministic claims ({len(saved_claims)} total) for cluster '{cluster.canonical_title[:40]}'")
    return saved_claims
