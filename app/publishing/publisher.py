"""Edition publishing pipeline orchestrator.

Coordinates story research, claim extraction, multi-source cross-verification,
deterministic scoring & selection, Urdu synthesis, Edariya compilation,
adversarial fact-audit, 7-point preflight gate, validated PDF rendering,
persistent storage upload, and atomic database persistence.
"""
from __future__ import annotations
import re
import uuid
from datetime import datetime, date, timezone
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from loguru import logger
import pytz

from app.core.config import settings
from app.models.cluster import StoryCluster
from app.models.claim import Claim
from app.models.edition import Edition, PublishedArticle, EditionStory
from app.models.automation import AutomationRun
from app.editorial.scorer import score_cluster_heuristic
from app.editorial.selector import select_edition_stories
from app.editorial.urdu_writer import compose_urdu_article
from app.editorial.edariya_writer import compose_edariya
from app.editorial.auditor import audit_urdu_article
from app.ingestion.feed_poller import poll_all_active_sources
from app.research.pipeline import research_and_verify_clusters, persist_story_scores
from app.publishing.preflight import run_preflight, PreflightResult
from app.publishing.pdf_renderer import render_edition_pdf_bytes
from app.publishing.storage import upload_pdf

IST = pytz.timezone("Asia/Kolkata")


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    short = cleaned[:80] or "news"
    return f"{short}-{uuid.uuid4().hex[:6]}"


async def get_next_edition_number(session: AsyncSession) -> int:
    result = await session.execute(select(func.max(Edition.edition_number)))
    max_num = result.scalar()
    return (max_num or 0) + 1


def _record_stage(
    run: AutomationRun | None,
    stage: str,
    status: str,
    details: str = "",
) -> None:
    if run is None:
        return
    now_iso = datetime.now(timezone.utc).isoformat()
    run.current_stage = stage
    stages = dict(run.stage_statuses or {})
    prev = dict(stages.get(stage, {}))
    if status == "running" and "started_at" not in prev:
        prev["started_at"] = now_iso
    if status in {"completed", "failed", "skipped"}:
        prev["completed_at"] = now_iso
    prev["status"] = status
    if details:
        prev["details"] = details
    stages[stage] = prev
    run.stage_statuses = stages

    logs = list(run.logs or [])
    logs.append({
        "ts": now_iso,
        "stage": stage,
        "level": "ERROR" if status == "failed" else "INFO",
        "message": details or f"Stage {stage} -> {status}",
    })
    run.logs = logs[-100:]


async def publish_weekly_edition(
    session: AsyncSession,
    publish_date: date | None = None,
    candidate_clusters: list[StoryCluster] | None = None,
    auto_approve_for_test: bool = True,
    idempotency_key: str | None = None,
    run: AutomationRun | None = None,
    poll_feeds: bool = False,
) -> tuple[Edition | None, PreflightResult]:
    """Execute the end-to-end verified edition assembly and publishing pipeline."""
    now_ist = datetime.now(IST)
    pub_date = publish_date or now_ist.date()
    resolved_idemp_key = idempotency_key or f"weekly-edition-{pub_date.isoformat()}"

    # 0. Idempotency check: never publish a duplicate edition for the same key or publish_date
    existing_ed_res = await session.execute(
        select(Edition).where(
            (Edition.idempotency_key == resolved_idemp_key) | (Edition.publish_date_ist == pub_date)
        )
    )
    existing_edition = existing_ed_res.scalar_one_or_none()
    if existing_edition and existing_edition.status == "PUBLISHED":
        logger.info(
            f"Idempotent skip: Edition #{existing_edition.edition_number} for {pub_date} is already PUBLISHED."
        )
        _record_stage(run, "COMPLETED", "skipped", f"Edition #{existing_edition.edition_number} already published.")
        return existing_edition, PreflightResult(
            passed=True,
            checks={"idempotent_skip": True},
            failures=[],
        )

    # 1. Discovery stage (optional RSS feed polling when invoked by automation)
    if poll_feeds and candidate_clusters is None:
        _record_stage(run, "DISCOVERY", "running", "Polling active RSS/Atom sources")
        ingested = await poll_all_active_sources(session)
        if run is not None:
            metrics = dict(run.metrics or {})
            metrics["articles_ingested"] = ingested
            run.metrics = metrics
        _record_stage(run, "DISCOVERY", "completed", f"Ingested {ingested} new raw articles")

    # 2. Fetch candidate clusters & execute wired research + claim cross-verification
    _record_stage(run, "RESEARCH", "running", "Extracting and cross-verifying factual claims")
    if candidate_clusters is None:
        result = await session.execute(
            select(StoryCluster)
            .where(StoryCluster.is_archived.is_(False))
            .options(selectinload(StoryCluster.claims))
            .order_by(StoryCluster.last_article_at.desc())
            .limit(60)
        )
        candidate_clusters = list(result.scalars().all())

    if not candidate_clusters:
        msg = "No candidate story clusters available"
        logger.warning(msg)
        _record_stage(run, "RESEARCH", "failed", msg)
        return existing_edition, PreflightResult(passed=False, failures=[msg])

    research_summary = await research_and_verify_clusters(session, candidate_clusters)
    verified_clusters = research_summary.eligible_clusters

    if run is not None:
        metrics = dict(run.metrics or {})
        metrics.update({
            "clusters_inspected": research_summary.clusters_inspected,
            "claims_extracted": research_summary.claims_extracted,
            "claims_verified": research_summary.claims_verified,
            "clusters_eligible": len(verified_clusters),
            "clusters_rejected_verification": len(research_summary.rejected_clusters),
        })
        run.metrics = metrics

    if not verified_clusters:
        msg = (
            "No eligible verified story clusters available "
            f"(rejected {len(research_summary.rejected_clusters)} cluster(s) due to insufficient evidence or conflicts)."
        )
        logger.warning(msg)
        _record_stage(run, "RESEARCH", "failed", msg)
        return existing_edition, PreflightResult(passed=False, failures=[msg])

    _record_stage(
        run,
        "RESEARCH",
        "completed",
        f"{len(verified_clusters)} verified clusters eligible; {len(research_summary.rejected_clusters)} excluded",
    )

    # 3. Deterministic scoring, persistence, & 15-story selection
    _record_stage(run, "SCORING_SELECTION", "running", "Scoring and selecting weekly stories")
    scored_stories = []
    for cluster in verified_clusters:
        diversity_or_count = max(cluster.source_diversity_count or 1, cluster.article_count or 1)
        s = score_cluster_heuristic(cluster, article_count=diversity_or_count)
        scored_stories.append(s)

    await persist_story_scores(session, scored_stories)
    selection = select_edition_stories(scored_stories)
    cluster_map = {str(c.id): c for c in verified_clusters}
    selected_clusters = [cluster_map[cid] for cid in selection.selected_cluster_ids if cid in cluster_map]
    _record_stage(
        run,
        "SCORING_SELECTION",
        "completed",
        f"Selected {len(selected_clusters)} stories across categories",
    )

    # 4. Synthesize Urdu drafts & run adversarial audit (preserving human edits if already reviewed)
    _record_stage(run, "WRITING_AUDIT", "running", "Generating Urdu reports and running adversarial audit")
    require_human = settings.REQUIRE_HUMAN_APPROVAL or (not auto_approve_for_test)
    published_articles: list[PublishedArticle] = []
    compositions = []
    pdf_articles_data = []
    audit_warnings = 0

    for cluster in selected_clusters:
        cid = str(cluster.id)
        c_claims_res = await session.execute(select(Claim).where(Claim.cluster_id == cluster.id))
        claims = list(c_claims_res.scalars().all())
        accredited_sources = research_summary.cluster_sources.get(cid) or []

        existing_art_res = await session.execute(
            select(PublishedArticle).where(PublishedArticle.cluster_id == cluster.id)
        )
        existing_art = existing_art_res.scalar_one_or_none()

        if existing_art and existing_art.reviewed_by_editor and existing_art.status == "APPROVED":
            pub_article = existing_art
            from app.editorial.schemas import UrduArticleComposition
            compositions.append(
                UrduArticleComposition(
                    headline_urdu=pub_article.headline_urdu,
                    subheadline_urdu=pub_article.subheadline_urdu,
                    body_urdu=pub_article.body_urdu,
                    english_summary=pub_article.english_summary,
                    key_takeaways_urdu=pub_article.key_takeaways_urdu or [],
                    sources_cited=pub_article.sources_cited or accredited_sources,
                    fact_check_summary=pub_article.fact_check_summary or {},
                )
            )
        else:
            comp = await compose_urdu_article(cluster, claims, sources=accredited_sources)
            audit = await audit_urdu_article(comp, claims, cid)
            if not audit.article_passed:
                audit_warnings += 1
                logger.warning(
                    f"Adversarial audit flagged cluster '{cluster.canonical_title[:30]}': {audit.issues_found}"
                )

            has_critical_sensitivity = any(
                any(tag in issue for tag in ("Defamation risk", "Casualty figures", "Sensitive legal"))
                for issue in audit.issues_found
            )
            needs_editor = require_human or has_critical_sensitivity
            art_status = "DRAFT" if needs_editor else "APPROVED"
            reviewed_flag = not needs_editor

            fact_summary = dict(comp.fact_check_summary or {})
            fact_summary.update({
                "audit_passed": audit.article_passed,
                "audit_issues": audit.issues_found,
                "verified_claims": sum(1 for c in claims if c.veracity == "VERIFIED"),
                "total_claims": len(claims),
            })

            if existing_art:
                existing_art.category = cluster.category or existing_art.category
                existing_art.headline_urdu = comp.headline_urdu
                existing_art.subheadline_urdu = comp.subheadline_urdu
                existing_art.body_urdu = comp.body_urdu
                existing_art.english_summary = comp.english_summary
                existing_art.key_takeaways_urdu = comp.key_takeaways_urdu
                existing_art.sources_cited = comp.sources_cited
                existing_art.fact_check_summary = fact_summary
                existing_art.status = art_status
                existing_art.reviewed_by_editor = reviewed_flag
                existing_art.updated_at_ist = now_ist
                pub_article = existing_art
            else:
                pub_article = PublishedArticle(
                    cluster_id=cluster.id,
                    slug=_slugify(cluster.canonical_title),
                    category=cluster.category or "GENERAL",
                    status=art_status,
                    reviewed_by_editor=reviewed_flag,
                    is_breaking=False,
                    headline_urdu=comp.headline_urdu,
                    subheadline_urdu=comp.subheadline_urdu,
                    body_urdu=comp.body_urdu,
                    english_summary=comp.english_summary,
                    key_takeaways_urdu=comp.key_takeaways_urdu,
                    sources_cited=comp.sources_cited,
                    fact_check_summary=fact_summary,
                    published_at_ist=now_ist,
                    updated_at_ist=now_ist,
                )
                session.add(pub_article)

            compositions.append(comp)

        published_articles.append(pub_article)
        pdf_articles_data.append({
            "category": pub_article.category,
            "headline_urdu": pub_article.headline_urdu,
            "subheadline_urdu": pub_article.subheadline_urdu,
            "body_urdu": pub_article.body_urdu,
            "sources_cited": pub_article.sources_cited,
        })

    await session.flush()
    _record_stage(
        run,
        "WRITING_AUDIT",
        "completed",
        f"Prepared {len(published_articles)} articles ({audit_warnings} audit flag(s))",
    )

    # 5. Compile Edariya & assemble Edition + 7-Point Preflight Gate
    _record_stage(run, "EDITION_ASSEMBLY", "running", "Compiling Edariya and running 7-point preflight gate")
    edition_num = existing_edition.edition_number if existing_edition else await get_next_edition_number(session)
    edariya = await compose_edariya(compositions, edition_number=edition_num)

    if existing_edition:
        edition = existing_edition
        edition.editorial_intro_urdu = edariya.body_urdu
        edition.editorial_intro_english_brief = edariya.english_summary
        edition.idempotency_key = resolved_idemp_key
        edition.status = "DRAFT"
    else:
        edition = Edition(
            edition_number=edition_num,
            publish_date_ist=pub_date,
            status="DRAFT",
            idempotency_key=resolved_idemp_key,
            editorial_intro_urdu=edariya.body_urdu,
            editorial_intro_english_brief=edariya.english_summary,
        )
        session.add(edition)
    await session.flush()

    if run is not None:
        run.edition_id = edition.id

    preflight = run_preflight(edition, published_articles)
    if not preflight.passed:
        logger.error(f"Pre-flight gate rejected edition {edition_num}: {preflight.failures}")
        only_approval_pending = (
            preflight.checks.get("human_editorial_approval") is False
            and all(v for k, v in preflight.checks.items() if k != "human_editorial_approval")
        )
        edition.status = "PENDING_REVIEW" if only_approval_pending else "REJECTED_PREFLIGHT"
        await session.commit()
        _record_stage(run, "EDITION_ASSEMBLY", "failed", "; ".join(preflight.failures))
        return edition, preflight

    _record_stage(run, "EDITION_ASSEMBLY", "completed", f"Preflight passed for Edition #{edition_num}")

    # 6 & 7. Render & Validate A3 Vector PDF in memory
    _record_stage(run, "PDF_RENDER", "running", f"Rendering and validating PDF for Edition #{edition_num}")
    try:
        pdf_bytes, checksum = render_edition_pdf_bytes(
            edition_number=edition_num,
            publish_date=pub_date.strftime("%d/%m/%Y"),
            edariya_urdu=edition.editorial_intro_urdu or "",
            articles=pdf_articles_data,
        )
    except Exception as exc:
        edition.status = "FAILED"
        await session.commit()
        _record_stage(run, "PDF_RENDER", "failed", str(exc))
        raise

    _record_stage(
        run,
        "PDF_RENDER",
        "completed",
        f"Validated PDF ({len(pdf_bytes)} bytes, SHA256 {checksum[:12]}…)",
    )

    # 8. Upload PDF to persistent object storage BEFORE marking Edition as PUBLISHED
    _record_stage(run, "PDF_UPLOAD", "running", "Uploading PDF to persistent storage")
    try:
        stored = await upload_pdf(
            pdf_bytes=pdf_bytes,
            filename=f"edition_{edition_num:04d}.pdf",
            checksum=checksum,
            max_attempts=max(settings.CRON_MAX_RETRIES, 1),
        )
    except Exception as exc:
        edition.status = "FAILED"
        await session.commit()
        _record_stage(run, "PDF_UPLOAD", "failed", str(exc))
        raise

    _record_stage(run, "PDF_UPLOAD", "completed", f"Stored at {stored.url} ({stored.provider})")

    # 9. Link stories & commit PUBLISHED edition atomically
    _record_stage(run, "PUBLISH_COMMIT", "running", "Committing published edition and archive links")
    old_links_res = await session.execute(
        select(EditionStory).where(EditionStory.edition_id == edition.id)
    )
    for old_link in old_links_res.scalars().all():
        await session.delete(old_link)
    await session.flush()

    for idx, art in enumerate(published_articles):
        session.add(
            EditionStory(
                edition_id=edition.id,
                article_id=art.id,
                position=idx + 1,
                section_page=1 + (idx // 4),
                is_lead_story=(idx == 0),
            )
        )

    edition.pdf_url = stored.url
    edition.pdf_checksum = stored.checksum
    edition.pdf_size_bytes = stored.size_bytes
    edition.storage_provider = stored.provider
    edition.verification_summary = {
        "clusters_inspected": research_summary.clusters_inspected,
        "claims_verified": research_summary.claims_verified,
        "stories_published": len(published_articles),
        "clusters_excluded": len(research_summary.rejected_clusters),
        "audit_warnings": audit_warnings,
    }
    edition.status = "PUBLISHED"
    edition.published_at_ist = now_ist

    if run is not None:
        metrics = dict(run.metrics or {})
        metrics.update({
            "edition_number": edition_num,
            "stories_published": len(published_articles),
            "pdf_size_bytes": stored.size_bytes,
            "pdf_checksum": stored.checksum,
            "storage_provider": stored.provider,
        })
        run.metrics = metrics

    await session.commit()
    _record_stage(
        run,
        "PUBLISH_COMMIT",
        "completed",
        f"Published Edition #{edition_num} ({stored.provider}, SHA256 {stored.checksum[:12]}…)",
    )
    logger.info(f"Successfully published Edition {edition_num} (Provider: {stored.provider}, SHA256: {stored.checksum[:12]}…)")
    return edition, preflight
