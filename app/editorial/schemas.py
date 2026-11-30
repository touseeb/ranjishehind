"""Pydantic schemas for editorial pipeline outputs."""
from __future__ import annotations
from pydantic import BaseModel, Field
from typing import Optional


class StoryScore(BaseModel):
    cluster_id: str
    national_significance: float = Field(ge=0.0, le=1.0)
    international_relevance: float = Field(ge=0.0, le=1.0)
    public_impact: float = Field(ge=0.0, le=1.0)
    urgency_severity: float = Field(ge=0.0, le=1.0)
    source_diversity_factor: float = Field(ge=0.0, le=1.0)
    aggregate_score: float = Field(ge=0.0, le=4.0)
    scoring_notes: dict = Field(default_factory=dict)


class EditionSelection(BaseModel):
    selected_cluster_ids: list[str]
    lead_story_id: str
    rationale: str


class UrduArticleComposition(BaseModel):
    headline_urdu: str = Field(description="Nastaliq-style Urdu headline")
    subheadline_urdu: Optional[str] = None
    body_urdu: str = Field(description="Naskh-style Urdu article body, 400-800 words")
    english_summary: str = Field(description="English summary for SEO/admin", max_length=500)
    key_takeaways_urdu: list[str] = Field(default_factory=list, max_length=5)
    sources_cited: list[str] = Field(default_factory=list)
    fact_check_summary: dict = Field(default_factory=dict)


class EdariyaComposition(BaseModel):
    title_urdu: str
    body_urdu: str
    english_summary: str


class GoldfishAuditResult(BaseModel):
    cluster_id: str
    article_passed: bool
    issues_found: list[str] = Field(default_factory=list)
    corrected_body_urdu: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)
