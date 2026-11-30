import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    String,
    Text,
    Boolean,
    Numeric,
    DateTime,
    BigInteger,
    ForeignKey,
    Index,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


def get_uuid() -> uuid.UUID:
    return uuid.uuid4()


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=get_uuid
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    base_url: Mapped[str] = mapped_column(String(255), nullable=False)
    feed_url: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    feed_type: Mapped[str] = mapped_column(String(20), default="RSS")
    tier: Mapped[str] = mapped_column(String(30), default="TIER_2_NATIONAL")
    trust_weight: Mapped[float] = mapped_column(Numeric(3, 2), default=1.00)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    raw_articles: Mapped[list["RawArticle"]] = relationship("RawArticle", back_populates="source")


class RawArticle(Base):
    __tablename__ = "raw_articles"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=get_uuid
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False
    )
    external_id: Mapped[str | None] = mapped_column(String(500), nullable=True)
    url: Mapped[str] = mapped_column(String(1000), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    published_at_source: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )
    content_raw: Mapped[str] = mapped_column(Text, nullable=False)
    content_clean: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="en")
    simhash_64: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)

    source: Mapped["Source"] = relationship("Source", back_populates="raw_articles")
    cluster_links: Mapped[list["ClusterArticle"]] = relationship(
        "ClusterArticle", back_populates="raw_article"
    )

    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_source_external"),
    )
