from playwright.async_api import Browser, BrowserContext, async_playwright

from shared.config import settings

_browser: Browser | None = None


async def get_browser() -> Browser:
    global _browser
    if _browser is None:
        pw = await async_playwright().start()
        _browser = await pw.chromium.launch(headless=settings.playwright_headless)
    return _browser


async def new_context(proxy_url: str | None = None) -> BrowserContext:
    browser = await get_browser()
    proxy = {"server": proxy_url} if proxy_url else None
    ctx = await browser.new_context(
        proxy=proxy,
        user_agent=_random_user_agent(),
    )
    # Block unnecessary resources to speed up page loads
    await ctx.route(
        "**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2,ttf,eot}",
        lambda route: route.abort(),
    )
    return ctx


def _random_user_agent() -> str:
    agents = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    ]
    import random
    return random.choice(agents)
