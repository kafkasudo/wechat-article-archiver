import re
from typing import Optional

import httpx

from ..config import Settings
from ..errors import ArchiveError, ErrorCode
from ..models import FetchResult
from ..url_policy import ensure_public_host, normalize_redirect_url

CHARSET_PATTERN = re.compile(r"charset\s*=\s*[\"']?([^;\"'\s]+)", re.IGNORECASE)


def _decode_html(raw: bytes, content_type: str) -> str:
    match = CHARSET_PATTERN.search(content_type)
    candidates = [match.group(1) if match else None, "utf-8"]
    for encoding in candidates:
        if not encoding:
            continue
        try:
            return raw.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


async def fetch_article_html(
    url: str,
    settings: Settings,
    *,
    client: Optional[httpx.AsyncClient] = None,
) -> FetchResult:
    """Fetch a single page without retries or persistent cookies."""

    owns_client = client is None
    if client is None:
        timeout = httpx.Timeout(
            timeout=settings.page_total_timeout_seconds,
            connect=settings.page_connect_timeout_seconds,
            read=settings.page_read_timeout_seconds,
        )
        client = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
            headers={
                "User-Agent": settings.user_agent,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
            },
        )

    current_url = url
    try:
        for redirect_count in range(settings.page_max_redirects + 1):
            hostname = (httpx.URL(current_url).host or "").lower()
            if settings.verify_public_dns:
                await ensure_public_host(hostname)
            try:
                async with client.stream("GET", current_url) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location:
                            raise ArchiveError(
                                ErrorCode.FETCH_REJECTED,
                                "文章页面返回了无目标地址的重定向。",
                            )
                        if redirect_count >= settings.page_max_redirects:
                            raise ArchiveError(
                                ErrorCode.FETCH_REJECTED,
                                "文章页面重定向次数过多。",
                            )
                        current_url = normalize_redirect_url(
                            current_url,
                            location,
                            settings.allowed_article_hosts,
                        )
                        continue

                    if response.status_code == 429:
                        raise ArchiveError(
                            ErrorCode.RATE_LIMITED,
                            "平台提示访问过于频繁，已停止请求，请稍后再试。",
                        )
                    if response.status_code >= 400:
                        raise ArchiveError(
                            ErrorCode.FETCH_REJECTED,
                            f"文章页面请求失败（HTTP {response.status_code}）。",
                        )

                    content_type = response.headers.get("content-type", "")
                    if "text/html" not in content_type.lower():
                        raise ArchiveError(
                            ErrorCode.FETCH_REJECTED,
                            "文章地址返回的不是 HTML 页面。",
                        )

                    raw = bytearray()
                    async for chunk in response.aiter_bytes():
                        raw.extend(chunk)
                        if len(raw) > settings.page_max_bytes:
                            raise ArchiveError(
                                ErrorCode.FETCH_REJECTED,
                                "文章页面超过允许的大小。",
                            )
                    return FetchResult(
                        html=_decode_html(bytes(raw), content_type),
                        final_url=str(response.url),
                    )
            except httpx.TimeoutException as exc:
                raise ArchiveError(
                    ErrorCode.FETCH_TIMEOUT,
                    "获取文章页面超时，未进行自动重试。",
                    detail=str(exc),
                ) from exc
            except httpx.HTTPError as exc:
                raise ArchiveError(
                    ErrorCode.FETCH_REJECTED,
                    "获取文章页面时发生网络错误，未进行自动重试。",
                    detail=str(exc),
                ) from exc
    finally:
        if owns_client:
            await client.aclose()

    raise ArchiveError(ErrorCode.FETCH_REJECTED, "无法完成文章页面请求。")
