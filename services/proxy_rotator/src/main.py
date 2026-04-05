import asyncio

import structlog

from shared.config import settings
from shared.redis_client import close_redis
from src.pool import run_health_loop

log = structlog.get_logger()

HEALTH_CHECK_INTERVAL = 300  # seconds


async def main() -> None:
    structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(settings.log_level))

    if not settings.proxy_list_url:
        log.warning("no_proxy_source_configured", hint="Set PROXY_LIST_URL in .env to enable proxy rotation")
        await asyncio.Event().wait()
        return

    log.info("proxy_rotator_starting", source=settings.proxy_list_url)

    try:
        await run_health_loop(settings.proxy_list_url, interval=HEALTH_CHECK_INTERVAL)
    finally:
        await close_redis()


if __name__ == "__main__":
    asyncio.run(main())
