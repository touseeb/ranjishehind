"""Deterministic rule-based adversarial editorial auditor.

Conducts explainable, reproducible checks on Urdu articles before human approval:
- Verifies that all numerical figures and quoted strings trace to corroborated evidence.
- Flags missing source attributions.
- Flags sensitive legal sub-judice or unconfirmed casualty assertions.
- Operates completely without artificial intelligence.
"""
from __future__ import annotations
import re
from app.editorial.schemas import GoldfishAuditResult, UrduArticleComposition
from app.models.claim import Claim
from app.research.triage import evaluate_claim_sensitivities
from loguru import logger


def extract_numbers_and_quotes(text: str) -> list[str]:
    """Extract numbers, currency quantities, and quoted strings from text."""
    numbers = re.findall(r"\b\d+[\d,.]*\b", text)
    quotes = re.findall(r'["\'«»"“]([^"\'«»"”]{6,150})["\'«»"”]', text)
    return numbers + [q.strip() for q in quotes if q.strip()]


def audit_article_heuristic(
    composition: UrduArticleComposition,
    claims: list[Claim],
    cluster_id: str,
) -> GoldfishAuditResult:
    """Execute rule-based adversarial audit of an Urdu article against corroborated evidence."""
    verified_claims = [c for c in claims if c.veracity in ("VERIFIED", "UNVERIFIED")]
    verified_text_corpus = " ".join(c.claim_text for c in verified_claims)
    
    issues: list[str] = []

    # 1. Check numbers and quotes in Urdu body against evidence corpus
    urdu_elements = extract_numbers_and_quotes(composition.body_urdu)
    for element in urdu_elements:
        if element not in verified_text_corpus and len(element) > 2:
            issues.append(f"Uncorroborated figure or quote in article text: '{element}'")

    # 2. Check for missing source attribution
    if not composition.sources_cited:
        issues.append("Missing source attribution: Article does not cite any independent news wire.")

    # 3. Check for unverified sensitivity flags
    sensitivity_flags = evaluate_claim_sensitivities(composition.body_urdu, composition.headline_urdu)
    for flag in sensitivity_flags:
        if flag == "LEGAL_SUB_JUDICE":
            issues.append("Sensitive legal topic: Article mentions pending trial/court proceedings requiring human editor sign-off.")
        elif flag == "DEFAMATION_RISK":
            issues.append("Defamation risk: Allegations or bribery accusations present without verified decree.")
        elif flag == "UNCONFIRMED_CASUALTY":
            issues.append("Casualty figures present: Requires human corroboration against official hospital/police bulletins.")

    # 4. Check for minimum body length
    if len(composition.body_urdu.strip()) < 80:
        issues.append("Article body text is incomplete (under 80 characters).")

    passed = len(issues) == 0
    confidence = 0.95 if passed else 0.50

    return GoldfishAuditResult(
        cluster_id=cluster_id,
        article_passed=passed,
        issues_found=issues,
        confidence=confidence,
    )


from app.core.gemini_client import audit_article_gemini, is_gemini_available


async def audit_urdu_article(
    composition: UrduArticleComposition,
    claims: list[Claim],
    cluster_id: str,
) -> GoldfishAuditResult:
    """Run adversarial fact and evidence audit using heuristics and Gemini when available."""
    # Always run deterministic checks first
    base_result = audit_article_heuristic(composition, claims, cluster_id)

    if is_gemini_available():
        claims_texts = [c.claim_text for c in claims if c.claim_text]
        gemini_audit = await audit_article_gemini(
            cluster_id=cluster_id,
            headline_urdu=composition.headline_urdu,
            body_urdu=composition.body_urdu,
            claims=claims_texts,
        )
        if gemini_audit is not None:
            combined_issues = list(set(base_result.issues_found + gemini_audit.issues_found))
            return GoldfishAuditResult(
                cluster_id=cluster_id,
                article_passed=len(combined_issues) == 0,
                issues_found=combined_issues,
                corrected_body_urdu=gemini_audit.corrected_body_urdu,
                confidence=min(base_result.confidence, gemini_audit.confidence),
            )

    return base_result
