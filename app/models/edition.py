import uuid
from datetime import datetime, date, timezone
from sqlalchemy import (
    String,
    Text,
    Boolean,
    Integer,
    Date,
    DateTime,
    JSON,
    ForeignKey,
    Index,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


def get_uuid() -> uuid.UUID:
    return uuid.uuid4()


class Edition(Base):
    __tablename__ = "editions"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=get_uuid
    )
    edition_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    publish_date_ist: Mapped[date] = mapped_column(Date, unique=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT", index=True)
    editorial_intro_urdu: Mapped[str | None] = mapped_column(Text, nullable=True)
    editorial_intro_english_brief: Mapped[str | None] = mapped_column(Text, nullable=True)
    pdf_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    pdf_checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pdf_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    storage_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True, index=True)
    verification_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    published_at_ist: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    edition_stories: Mapped[list["EditionStory"]] = relationship(
        "EditionStory", back_populates="edition", cascade="all, delete-orphan"
    )


class PublishedArticle(Base):
    __tablename__ = "published_articles"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=get_uuid
    )
    cluster_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("story_clusters.id", ondelete="RESTRICT"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), default="APPROVED", index=True)
    reviewed_by_editor: Mapped[bool] = mapped_column(Boolean, default=True)
    editor_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_breaking: Mapped[bool] = mapped_column(Boolean, default=False)
    headline_urdu: Mapped[str] = mapped_column(Text, nullable=False)
    subheadline_urdu: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_urdu: Mapped[str] = mapped_column(Text, nullable=False)
    english_summary: Mapped[str] = mapped_column(Text, nullable=False)
    key_takeaways_urdu: Mapped[list] = mapped_column(JSON, default=list)
    sources_cited: Mapped[list] = mapped_column(JSON, default=list)
    fact_check_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    view_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    published_at_ist: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    updated_at_ist: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    cluster: Mapped["StoryCluster"] = relationship("StoryCluster", back_populates="published_article")
    edition_links: Mapped[list["EditionStory"]] = relationship(
        "EditionStory", back_populates="article"
    )
    corrections: Mapped[list["Correction"]] = relationship(
        "Correction", back_populates="article", cascade="all, delete-orphan"
    )


class EditionStory(Base):
    __tablename__ = "edition_stories"

    edition_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("editions.id", ondelete="CASCADE"), primary_key=True
    )
    article_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("published_articles.id", ondelete="RESTRICT"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    section_page: Mapped[int] = mapped_column(Integer, default=1)
    is_lead_story: Mapped[bool] = mapped_column(Boolean, default=False)

    edition: Mapped["Edition"] = relationship("Edition", back_populates="edition_stories")
    article: Mapped["PublishedArticle"] = relationship("PublishedArticle", back_populates="edition_links")

    __table_args__ = (
        UniqueConstraint("edition_id", "position", name="uq_edition_position"),
    )
