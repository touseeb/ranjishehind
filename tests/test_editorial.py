"""Phase 4 tests: Editorial engine — scoring, selection, Urdu composition, Goldfish audit."""
import pytest
from unittest.mock import AsyncMock, patch
from app.core.database import engine, Base
from app.models.cluster import StoryCluster
from app.models.claim import Claim
from app.editorial.scorer import score_cluster_heuristic
from app.editorial.selector import select_edition_stories, TARGET_COUNT
from app.editorial.schemas import StoryScore
from app.editorial.urdu_writer import compose_urdu_article, _build_heuristic_composition
from app.editorial.edariya_writer import compose_edariya_heuristic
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


def test_edition_selector_exactly_15():
    """Must select exactly 15 stories when >= 15 candidates are provided."""
    clusters = [_make_cluster(f"Story {i}", cat) for i, cat in enumerate(
        ["NATIONAL"] * 6 + ["ECONOMY"] * 5 + ["INTERNATIONAL"] * 4 + ["SPORTS"] * 5
    )]
    scores = [
        StoryScore(
            cluster_id=str(c.id),
            national_significance=0.8,
            international_relevance=0.4,
            public_impact=0.6,
            urgency_severity=0.3,
            source_diversity_factor=0.5,
            aggregate_score=0.60,
            scoring_notes={"category": c.category},
        )
        for c in clusters
    ]
    selection = select_edition_stories(scores)
    assert len(selection.selected_cluster_ids) == TARGET_COUNT
    assert selection.lead_story_id == selection.selected_cluster_ids[0]


def test_edition_selector_fewer_than_15():
    """If fewer than 15 candidates, selects all."""
    clusters = [_make_cluster(f"Story {i}") for i in range(8)]
    scores = [
        StoryScore(
            cluster_id=str(c.id),
            national_significance=0.5,
            international_relevance=0.3,
            public_impact=0.4,
            urgency_severity=0.2,
            source_diversity_factor=0.4,
            aggregate_score=0.38,
            scoring_notes={"category": "NATIONAL"},
        )
        for c in clusters
    ]
    selection = select_edition_stories(scores)
    assert len(selection.selected_cluster_ids) == 8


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


def test_edariya_heuristic_valid_urdu():
    """Edariya heuristic must produce a valid Urdu editorial column."""
    cluster = _make_cluster("Test story")
    claims = [_make_claim(cluster.id, "Test claim")]
    composition = _build_heuristic_composition(cluster, claims)
    edariya = compose_edariya_heuristic([composition], edition_number=1)
    assert any("\u0600" <= ch <= "\u06FF" for ch in edariya.body_urdu), \
        "Edariya must contain Arabic/Urdu Unicode"
    assert "1" in edariya.title_urdu or "ایک" in edariya.title_urdu or edariya.title_urdu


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
