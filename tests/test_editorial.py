"""Phase 4 tests: Editorial engine — scoring, selection, Urdu composition, Goldfish audit."""
import pytest
from unittest.mock import AsyncMock, patch
from app.core.database import engine, Base
from app.models.cluster import StoryCluster
from app.models.claim import Claim
from app.editorial.scorer import score_cluster_heuristic
from app.editorial.schemas import StoryScore
from app.editorial.urdu_writer import compose_urdu_article, _build_heuristic_composition
from app.editorial.auditor import audit_article_heuristic
import uuid
from datetime import datetime, timezone


@pytest.fixture(scope="function", autouse=True)
async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


def _make_cluster(title: str, category: str = "NATIONAL") -> StoryCluster:
    return StoryCluster(
        id=uuid.uuid4(),
        canonical_title=title,
        event_summary=f"Summary of {title}",
        category=category,
        first_article_at=datetime.now(timezone.utc),
        last_article_at=datetime.now(timezone.utc),
    )


def _make_claim(cluster_id, text: str, veracity: str = "VERIFIED") -> Claim:
    return Claim(
        id=uuid.uuid4(),
        cluster_id=cluster_id,
        claim_text=text,
        veracity=veracity,
        confidence_score=0.9,
        is_sensitive=False,
    )


def test_heuristic_scorer():
    cluster = _make_cluster("RBI retains repo rate at 6.5 percent amid inflation", "ECONOMY")
    score = score_cluster_heuristic(cluster, article_count=3)
    assert 0.0 <= score.aggregate_score <= 1.0
    assert score.cluster_id == str(cluster.id)
    assert score.source_diversity_factor == pytest.approx(3 / 5.0)


def test_urdu_heuristic_composition_valid_unicode():
    """Heuristic Urdu composition must contain valid Arabic Unicode characters."""
    cluster = _make_cluster("Supreme Court verdict on electoral bonds", "POLITICS")
    claims = [_make_claim(cluster.id, "Supreme Court struck down electoral bonds scheme.")]
    composition = _build_heuristic_composition(cluster, claims)
    # Must contain Urdu/Arabic Unicode (U+0600–U+06FF range)
    assert any("\u0600" <= ch <= "\u06FF" for ch in composition.body_urdu), \
        "Urdu body must contain Arabic/Urdu Unicode characters"
    assert len(composition.headline_urdu) > 0
    assert len(composition.english_summary) > 0


def test_goldfish_audit_flags_unverified_numbers():
    """Goldfish must flag numbers in Urdu text not found in claim list."""
    cluster = _make_cluster("Flood relief disbursement")
    claims = [_make_claim(cluster.id, "Flood relief funds of 500 crore announced.")]
    # Build a composition that mentions an extra unverified number
    from app.editorial.schemas import UrduArticleComposition
    composition = UrduArticleComposition(
        headline_urdu="سیلاب امداد",
        body_urdu="حکومت نے 9999 کروڑ روپے کا اعلان کیا ہے۔ 500 کروڑ کی رقم جاری کی گئی۔",
        english_summary="Flood relief funds announced.",
        key_takeaways_urdu=[],
        sources_cited=[],
        fact_check_summary={},
    )
    result = audit_article_heuristic(composition, claims, str(cluster.id))
    # 9999 is not in claim text — should be flagged
    assert any("9999" in issue for issue in result.issues_found), \
        f"Expected '9999' to be flagged as unverified. Issues: {result.issues_found}"


@pytest.mark.asyncio
async def test_async_compose_urdu_uses_heuristic_without_ai():
    """compose_urdu_article falls back to heuristic when no AI key is configured."""
    cluster = _make_cluster("Parliament monsoon session begins", "POLITICS")
    claims = [_make_claim(cluster.id, "Parliament monsoon session commenced on Monday.")]
    # AI gateway will raise since no key; should fall back gracefully
    result = await compose_urdu_article(cluster, claims)
    assert len(result.headline_urdu) > 0
    assert any("\u0600" <= ch <= "\u06FF" for ch in result.body_urdu)
