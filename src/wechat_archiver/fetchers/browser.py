from ..config import Settings
from ..errors import ArchiveError, ErrorCode
from ..models import FetchResult
from ..url_policy import normalize_redirect_url


async def fetch_article_with_browser(url: str, settings: Settings) -> FetchResult:
    """Explicit, single-attempt browser fallback. It is never called by default."""

    try:
        from playwright.async_api import TimeoutError as PlaywrightTimeoutError
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise ArchiveError(
            ErrorCode.BROWSER_UNAVAILABLE,
            "浏览器回退未安装。请安装 browser 依赖并执行 playwright install chromium。",
        ) from exc

    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent=settings.user_agent,
                locale="zh-CN",
                service_workers="block",
            )
            page = await context.new_page()
            response = await page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=int(settings.page_total_timeout_seconds * 1000),
            )
            if response is not None and response.status == 429:
                raise ArchiveError(
                    ErrorCode.RATE_LIMITED,
                    "平台提示访问过于频繁，浏览器回退已停止。",
                )
            final_url = normalize_redirect_url(
                url,
                page.url,
                settings.allowed_article_hosts,
            )
            html = await page.content()
            await context.close()
            await browser.close()
            if len(html.encode("utf-8")) > settings.page_max_bytes:
                raise ArchiveError(ErrorCode.FETCH_REJECTED, "浏览器页面超过允许的大小。")
            return FetchResult(html=html, final_url=final_url)
    except PlaywrightTimeoutError as exc:
        raise ArchiveError(
            ErrorCode.FETCH_TIMEOUT,
            "浏览器回退超时，未进行自动重试。",
            detail=str(exc),
        ) from exc
