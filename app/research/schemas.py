from typing import Optional
from pydantic import BaseModel, Field
from enum import Enum


class EntityType(str, Enum):
    PERSON = "PERSON"
    ORGANIZATION = "ORGANIZATION"
    LOCATION = "LOCATION"
    LEGAL_STATUTE = "LEGAL_STATUTE"
    DATE_TIME = "DATE_TIME"


class ExtractedEntity(BaseModel):
    name: str
    type: EntityType
    context: str = ""


class AtomicClaim(BaseModel):
    claim_id: str = Field(description="Unique claim identifier e.g. C1, C2")
    claim_statement: str = Field(description="Clear, standalone factual proposition in English")
    speaker: Optional[str] = Field(default=None, description="Speaker or actor if an attributed quote or stance")
    is_quote: bool = Field(default=False, description="Whether this represents a direct verbatim quote")
    source_sentence: str = Field(description="Exact sentence from source text")
    entities: list[ExtractedEntity] = Field(default_factory=list)


class StoryClaimsManifest(BaseModel):
    event_summary: str = Field(description="One-paragraph objective summary of the event")
    cluster_category: str = Field(description="NATIONAL, INTERNATIONAL, ECONOMY, JUDICIARY_LAW, etc.")
    atomic_claims: list[AtomicClaim] = Field(default_factory=list)
    timeline_milestones: list[str] = Field(default_factory=list)


class ClaimVeracity(str, Enum):
    VERIFIED = "VERIFIED"          # Corroborated by >=2 independent reputable sources
    DISPUTED = "DISPUTED"          # Sources state contradictory numbers or facts
    UNVERIFIED = "UNVERIFIED"      # Stated by only 1 source without independent corroboration
    UNSUPPORTED = "UNSUPPORTED"    # Debunked or lacking primary evidence


class ClaimAuditResult(BaseModel):
    claim_id: str
    veracity: ClaimVeracity
    supporting_sources: list[str] = Field(default_factory=list)
    contradicting_sources: list[str] = Field(default_factory=list)
    verification_rationale: str
    confidence: float = Field(ge=0.0, le=1.0)
    sensitivity_flags: list[str] = Field(
        default_factory=list,
        description="e.g. DEFAMATION_RISK, UNCONFIRMED_CASUALTY, LEGAL_SUB_JUDICE"
    )


class FactCheckManifest(BaseModel):
    cluster_id: str
    overall_reliability_score: float = Field(ge=0.0, le=1.0)
    is_safe_to_publish: bool
    audited_claims: list[ClaimAuditResult] = Field(default_factory=list)
