import asyncio
import json

import structlog

from shared.config import settings
from shared.redis_client import close_redis, get_redis
from src.browser import new_context

log = structlog.get_logger()

CONSUMER_GROUP = "scrapers"
CONSUMER_NAME = "scraper-1"
STREAM_PENDING = "jobs:pending"
STREAM_RAW = "jobs:raw"
STREAM_FAILED = "jobs:failed"
PROXY_KEY = "proxies:available"


async def get_proxy() -> str | None:
    redis = await get_redis()
    return await redis.srandmember(PROXY_KEY)


async def fetch_page(url: str, store: str, proxy: str | None) -> str:
    # Allow store-specific fetch overrides
    try:
        mod = __import__(f"src.stores.{store}", fromlist=["fetch"])
        fetch_fn = getattr(mod, "fetch", None)
    except ModuleNotFoundError:
        fetch_fn = None

    ctx = await new_context(proxy_url=proxy)
    try:
        page = await ctx.new_page()
        if fetch_fn:
            html = await fetch_fn(page, url)
        else:
            await page.goto(url, wait_until="networkidle", timeout=30_000)
            html = await page.content()
        return html
    finally:
        await ctx.close()


async def process_job(job: dict) -> None:
    job_id = job["job_id"]
    store = job["store"]
    url = job["url"]
    log.info("scraping", job_id=job_id, store=store, url=url)

    redis = await get_redis()
    proxy = await get_proxy()

    try:
        html = await fetch_page(url, store, proxy)
        await redis.xadd(STREAM_RAW, {"job_id": job_id, "store": store, "url": url, "html": html})
        log.info("scrape_done", job_id=job_id)
    except Exception as exc:
        log.error("scrape_failed", job_id=job_id, error=str(exc))
        await redis.xadd(STREAM_FAILED, {"job_id": job_id, "store": store, "error": str(exc)})


async def main() -> None:
    structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(settings.log_level))
    log.info("scraper_starting")

    redis = await get_redis()

    # Ensure the consumer group exists
    try:
        await redis.xgroup_create(STREAM_PENDING, CONSUMER_GROUP, id="0", mkstream=True)
    except Exception:
        pass  # Group already exists

    log.info("scraper_ready")

    while True:
        entries = await redis.xreadgroup(
            CONSUMER_GROUP, CONSUMER_NAME, {STREAM_PENDING: ">"}, count=1, block=5000
        )
        if not entries:
            continue

        for _stream, messages in entries:
            for msg_id, fields in messages:
                try:
                    await process_job(fields)
                    await redis.xack(STREAM_PENDING, CONSUMER_GROUP, msg_id)
                except Exception as exc:
                    log.error("job_error", msg_id=msg_id, error=str(exc))


if __name__ == "__main__":
    asyncio.run(main())
