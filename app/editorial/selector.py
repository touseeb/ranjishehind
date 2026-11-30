"""Story selector: picks exactly 15 stories with category diversity constraints."""
from __future__ import annotations
from app.editorial.schemas import StoryScore, EditionSelection
from loguru import logger

TARGET_COUNT = 15
MAX_PER_CATEGORY = 4  # no category may dominate more than 4 slots


def select_edition_stories(scores: list[StoryScore]) -> EditionSelection:
    """Select exactly 15 stories by score with per-category diversity cap.

    Falls back gracefully: if fewer than 15 scored clusters exist, selects all.
    Returns EditionSelection with selected_cluster_ids and lead_story_id.
    """
    if not scores:
        raise ValueError("No scored stories provided for edition selection.")

    # Sort descending by aggregate_score
    ranked = sorted(scores, key=lambda s: s.aggregate_score, reverse=True)

    selected: list[StoryScore] = []
    category_counts: dict[str, int] = {}
    skipped: list[StoryScore] = []

    for story in ranked:
        cat = story.scoring_notes.get("category", "GENERAL")
        if category_counts.get(cat, 0) >= MAX_PER_CATEGORY:
            skipped.append(story)
            continue
        selected.append(story)
        category_counts[cat] = category_counts.get(cat, 0) + 1
        if len(selected) >= TARGET_COUNT:
            break

    # If we still need more, relax the cap and take from skipped
    if len(selected) < TARGET_COUNT and skipped:
        remaining = TARGET_COUNT - len(selected)
        selected.extend(skipped[:remaining])

    lead = selected[0].cluster_id if selected else ""
    ids = [s.cluster_id for s in selected]

    rationale = (
        f"Selected {len(ids)} stories from {len(scores)} candidates. "
        f"Category distribution: {category_counts}. "
        f"Lead story score: {selected[0].aggregate_score if selected else 0}."
    )
    logger.info(rationale)

    return EditionSelection(
        selected_cluster_ids=ids,
        lead_story_id=lead,
        rationale=rationale,
    )
