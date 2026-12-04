import os
import shutil
from pathlib import Path
from typing import AsyncGenerator, Any
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool
from loguru import logger
from app.core.config import settings


def normalize_database_url(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Normalize PostgreSQL/SQLite URLs and extract asyncpg SSL connect_args."""
    url = (raw_url or "").strip()
    connect_args: dict[str, Any] = {}

    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://") and "+asyncpg" not in url.split("://", 1)[0]:
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]

    if url.startswith("postgresql+asyncpg://"):
        parsed = urlparse(url)
        query_pairs = parse_qsl(parsed.query, keep_blank_values=True)
        kept_pairs: list[tuple[str, str]] = []
        for k, v in query_pairs:
            kl = k.lower()
            if kl == "sslmode":
                if v.lower() in {"require", "verify-ca", "verify-full"}:
                    connect_args["ssl"] = "require"
            elif kl == "channel_binding":
                # asyncpg does not accept channel_binding as a URL query parameter
                continue
            else:
                kept_pairs.append((k, v))
        url = urlunparse(parsed._replace(query=urlencode(kept_pairs)))

    return url, connect_args


db_url, connect_args = normalize_database_url(settings.DATABASE_URL)
is_vercel = bool(os.environ.get("VERCEL"))

# Handle Vercel serverless read-only filesystem if SQLite fallback is used
if is_vercel and db_url.startswith("sqlite"):
    logger.warning(
        "Running on Vercel with SQLite DATABASE_URL; writes are ephemeral. "
        "Configure a PostgreSQL DATABASE_URL for persistent production storage."
    )
    tmp_db = Path("/tmp/ranjish.db")
    if not tmp_db.exists():
        src_db = Path(__file__).resolve().parent.parent.parent / "ranjish.db"
        if src_db.exists():
            shutil.copy2(src_db, tmp_db)
    db_url = "sqlite+aiosqlite:////tmp/ranjish.db"

is_sqlite = db_url.startswith("sqlite")

engine_kwargs: dict[str, Any] = {
    "echo": settings.DEBUG and settings.ENVIRONMENT == "development",
}
if connect_args:
    engine_kwargs["connect_args"] = connect_args

if not is_sqlite:
    if is_vercel or settings.ENVIRONMENT == "production":
        # Serverless functions should not hold long-lived connection pools across freezes
        engine_kwargs["poolclass"] = NullPool
    else:
        engine_kwargs.update({
            "pool_size": 10,
            "max_overflow": 20,
            "pool_pre_ping": True,
        })

engine = create_async_engine(db_url, **engine_kwargs)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
