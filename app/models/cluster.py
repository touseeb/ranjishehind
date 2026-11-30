import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    String,
    Text,
    Boolean,
    Numeric,
    DateTime,
    BigInteger,
    Integer,
    ForeignKey,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


def get_uuid() -> uuid.UUID:
    return uuid.uuid4()


class StoryCluster(Base):
    __tablename__ = "story_clusters"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=get_uuid
    )
    canonical_title: Mapped[str] = mapped_column(String(500), nullable=False)
    event_summary: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="NATIONAL", index=True)
    cluster_fingerprint: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    first_article_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_article_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    article_count: Mapped[int] = mapped_column(Integer, default=1)
    source_diversity_count: Mapped[int] = mapped_column(Integer, default=1)
    is_breaking_candidate: Mapped[bool] = mapped_column(Boolean, default=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    article_links: Mapped[list["ClusterArticle"]] = relationship(
        "ClusterArticle", back_populates="cluster", cascade="all, delete-orphan"
    )
    claims: Mapped[list["Claim"]] = relationship(
        "Claim", back_populates="cluster", cascade="all, delete-orphan"
    )
    score: Mapped["StoryScore"] = relationship(
        "StoryScore", back_populates="cluster", uselist=False, cascade="all, delete-orphan"
    )
    published_article: Mapped["PublishedArticle"] = relationship(
        "PublishedArticle", back_populates="cluster", uselist=False
    )


class ClusterArticle(Base):
    __tablename__ = "cluster_articles"

    cluster_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("story_clusters.id", ondelete="CASCADE"), primary_key=True
    )
    raw_article_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("raw_articles.id", ondelete="RESTRICT"), primary_key=True
    )
    similarity_score: Mapped[float] = mapped_column(Numeric(4, 3), default=1.000)
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    cluster: Mapped["StoryCluster"] = relationship("StoryCluster", back_populates="article_links")
    raw_article: Mapped["RawArticle"] = relationship("RawArticle", back_populates="cluster_links")
