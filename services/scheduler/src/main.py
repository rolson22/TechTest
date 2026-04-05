import asyncio
import json
import uuid

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from shared.config import settings
from shared.redis_client import close_redis, get_redis

log = structlog.get_logger()

# Registry of stores and their target URLs to scrape on schedule.
# Add entries here to schedule new stores.
STORE_JOBS: list[dict] = [
    # {"store": "example", "url": "https://example.com/products", "cron": "0 */6 * * *"},
]


async def enqueue_job(store: str, url: str) -> None:
    redis = await get_redis()
    job = {"job_id": str(uuid.uuid4()), "store": store, "url": url}
    await redis.xadd("jobs:pending", job)
    log.info("job_enqueued", store=store, url=url, job_id=job["job_id"])


def make_job_fn(store: str, url: str):
    async def _job():
        await enqueue_job(store, url)

    return _job


async def main() -> None:
    structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(settings.log_level))
    log.info("scheduler_starting", jobs=len(STORE_JOBS))

    scheduler = AsyncIOScheduler()

    for entry in STORE_JOBS:
        scheduler.add_job(
            make_job_fn(entry["store"], entry["url"]),
            "cron",
            **_parse_cron(entry["cron"]),
            id=f"{entry['store']}-{entry['url']}",
        )

    scheduler.start()
    log.info("scheduler_started")

    try:
        await asyncio.Event().wait()
    finally:
        scheduler.shutdown()
        await close_redis()


def _parse_cron(cron: str) -> dict:
    minute, hour, day, month, day_of_week = cron.split()
    return {
        "minute": minute,
        "hour": hour,
        "day": day,
        "month": month,
        "day_of_week": day_of_week,
    }


if __name__ == "__main__":
    asyncio.run(main())
