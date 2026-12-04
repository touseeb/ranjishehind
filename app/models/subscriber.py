import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


def get_uuid() -> uuid.UUID:
    return uuid.uuid4()


class Subscriber(Base):
    __tablename__ = "subscribers"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=get_uuid
    )
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    whatsapp_number: Mapped[str | None] = mapped_column(String(30), unique=True, nullable=True)
    channel: Mapped[str] = mapped_column(String(20), default="EMAIL")
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    confirmation_token: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    subscribed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    unsubscribed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("idx_subscribers_active", "is_active", "is_confirmed"),
    )


class Correction(Base):
    __tablename__ = "corrections"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=get_uuid
    )
    article_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("published_articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    correction_text_urdu: Mapped[str] = mapped_column(Text, nullable=False)
    correction_text_english: Mapped[str] = mapped_column(Text, nullable=False)
    original_text_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    announced_at_ist: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    article: Mapped["PublishedArticle"] = relationship("PublishedArticle", back_populates="corrections")


class CorrectionReport(Base):
    """Reader-submitted factual review request, shown to editors on the admin dashboard."""
    __tablename__ = "correction_reports"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=get_uuid
    )
    article_ref: Mapped[str] = mapped_column(String(500), nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    reporter_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reporter_email: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )
