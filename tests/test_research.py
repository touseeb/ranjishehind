import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.core.database import AsyncSessionLocal, engine, Base
from app.models.source import Source, RawArticle
from app.models.cluster import StoryCluster
from app.models.claim import Claim, FactCheck
from app.research.triage import evaluate_claim_sensitivities
from app.research.claim_extractor import extract_claims_heuristic, extract_claims_for_cluster
from app.research.cross_verifier import verify_claims_heuristic, cross_verify_cluster_claims
from app.research.schemas import ClaimVeracity


@pytest.fixture(scope="function", autouse=True)
async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


def test_triage_sensitivities():
    flags_legal = evaluate_claim_sensitivities(
        "The accused filed an interim bail hearing petition in the pending trial."
    )
    assert "LEGAL_SUB_JUDICE" in flags_legal

    flags_defamation = evaluate_claim_sensitivities(
        "Opposition alleged a massive bribery and money laundering scam by officials."
    )
    assert "DEFAMATION_RISK" in flags_defamation

    flags_casualty = evaluate_claim_sensitivities(
        "Rescue workers reported conflicting casualty counts with unconfirmed deaths."
    )
    assert "UNCONFIRMED_CASUALTY" in flags_casualty


@pytest.mark.asyncio
async def test_claim_extraction_and_cross_verification():
    async with AsyncSessionLocal() as session:
        # Create sources
        s1 = Source(name="The Hindu", base_url="https://hindu.com", feed_url="https://hindu.com/rss")
        s2 = Source(name="Reuters", base_url="https://reuters.com", feed_url="https://reuters.com/rss")
        session.add_all([s1, s2])
        await session.flush()

        # Create cluster
        cluster = StoryCluster(
            canonical_title="Reserve Bank of India Retains Repo Rate at 6.50 Percent",
            event_summary="The RBI monetary policy committee concluded its bi-monthly review.",
            category="ECONOMY",
            first_article_at=s1.created_at,
            last_article_at=s1.created_at,
        )
        session.add(cluster)
        await session.flush()

        # Create two articles corroborating the rate decision
        art1 = RawArticle(
            source_id=s1.id,
            url="https://hindu.com/rbi-rate-decision",
            title="RBI keeps repo rate unchanged at 6.5%",
            content_raw="The Monetary Policy Committee voted to keep the repo rate unchanged at 6.5 percent today.",
            content_clean="The Monetary Policy Committee voted to keep the repo rate unchanged at 6.5 percent today.",
        )
        art2 = RawArticle(
            source_id=s2.id,
            url="https://reuters.com/india-rbi-holds-rates",
            title="India central bank maintains policy rate at 6.50%",
            content_raw="India's central bank held interest rates steady at 6.50 percent, citing persistent food inflation.",
            content_clean="India's central bank held interest rates steady at 6.50 percent, citing persistent food inflation.",
        )
        session.add_all([art1, art2])
        await session.flush()

        # Run claim extraction
        claims = await extract_claims_for_cluster(session, cluster, [art1, art2])
        assert len(claims) > 0

        # Run cross-verification
        manifest = await cross_verify_cluster_claims(session, cluster, claims, [art1, art2])
        assert manifest.overall_reliability_score >= 0.50
        assert manifest.is_safe_to_publish is True

        # Check database records
        first_claim = claims[0]
        assert first_claim.veracity in ["VERIFIED", "UNVERIFIED"]
        # Re-query claim with fact_checks eagerly loaded to avoid lazy-load in async context
        result = await session.execute(
            select(Claim)
            .where(Claim.id == first_claim.id)
            .options(selectinload(Claim.fact_checks))
        )
        reloaded = result.scalar_one()
        assert len(reloaded.fact_checks) > 0
