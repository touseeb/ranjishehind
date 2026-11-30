"""APScheduler-based scheduler for Ranjish-e-Hind.

Schedule:
  - Feed polling: every 30 minutes (Mon–Sat)
  - Edition publishing: Sunday 05:00 AM IST (Asia/Kolkata)
  - Breaking news check: every 2 hours
"""
from __future__ import annotations
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from loguru import logger
import pytz

IST = pytz.timezone("Asia/Kolkata")


def build_scheduler(
    poll_feeds_fn,
    publish_edition_fn,
    breaking_news_fn=None,
) -> AsyncIOScheduler:
    """Create and configure the APScheduler instance.

    Args:
        poll_feeds_fn: Async callable — runs the feed polling pipeline.
        publish_edition_fn: Async callable — runs the full edition publishing pipeline.
        breaking_news_fn: Optional async callable — checks and publishes breaking news.

    Returns:
        Configured AsyncIOScheduler (not yet started).
    """
    scheduler = AsyncIOScheduler(timezone=IST)

    # Feed polling: every 30 minutes, Mon-Sat
    scheduler.add_job(
        poll_feeds_fn,
        CronTrigger(day_of_week="mon-sat", minute="*/30", timezone=IST),
        id="feed_polling",
        name="RSS Feed Polling",
        replace_existing=True,
        misfire_grace_time=300,  # 5 minutes grace
    )

    # Weekly edition: every Sunday at 05:00 AM IST
    scheduler.add_job(
        publish_edition_fn,
        CronTrigger(day_of_week="sun", hour=5, minute=0, timezone=IST),
        id="weekly_edition",
        name="Weekly Edition Publishing",
        replace_existing=True,
        misfire_grace_time=1800,  # 30 minutes grace
    )

    # Breaking news check: every 2 hours, every day
    if breaking_news_fn:
        scheduler.add_job(
            breaking_news_fn,
            CronTrigger(hour="*/2", timezone=IST),
            id="breaking_news",
            name="Breaking News Check",
            replace_existing=True,
            misfire_grace_time=600,
        )

    logger.info("APScheduler configured: feed polling (30min Mon-Sat), edition (Sun 05:00 IST)")
    return scheduler
