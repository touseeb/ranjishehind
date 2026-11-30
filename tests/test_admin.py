"""Phase 7 tests: Admin authentication, dashboard, source management, and controls."""
import pytest
import uuid
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.core.database import AsyncSessionLocal, engine, Base
from app.core.security import hash_password
from app.models.user import User
from app.models.source import Source


@pytest.fixture(scope="function", autouse=True)
async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.mark.asyncio
async def test_admin_login_flow():
    # 1. Create editor user
    async with AsyncSessionLocal() as session:
        user = User(
            email="editor@ranjish.org",
            password_hash=hash_password("editor-secret-123"),
            full_name="Senior Editor",
            role="ADMIN",
            is_active=True,
        )
        session.add(user)
        await session.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # GET login page
        resp = await client.get("/admin/login")
        assert resp.status_code == 200
        assert "Editorial Studio & Admin Portal" in resp.text

        # Invalid login
        bad_resp = await client.post(
            "/admin/login",
            data={"email": "editor@ranjish.org", "password": "wrong-password"},
        )
        assert bad_resp.status_code == 400
        assert "Invalid email or password" in bad_resp.text

        # Valid login
        good_resp = await client.post(
            "/admin/login",
            data={"email": "editor@ranjish.org", "password": "editor-secret-123"},
            follow_redirects=False,
        )
        assert good_resp.status_code == 303
        assert "access_token" in good_resp.cookies
        token = good_resp.cookies["access_token"]

        # Authenticated dashboard access
        dash_resp = await client.get("/admin", cookies={"access_token": token})
        assert dash_resp.status_code == 200
        assert "Autonomous Newsroom Overview" in dash_resp.text
        assert "editor@ranjish.org" in dash_resp.text


@pytest.mark.asyncio
async def test_admin_unauthorized_redirect():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Accessing /admin without cookie should redirect to /admin/login
        resp = await client.get("/admin", follow_redirects=False)
        assert resp.status_code == 307
        assert resp.headers["location"] == "/admin/login"


@pytest.mark.asyncio
async def test_admin_manage_sources():
    async with AsyncSessionLocal() as session:
        user = User(
            email="admin@ranjish.org",
            password_hash=hash_password("admin-pass"),
            full_name="Admin",
            role="SUPER_ADMIN",
            is_active=True,
        )
        session.add(user)

        src = Source(
            name="Test Wire",
            base_url="https://testwire.com",
            feed_url="https://testwire.com/rss",
            feed_type="RSS",
            is_active=True,
        )
        session.add(src)
        await session.commit()
        src_id = src.id

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Login to get token
        login_res = await client.post(
            "/admin/login",
            data={"email": "admin@ranjish.org", "password": "admin-pass"},
            follow_redirects=False,
        )
        cookies = {"access_token": login_res.cookies["access_token"]}

        # List sources
        sources_resp = await client.get("/admin/sources", cookies=cookies)
        assert sources_resp.status_code == 200
        assert "Test Wire" in sources_resp.text

        # Toggle source
        toggle_resp = await client.post(
            f"/admin/sources/{src_id}/toggle",
            cookies=cookies,
            follow_redirects=False,
        )
        assert toggle_resp.status_code == 303

        # Add new source
        add_resp = await client.post(
            "/admin/sources/add",
            cookies=cookies,
            data={
                "name": "New Agency",
                "base_url": "https://newagency.org",
                "feed_url": "https://newagency.org/feed.xml",
                "feed_type": "RSS",
            },
            follow_redirects=False,
        )
        assert add_resp.status_code == 303


@pytest.mark.asyncio
async def test_admin_article_desk_and_edit_flow():
    from app.models.cluster import StoryCluster
    from app.models.edition import PublishedArticle
    from datetime import datetime, timezone

    async with AsyncSessionLocal() as session:
        user = User(
            email="desk@ranjish.org",
            password_hash=hash_password("desk-pass-123"),
            full_name="Chief Editor",
            role="ADMIN",
            is_active=True,
        )
        session.add(user)
        await session.flush()

        cluster = StoryCluster(
            canonical_title="Test Cluster For Editorial Desk",
            event_summary="Summary of test event.",
            category="NATIONAL",
            first_article_at=datetime.now(timezone.utc),
            last_article_at=datetime.now(timezone.utc),
        )
        session.add(cluster)
        await session.flush()

        article = PublishedArticle(
            cluster_id=cluster.id,
            slug="test-cluster-slug",
            category="NATIONAL",
            headline_urdu="سرخی ابتدائی",
            body_urdu="متن ابتدائی خبر۔",
            english_summary="Initial summary.",
            status="DRAFT",
            reviewed_by_editor=False,
            published_at_ist=datetime.now(timezone.utc),
            updated_at_ist=datetime.now(timezone.utc),
        )
        session.add(article)
        await session.commit()
        art_id = str(article.id)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Login
        login_res = await client.post(
            "/admin/login",
            data={"email": "desk@ranjish.org", "password": "desk-pass-123"},
            follow_redirects=False,
        )
        cookies = {"access_token": login_res.cookies["access_token"]}

        # List articles desk
        desk_resp = await client.get("/admin/articles", cookies=cookies)
        assert desk_resp.status_code == 200
        assert "سرخی ابتدائی" in desk_resp.text

        # View article edit page
        edit_view_resp = await client.get(f"/admin/articles/{art_id}/edit", cookies=cookies)
        assert edit_view_resp.status_code == 200
        assert "Human Editorial Review" in edit_view_resp.text

        # Submit editorial update
        update_resp = await client.post(
            f"/admin/articles/{art_id}/edit",
            cookies=cookies,
            data={
                "headline_urdu": "سرخی نظر ثانی شدہ",
                "subheadline_urdu": "ذیلی سرخی",
                "body_urdu": "نظر ثانی شدہ اردو متن برائے خبر۔",
                "english_summary": "Updated English summary.",
                "category": "ECONOMY",
                "status": "APPROVED",
                "editor_notes": "Reviewed and verified against official press bulletin.",
            },
            follow_redirects=False,
        )
        assert update_resp.status_code == 303

    # Verify persisted in database
    async with AsyncSessionLocal() as session:
        updated = await session.get(PublishedArticle, uuid.UUID(art_id))
        assert updated.status == "APPROVED"
        assert updated.reviewed_by_editor is True
        assert updated.headline_urdu == "سرخی نظر ثانی شدہ"
        assert updated.category == "ECONOMY"
