from pathlib import Path

import httpx
import pytest

from wechat_archiver.config import Settings
from wechat_archiver.images.download import download_images
from wechat_archiver.images.formats import detect_image_format
from wechat_archiver.models import ImageAsset

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"test-image-data"


@pytest.mark.parametrize(
    ("data", "extension"),
    [
        (b"\xff\xd8\xffabc", "jpeg"),
        (b"\x89PNG\r\n\x1a\nabc", "png"),
        (b"GIF89aabc", "gif"),
        (b"RIFF\x01\x00\x00\x00WEBPabc", "webp"),
    ],
)
def test_detects_supported_image_signatures(data, extension):
    result = detect_image_format(data)
    assert result is not None
    assert result.extension == extension


@pytest.mark.asyncio
async def test_downloads_each_url_once_and_reuses_local_file(tmp_path: Path):
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            headers={"Content-Type": "image/png"},
            content=PNG_BYTES,
            request=request,
        )

    transport = httpx.MockTransport(handler)
    assets = [
        ImageAsset(1, "1", "https://mmbiz.qpic.cn/demo/640", "图一"),
        ImageAsset(2, "2", "https://mmbiz.qpic.cn/demo/640", "图一重复"),
    ]
    async with httpx.AsyncClient(transport=transport) as client:
        summary = await download_images(
            assets,
            tmp_path / "images",
            Settings(verify_public_dns=False),
            client=client,
        )

    assert calls == 1
    assert summary.file_count == 1
    assert summary.occurrence_count == 2
    assert assets[0].local_name == assets[1].local_name
    assert len(list((tmp_path / "images").iterdir())) == 1
