import httpx
import pytest

from wechat_archiver.config import Settings
from wechat_archiver.errors import ArchiveError, ErrorCode
from wechat_archiver.fetchers.http import fetch_article_html


@pytest.mark.asyncio
async def test_fetches_page_once_without_retry():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            headers={"Content-Type": "text/html; charset=UTF-8"},
            content="<html>正常页面</html>".encode(),
            request=request,
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await fetch_article_html(
            "https://mp.weixin.qq.com/s/abc",
            Settings(verify_public_dns=False),
            client=client,
        )

    assert calls == 1
    assert "正常页面" in result.html


@pytest.mark.asyncio
async def test_stops_immediately_on_rate_limit():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ArchiveError) as error:
            await fetch_article_html(
                "https://mp.weixin.qq.com/s/abc",
                Settings(verify_public_dns=False),
                client=client,
            )

    assert calls == 1
    assert error.value.code == ErrorCode.RATE_LIMITED
