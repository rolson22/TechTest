import asyncio

import structlog
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from shared.config import settings
from shared.models.product import Product
from shared.redis_client import close_redis, get_redis
from src.registry import get_parser

log = structlog.get_logger()

CONSUMER_GROUP = "parsers"
CONSUMER_NAME = "parser-1"
STREAM_RAW = "jobs:raw"
STREAM_FAILED = "jobs:failed"


def make_session_factory():
    engine = create_async_engine(settings.postgres_dsn, pool_pre_ping=True)
    return async_sessionmaker(engine, expire_on_commit=False)


async def upsert_products(session: AsyncSession, products: list[Product]) -> None:
    for product in products:
        stmt = (
            insert(Product)
            .values(
                store=product.store,
                sku=product.sku,
                name=product.name,
                price=product.price,
                availability=product.availability,
                url=product.url,
            )
            .on_conflict_do_update(
                index_elements=["store", "sku"],
                set_={"name": product.name, "price": product.price, "availability": product.availability},
            )
        )
        await session.execute(stmt)
    await session.commit()


async def process_message(fields: dict, session_factory) -> None:
    job_id = fields.get("job_id", "unknown")
    store = fields["store"]
    html = fields["html"]
    metadata = {"url": fields.get("url", ""), "job_id": job_id}

    log.info("parsing", job_id=job_id, store=store)

    try:
        parser = get_parser(store)
        products = parser(html, metadata)
        log.info("parsed", job_id=job_id, store=store, count=len(products))

        async with session_factory() as session:
            await upsert_products(session, products)
    except Exception as exc:
        log.error("parse_failed", job_id=job_id, store=store, error=str(exc))
        redis = await get_redis()
        await redis.xadd(STREAM_FAILED, {"job_id": job_id, "store": store, "error": str(exc)})
        raise


async def main() -> None:
    structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(settings.log_level))
    log.info("parser_starting")

    session_factory = make_session_factory()
    redis = await get_redis()

    try:
        await redis.xgroup_create(STREAM_RAW, CONSUMER_GROUP, id="0", mkstream=True)
    except Exception:
        pass

    log.info("parser_ready")

    while True:
        entries = await redis.xreadgroup(
            CONSUMER_GROUP, CONSUMER_NAME, {STREAM_RAW: ">"}, count=1, block=5000
        )
        if not entries:
            continue

        for _stream, messages in entries:
            for msg_id, fields in messages:
                try:
                    await process_message(fields, session_factory)
                    await redis.xack(STREAM_RAW, CONSUMER_GROUP, msg_id)
                except Exception:
                    pass  # Error already logged and written to failed stream


if __name__ == "__main__":
    asyncio.run(main())
