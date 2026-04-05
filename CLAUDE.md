# Store Web Scraper — Project Guide

## Project Overview

A scalable, distributed web scraping platform for retail stores. Handles JavaScript-rendered pages and rotating proxies across independent microservices.

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.12+ |
| JS Rendering | Playwright (async) |
| In-memory store | Redis |
| Persistent store | PostgreSQL |
| Containerization | Docker + Docker Compose |
| Proxy rotation | Rotating proxy pool (middleware layer) |

## Architecture

Microservices communicate via Redis pub/sub and task queues (Redis Streams or Celery + Redis broker).

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│  Scheduler   │────▶│  Scraper     │────▶│  Parser      │
│  Service     │     │  Service(s)  │     │  Service     │
└──────────────┘     └──────────────┘     └──────────────┘
                           │                     │
                    ┌──────▼──────┐       ┌──────▼──────┐
                    │  Proxy      │       │  PostgreSQL  │
                    │  Rotator    │       │  (storage)   │
                    └─────────────┘       └─────────────┘
                           │
                    ┌──────▼──────┐
                    │   Redis     │
                    │  (queues +  │
                    │   cache)    │
                    └─────────────┘
```

### Services

- **scheduler** — Enqueues scraping jobs on a schedule (APScheduler or cron-based)
- **scraper** — Fetches pages via Playwright; uses proxy rotator; pushes raw HTML/data to Redis
- **parser** — Consumes raw data from Redis, extracts structured fields, writes to PostgreSQL
- **proxy-rotator** — Manages proxy pool, health checks, rotation logic
- **api** (optional) — REST API to query stored data from PostgreSQL

## Repository Layout

```
.
├── CLAUDE.md
├── docker-compose.yml
├── .env.example
├── services/
│   ├── scheduler/
│   │   ├── Dockerfile
│   │   ├── requirements.txt
│   │   └── src/
│   ├── scraper/
│   │   ├── Dockerfile
│   │   ├── requirements.txt
│   │   └── src/
│   ├── parser/
│   │   ├── Dockerfile
│   │   ├── requirements.txt
│   │   └── src/
│   └── proxy_rotator/
│       ├── Dockerfile
│       ├── requirements.txt
│       └── src/
├── shared/
│   ├── models/          # SQLAlchemy models (shared across services)
│   ├── redis_client.py
│   └── config.py
└── migrations/          # Alembic DB migrations
```

## Development Commands

```bash
# Start all services
docker compose up --build

# Start a single service
docker compose up scraper --build

# Run migrations
docker compose run --rm parser alembic upgrade head

# Scale scrapers horizontally
docker compose up --scale scraper=4

# View logs
docker compose logs -f scraper

# Run tests for a service
docker compose run --rm scraper pytest

# Access PostgreSQL
docker compose exec postgres psql -U scraper -d scraperdb

# Access Redis CLI
docker compose exec redis redis-cli
```

## Coding Conventions

- All async I/O: use `asyncio` + `async/await` throughout; no blocking calls in async code
- Playwright: always use `async_playwright`; launch browser with `headless=True` in production
- Database access: SQLAlchemy 2.x async sessions via `asyncpg` driver
- Redis: `redis.asyncio` client
- Config: all settings via environment variables; use `pydantic-settings` (`BaseSettings`) for typed config — never hardcode credentials
- Error handling: catch and log scraping errors per-job; failed jobs go to a dead-letter queue in Redis for retry
- Logging: structured JSON logs via `structlog`

## Proxy Rotation Rules

- Each scraper worker requests a proxy from the proxy rotator before each request
- Proxies are health-checked on a schedule; failed proxies are removed from the pool
- Respect `retry-after` headers; back off on 429 responses
- User-agent rotation paired with proxy rotation

## JavaScript Rendering Guidelines

- Use Playwright `page.wait_for_load_state("networkidle")` for dynamic content
- Intercept and block unnecessary resources (images, fonts, analytics) to reduce load time:
  ```python
  await page.route("**/*.{png,jpg,woff2,gif}", lambda r: r.abort())
  ```
- Use `page.wait_for_selector(selector)` rather than fixed `asyncio.sleep` delays
- Reuse browser contexts per worker to reduce overhead; create a new context per domain session

## Data Flow

1. Scheduler enqueues `{store, url, job_id}` to Redis Stream `jobs:pending`
2. Scraper consumes job, fetches page via Playwright + proxy, pushes `{job_id, html, metadata}` to `jobs:raw`
3. Parser consumes raw data, extracts product fields (name, price, availability, etc.), upserts to PostgreSQL
4. Failures at any stage are written to `jobs:failed` with error details

## Environment Variables

See `.env.example`. Key variables:

```
POSTGRES_DSN=postgresql+asyncpg://scraper:pass@postgres:5432/scraperdb
REDIS_URL=redis://redis:6379/0
PROXY_LIST_URL=          # URL or file path to proxy list
PLAYWRIGHT_HEADLESS=true
LOG_LEVEL=INFO
```

## Adding a New Store

1. Create a parser module in `services/parser/src/stores/<store_name>.py`
2. Implement the `parse(html: str, metadata: dict) -> list[Product]` interface
3. Register the store slug in `services/parser/src/registry.py`
4. Add any store-specific Playwright interaction steps in `services/scraper/src/stores/<store_name>.py` if the default fetch is insufficient
5. Write tests in `services/parser/tests/stores/test_<store_name>.py`
