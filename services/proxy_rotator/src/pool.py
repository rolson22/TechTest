import asyncio

import httpx
import structlog

from shared.redis_client import get_redis

log = structlog.get_logger()

PROXY_KEY = "proxies:available"
HEALTH_CHECK_URL = "https://httpbin.org/ip"
HEALTH_CHECK_TIMEOUT = 10


async def load_proxies_from_url(url: str) -> list[str]:
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(url)
        resp.raise_for_status()
    lines = [line.strip() for line in resp.text.splitlines() if line.strip()]
    return lines


async def load_proxies_from_file(path: str) -> list[str]:
    with open(path) as f:
        return [line.strip() for line in f if line.strip()]


async def check_proxy(proxy: str) -> bool:
    try:
        async with httpx.AsyncClient(proxies={"all://": f"http://{proxy}"}, timeout=HEALTH_CHECK_TIMEOUT) as client:
            resp = await client.get(HEALTH_CHECK_URL)
            return resp.status_code == 200
    except Exception:
        return False


async def refresh_pool(proxy_source: str) -> None:
    log.info("pool_refresh_start")

    if proxy_source.startswith("http://") or proxy_source.startswith("https://"):
        candidates = await load_proxies_from_url(proxy_source)
    else:
        candidates = await load_proxies_from_file(proxy_source)

    log.info("pool_candidates_loaded", count=len(candidates))

    results = await asyncio.gather(*[check_proxy(p) for p in candidates], return_exceptions=True)

    healthy = [p for p, ok in zip(candidates, results) if ok is True]
    log.info("pool_health_checked", healthy=len(healthy), total=len(candidates))

    redis = await get_redis()
    async with redis.pipeline(transaction=True) as pipe:
        pipe.delete(PROXY_KEY)
        if healthy:
            pipe.sadd(PROXY_KEY, *healthy)
        await pipe.execute()

    log.info("pool_updated", size=len(healthy))


async def run_health_loop(proxy_source: str, interval: int = 300) -> None:
    while True:
        try:
            await refresh_pool(proxy_source)
        except Exception as exc:
            log.error("pool_refresh_error", error=str(exc))
        await asyncio.sleep(interval)
