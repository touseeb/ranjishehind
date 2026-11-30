import os
import shutil
from pathlib import Path
from typing import AsyncGenerator, Any
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings

db_url = settings.DATABASE_URL

# Handle Vercel serverless read-only filesystem for SQLite
if os.environ.get("VERCEL") and db_url.startswith("sqlite"):
    tmp_db = Path("/tmp/ranjish.db")
    if not tmp_db.exists():
        src_db = Path(__file__).resolve().parent.parent.parent / "ranjish.db"
        if src_db.exists():
            shutil.copy2(src_db, tmp_db)
    db_url = "sqlite+aiosqlite:////tmp/ranjish.db"

is_sqlite = db_url.startswith("sqlite")

engine_kwargs: dict[str, Any] = {"echo": settings.DEBUG and settings.ENVIRONMENT == "development"}
if not is_sqlite:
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
