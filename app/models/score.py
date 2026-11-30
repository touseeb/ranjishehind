import uuid
from datetime import datetime, timezone
from sqlalchemy import (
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


class StoryScore(Base):
    __tablename__ = "story_scores"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=get_uuid
    )
    cluster_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("story_clusters.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    national_significance: Mapped[float] = mapped_column(Numeric(3, 2), default=0.50)
    international_relevance: Mapped[float] = mapped_column(Numeric(3, 2), default=0.50)
    public_impact: Mapped[float] = mapped_column(Numeric(3, 2), default=0.50)
    urgency_severity: Mapped[float] = mapped_column(Numeric(3, 2), default=0.50)
    source_diversity_factor: Mapped[float] = mapped_column(Numeric(3, 2), default=0.50)
    aggregate_score: Mapped[float] = mapped_column(Numeric(4, 2), default=50.00, index=True)
    scoring_notes: Mapped[dict] = mapped_column(JSON, default=dict)
    scored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    cluster: Mapped["StoryCluster"] = relationship("StoryCluster", back_populates="score")
