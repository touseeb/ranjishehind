import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select
from app.main import app
from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine, Base
from app.models.user import User
from app.models.source import Source


@pytest.fixture(scope="function", autouse=True)
async def prepare_database():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.mark.asyncio
async def test_settings_loaded():
    assert settings.APP_NAME == "Ranjish-e-Hind"
    assert settings.TIMEZONE == "Asia/Kolkata"


@pytest.mark.asyncio
async def test_user_model_crud():
    async with AsyncSessionLocal() as session:
        user = User(
            email="test_user@ranjish.org",
            password_hash="not-a-real-hash",
            full_name="Test Editor",
            role="EDITOR",
        )
        session.add(user)
        await session.commit()

        stmt = select(User).where(User.email == "test_user@ranjish.org")
        fetched = (await session.execute(stmt)).scalar_one_or_none()
        assert fetched is not None
        assert fetched.full_name == "Test Editor"


@pytest.mark.asyncio
async def test_health_api():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["database"] == "connected"
