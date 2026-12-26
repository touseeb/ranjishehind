from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from fastapi.exception_handlers import http_exception_handler
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from loguru import logger
import os
from pathlib import Path

from app.core.config import settings
from app.core.database import engine, Base, get_db, AsyncSessionLocal
from app.publishing.automation import run_feed_poll_job, run_weekly_edition_job
from app.publishing.scheduler import build_scheduler
from app.publishing.storage import vercel_oidc_token


async def scheduled_feed_polling():
    async with AsyncSessionLocal() as session:
        try:
            logger.info("Executing scheduled feed polling cycle...")
            await run_feed_poll_job(session, trigger_source="SCHEDULER")
        except Exception as e:
            logger.error(f"Scheduled feed polling failed: {e}")


async def scheduled_weekly_publishing():
    async with AsyncSessionLocal() as session:
        try:
            logger.info("Executing scheduled weekly edition publishing cycle (Sunday 05:00 AM IST)...")
            await run_weekly_edition_job(session, trigger_source="SCHEDULER")
        except Exception as e:
            logger.error(f"Scheduled weekly publishing failed: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.APP_NAME} in {settings.ENVIRONMENT} mode...")
    # Verify database connection and create tables if in development
    async with engine.begin() as conn:
        try:
            if not settings.DATABASE_URL.startswith("sqlite"):
                await conn.execute(text('CREATE EXTENSION IF NOT EXISTS "uuid-ossp";'))
        except Exception as e:
            logger.warning(f"Note on extensions initialization: {e}")
        
        # Ensure all tables are created
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database connection and schema verified.")

    # Start background scheduler if enabled (disabled in testing or serverless environments)
    scheduler = None
    if settings.ENVIRONMENT != "testing" and not os.environ.get("VERCEL"):
        try:
            scheduler = build_scheduler(
                poll_feeds_fn=scheduled_feed_polling,
                publish_edition_fn=scheduled_weekly_publishing,
            )
            scheduler.start()
            logger.info("Autonomous publication scheduler started.")
        except Exception as e:
            logger.warning(f"Could not start background scheduler: {e}")

    yield

    logger.info("Shutting down application...")
    if scheduler and scheduler.running:
        scheduler.shutdown()
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    description="Autonomous Urdu Digital Newspaper Platform",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs" if settings.DEBUG else None,
    redoc_url="/api/redoc" if settings.DEBUG else None,
)

PUBLIC_PAGES = {"/", "/archive", "/corrections", "/about", "/sitemap.xml", "/feed.xml", "/robots.txt"}


@app.middleware("http")
async def capture_vercel_oidc_token(request, call_next):
    vercel_oidc_token.set(request.headers.get("x-vercel-oidc-token"))
    response = await call_next(request)
    if request.method == "GET" and response.status_code == 200:
        path = request.url.path
        if path.startswith("/static/") and (request.query_params.get("v") or path.endswith(".woff2")):
            response.headers["Cache-Control"] = "public, max-age=31536000, s-maxage=31536000, immutable"
        elif path in PUBLIC_PAGES or path.startswith(("/article/", "/edition/", "/static/")):
            # Served from Vercel's edge near the reader; refreshed every 5 minutes, never more than about an hour old
            response.headers["Cache-Control"] = "public, max-age=0, s-maxage=300, stale-while-revalidate=3600"
    return response


# Ensure static directories exist if filesystem is writable
try:
    os.makedirs("static/css", exist_ok=True)
    os.makedirs("static/fonts", exist_ok=True)
    os.makedirs("templates/public", exist_ok=True)
    os.makedirs("templates/pdf", exist_ok=True)
    os.makedirs("editions_pdf", exist_ok=True)
except OSError:
    pass

ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT_DIR / "static" if (ROOT_DIR / "static").exists() else Path("static")
EDITIONS_DIR = ROOT_DIR / "editions_pdf" if (ROOT_DIR / "editions_pdf").exists() else Path("editions_pdf")

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
if EDITIONS_DIR.exists():
    app.mount("/editions_pdf", StaticFiles(directory=str(EDITIONS_DIR)), name="editions_pdf")

from app.web.routes_public import router as public_router, templates
from app.web.routes_cron import router as cron_router

# FastAPI answers HEAD with 405 unless asked; crawlers and link previews use it
for route in public_router.routes:
    if "GET" in route.methods:
        route.methods.add("HEAD")
app.include_router(public_router)
app.include_router(cron_router)


@app.exception_handler(StarletteHTTPException)
async def error_page(request, exc):
    """Readers who follow a dead link get a page with a way back, not JSON."""
    if exc.status_code == 404 and not request.url.path.startswith(("/api/", "/static/")):
        return templates.TemplateResponse(request=request, name="public/404.html", status_code=404)
    return await http_exception_handler(request, exc)


@app.get("/api/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"
    
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
        "timezone": settings.TIMEZONE,
        "database": db_status,
    }
