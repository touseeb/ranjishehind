import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    String,
    Text,
    Boolean,
    Numeric,
    DateTime,
    JSON,
    ForeignKey,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


def get_uuid() -> uuid.UUID:
    return uuid.uuid4()


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=get_uuid
    )
    cluster_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("story_clusters.id", ondelete="CASCADE"), nullable=False, index=True
    )
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    named_entities: Mapped[list | dict] = mapped_column(JSON, default=list)
    extracted_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    speaker_or_actor: Mapped[str | None] = mapped_column(String(255), nullable=True)
    veracity: Mapped[str] = mapped_column(String(30), default="UNVERIFIED", index=True)
    confidence_score: Mapped[float] = mapped_column(Numeric(3, 2), default=0.50)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    cluster: Mapped["StoryCluster"] = relationship("StoryCluster", back_populates="claims")
    fact_checks: Mapped[list["FactCheck"]] = relationship(
        "FactCheck", back_populates="claim", cascade="all, delete-orphan"
    )


class FactCheck(Base):
    __tablename__ = "fact_checks"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=get_uuid
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    supporting_raw_article_ids: Mapped[list] = mapped_column(JSON, default=list)
    contradicting_raw_article_ids: Mapped[list] = mapped_column(JSON, default=list)
    verdict: Mapped[str] = mapped_column(String(30), nullable=False)
    verification_rationale: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    claim: Mapped["Claim"] = relationship("Claim", back_populates="fact_checks")
