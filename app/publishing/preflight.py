"""Checks an edition must pass before it is published.

1. At least one story
2. Urdu body text in every story
3. An Urdu headline on every story
4. No duplicate slugs
5. Every story approved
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

    # 1. Story count
    story_check = len(articles) >= 1
    checks["story_count"] = story_check
    if not story_check:
        failures.append("Insufficient stories: the edition is empty")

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

    # 4. No duplicate slugs
    slugs = [a.slug for a in articles]
    slug_check = len(slugs) == len(set(slugs))
    checks["no_duplicate_slugs"] = slug_check
    if not slug_check:
        failures.append("Duplicate article slugs detected in this edition")

    # 5. Mandatory Human Editorial Approval: zero unapproved articles permitted
    approval_check = all(
        getattr(a, "status", "APPROVED") == "APPROVED" and getattr(a, "reviewed_by_editor", True)
        for a in articles
    )
    checks["human_editorial_approval"] = approval_check
    if not approval_check:
        unapproved = [a.slug for a in articles if getattr(a, "status", "APPROVED") != "APPROVED"]
        failures.append(f"Human editorial approval missing: {len(unapproved)} articles require editor signoff before publication.")

    return PreflightResult(passed=len(failures) == 0, checks=checks, failures=failures)
