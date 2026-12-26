import asyncio
from sqlalchemy import select
from app.core.database import AsyncSessionLocal, engine, Base
from app.models.source import Source
from app.publishing.daily import KERALA_SOURCES

DEFAULT_SOURCES = [
    {
        "name": "The Hindu (National)",
        "base_url": "https://www.thehindu.com",
        "feed_url": "https://www.thehindu.com/news/national/feeder/default.rss",
        "tier": "TIER_2_NATIONAL",
        "trust_weight": 1.30,
        "feed_type": "RSS",
    },
    {
        "name": "Indian Express (National)",
        "base_url": "https://indianexpress.com",
        "feed_url": "https://indianexpress.com/section/india/feed/",
        "tier": "TIER_2_NATIONAL",
        "trust_weight": 1.25,
        "feed_type": "RSS",
    },
    {
        "name": "BBC News (World & South Asia)",
        "base_url": "https://www.bbc.com",
        "feed_url": "https://feeds.bbci.co.uk/news/world/rss.xml",
        "tier": "TIER_2_NATIONAL",
        "trust_weight": 1.40,
        "feed_type": "RSS",
    },
    {
        "name": "LiveLaw (Top Stories)",
        "base_url": "https://www.livelaw.in",
        "feed_url": "https://www.livelaw.in/category/top-stories/feed",
        "tier": "TIER_3_REGIONAL",
        "trust_weight": 1.35,
        "feed_type": "RSS",
    },
    {
        "name": "Down to Earth (Environment)",
        "base_url": "https://www.downtoearth.org.in",
        "feed_url": "https://www.downtoearth.org.in/stories.rss?time-period=last-7-days",
        "tier": "TIER_3_REGIONAL",
        "trust_weight": 1.20,
        "feed_type": "RSS",
    },
    {
        "name": "Google News India (Aggregated Wire)",
        "base_url": "https://news.google.com",
        "feed_url": "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en",
        "tier": "TIER_1_WIRE",
        "trust_weight": 1.20,
        "feed_type": "RSS",
    },
    # Independent national outlets: the 2-source verification rule needs overlapping coverage.
    {
        "name": "Hindustan Times (India)",
        "base_url": "https://www.hindustantimes.com",
        "feed_url": "https://www.hindustantimes.com/feeds/rss/india-news/rssfeed.xml",
        "tier": "TIER_2_NATIONAL",
        "trust_weight": 1.20,
        "feed_type": "RSS",
    },
    {
        "name": "NDTV (India)",
        "base_url": "https://www.ndtv.com",
        "feed_url": "https://feeds.feedburner.com/ndtvnews-india-news",
        "tier": "TIER_2_NATIONAL",
        "trust_weight": 1.15,
        "feed_type": "RSS",
    },
    {
        "name": "Times of India (India)",
        "base_url": "https://timesofindia.indiatimes.com",
        "feed_url": "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms",
        "tier": "TIER_2_NATIONAL",
        "trust_weight": 1.15,
        "feed_type": "RSS",
    },
    {
        "name": "India Today (India)",
        "base_url": "https://www.indiatoday.in",
        "feed_url": "https://www.indiatoday.in/rss/1206578",
        "tier": "TIER_2_NATIONAL",
        "trust_weight": 1.15,
        "feed_type": "RSS",
    },
    {
        "name": "Mint (News)",
        "base_url": "https://www.livemint.com",
        "feed_url": "https://www.livemint.com/rss/news",
        "tier": "TIER_2_NATIONAL",
        "trust_weight": 1.20,
        "feed_type": "RSS",
    },
    {
        "name": "Al Jazeera (World)",
        "base_url": "https://www.aljazeera.com",
        "feed_url": "https://www.aljazeera.com/xml/rss/all.xml",
        "tier": "TIER_2_NATIONAL",
        "trust_weight": 1.20,
        "feed_type": "RSS",
    },
]


async def seed_sources():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        created_count = 0
        for item in DEFAULT_SOURCES + KERALA_SOURCES:
            stmt = select(Source).where(Source.feed_url == item["feed_url"])
            existing = (await session.execute(stmt)).scalar_one_or_none()
            if not existing:
                src = Source(**item)
                session.add(src)
                created_count += 1

        await session.commit()
        print(f"Seeding complete: Added {created_count} new trusted sources.")


if __name__ == "__main__":
    asyncio.run(seed_sources())
