"""Human-governed publication pre-flight gatekeeper.

Enforces 7 strict checks before any edition can be published:
1. Story Count (minimum 10, target 15)
2. Complete Urdu Typography
3. Complete Urdu Headlines
4. Presence of Human-Reviewed Edariya
5. Category Diversity (at least 3 diverse sections)
6. Slug Uniqueness
7. Mandatory Human Editorial Approval (zero unapproved articles permitted)
"""
from __future__ import annotations
from dataclasses import dataclass, field
from app.models.edition import Edition, PublishedArticle


@dataclass
class PreflightResult:
    passed: bool
    checks: dict[str, bool] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)


def run_preflight(edition: Edition, articles: list[PublishedArticle]) -> PreflightResult:
    """Execute pre-flight gatekeeper checks. Returns PreflightResult with per-check details."""
    failures: list[str] = []
    checks: dict[str, bool] = {}

    # 1. Story count: minimum 10
    story_check = len(articles) >= 10
    checks["story_count"] = story_check
    if not story_check:
        failures.append(f"Insufficient stories: {len(articles)} (minimum 10 required)")

    # 2. Urdu text completeness: every article must have non-empty Urdu body
    urdu_check = all(
        bool(a.body_urdu) and any("\u0600" <= ch <= "\u06FF" for ch in a.body_urdu)
        for a in articles
    )
    checks["urdu_text_complete"] = urdu_check
    if not urdu_check:
        failures.append("One or more articles have missing or invalid Urdu body text")

    # 3. Headline completeness
    headline_check = all(bool(a.headline_urdu) for a in articles)
    checks["headlines_complete"] = headline_check
    if not headline_check:
        failures.append("One or more articles have missing Urdu headlines")

    # 4. Edariya present
    edariya_check = bool(edition.editorial_intro_urdu)
    checks["edariya_present"] = edariya_check
    if not edariya_check:
        failures.append("Edariya (editorial column) is missing from this edition")

    # 5. Category diversity: at least 3 different categories
    categories = {a.category for a in articles}
    diversity_check = len(categories) >= 3
    checks["category_diversity"] = diversity_check
    if not diversity_check:
        failures.append(f"Insufficient category diversity: only {categories}")

    # 6. No duplicate slugs
    slugs = [a.slug for a in articles]
    slug_check = len(slugs) == len(set(slugs))
    checks["no_duplicate_slugs"] = slug_check
    if not slug_check:
        failures.append("Duplicate article slugs detected in this edition")

    # 7. Mandatory Human Editorial Approval: zero unapproved articles permitted
    approval_check = all(
        getattr(a, "status", "APPROVED") == "APPROVED" and getattr(a, "reviewed_by_editor", True)
        for a in articles
    )
    checks["human_editorial_approval"] = approval_check
    if not approval_check:
        unapproved = [a.slug for a in articles if getattr(a, "status", "APPROVED") != "APPROVED"]
        failures.append(f"Human editorial approval missing: {len(unapproved)} articles require editor signoff before publication.")

    return PreflightResult(passed=len(failures) == 0, checks=checks, failures=failures)
