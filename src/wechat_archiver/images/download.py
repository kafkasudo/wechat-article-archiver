import asyncio
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import httpx

from ..config import Settings
from ..errors import ArchiveError, ErrorCode
from ..models import DownloadSummary, ImageAsset
from ..url_policy import ensure_public_host, normalize_redirect_url
from .formats import detect_image_format


@dataclass
class _DownloadedFile:
    source_url: str
    first_order: int
    temp_path: Path
    sha256: str
    size_bytes: int
    media_type: str
    extension: str


class _TotalBudget:
    def __init__(self, maximum: int) -> None:
        self.maximum = maximum
        self.current = 0
        self.lock = asyncio.Lock()

    async def add(self, amount: int) -> None:
        async with self.lock:
            self.current += amount
            if self.current > self.maximum:
                raise ArchiveError(
                    ErrorCode.IMAGE_DOWNLOAD_FAILED,
                    "正文图片总大小超过允许上限。",
                )


async def _download_one(
    source_url: str,
    first_order: int,
    images_dir: Path,
    settings: Settings,
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    total_budget: _TotalBudget,
) -> _DownloadedFile:
    temp_name = ".part-{}".format(hashlib.sha256(source_url.encode("utf-8")).hexdigest()[:16])
    temp_path = images_dir / temp_name
    current_url = source_url
    digest = hashlib.sha256()
    size = 0

    async with semaphore:
        try:
            for redirect_count in range(settings.image_max_redirects + 1):
                hostname = (httpx.URL(current_url).host or "").lower()
                if settings.verify_public_dns:
                    await ensure_public_host(hostname)
                async with client.stream("GET", current_url) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location or redirect_count >= settings.image_max_redirects:
                            raise ArchiveError(
                                ErrorCode.IMAGE_DOWNLOAD_FAILED,
                                "图片重定向无效或次数过多。",
                            )
                        current_url = normalize_redirect_url(
                            current_url,
                            location,
                            settings.allowed_image_hosts,
                        )
                        continue
                    if response.status_code == 429:
                        raise ArchiveError(
                            ErrorCode.IMAGE_DOWNLOAD_FAILED,
                            "图片服务器提示访问频繁，已停止下载。",
                        )
                    if response.status_code >= 400:
                        raise ArchiveError(
                            ErrorCode.IMAGE_DOWNLOAD_FAILED,
                            f"图片下载失败（HTTP {response.status_code}）。",
                        )

                    content_length = response.headers.get("content-length")
                    if content_length and int(content_length) > settings.image_max_bytes:
                        raise ArchiveError(
                            ErrorCode.IMAGE_DOWNLOAD_FAILED,
                            "单张图片超过允许的大小。",
                        )

                    with temp_path.open("wb") as handle:
                        async for chunk in response.aiter_bytes():
                            size += len(chunk)
                            if size > settings.image_max_bytes:
                                raise ArchiveError(
                                    ErrorCode.IMAGE_DOWNLOAD_FAILED,
                                    "单张图片超过允许的大小。",
                                )
                            await total_budget.add(len(chunk))
                            digest.update(chunk)
                            handle.write(chunk)
                    break
            else:
                raise ArchiveError(ErrorCode.IMAGE_DOWNLOAD_FAILED, "图片下载未完成。")
        except ArchiveError:
            if temp_path.exists():
                temp_path.unlink()
            raise
        except (httpx.HTTPError, OSError, ValueError) as exc:
            if temp_path.exists():
                temp_path.unlink()
            raise ArchiveError(
                ErrorCode.IMAGE_DOWNLOAD_FAILED,
                "下载正文图片时发生网络或响应错误。",
                detail=str(exc),
            ) from exc
        except BaseException:
            if temp_path.exists():
                temp_path.unlink()
            raise

    prefix = temp_path.read_bytes()[:32]
    image_format = detect_image_format(prefix)
    if image_format is None:
        temp_path.unlink(missing_ok=True)
        raise ArchiveError(
            ErrorCode.IMAGE_DOWNLOAD_FAILED,
            "图片内容不是受支持的 JPEG、PNG、GIF、WebP 或 AVIF。",
        )

    return _DownloadedFile(
        source_url=source_url,
        first_order=first_order,
        temp_path=temp_path,
        sha256=digest.hexdigest(),
        size_bytes=size,
        media_type=image_format.media_type,
        extension=image_format.extension,
    )


async def download_images(
    assets: List[ImageAsset],
    images_dir: Path,
    settings: Settings,
    *,
    client: Optional[httpx.AsyncClient] = None,
) -> DownloadSummary:
    images_dir.mkdir(parents=True, exist_ok=False)
    if not assets:
        return DownloadSummary(file_count=0, occurrence_count=0, total_bytes=0)

    first_order_by_url: Dict[str, int] = {}
    for asset in assets:
        first_order_by_url.setdefault(asset.source_url, asset.order)

    owns_client = client is None
    if client is None:
        timeout = httpx.Timeout(
            timeout=settings.image_read_timeout_seconds,
            connect=settings.image_connect_timeout_seconds,
            read=settings.image_read_timeout_seconds,
        )
        client = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
            headers={
                "User-Agent": settings.user_agent,
                "Accept": "image/avif,image/webp,image/png,image/jpeg,image/gif,*/*;q=0.5",
                "Referer": "https://mp.weixin.qq.com/",
            },
        )

    semaphore = asyncio.Semaphore(settings.image_concurrency)
    total_budget = _TotalBudget(settings.image_total_max_bytes)
    try:
        tasks = [
            _download_one(
                url,
                order,
                images_dir,
                settings,
                client,
                semaphore,
                total_budget,
            )
            for url, order in first_order_by_url.items()
        ]
        raw_results = await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        if owns_client:
            await client.aclose()

    failures = [result for result in raw_results if isinstance(result, BaseException)]
    if failures:
        for path in images_dir.glob(".part-*"):
            path.unlink(missing_ok=True)
        first = failures[0]
        if isinstance(first, ArchiveError):
            raise first
        raise ArchiveError(
            ErrorCode.IMAGE_DOWNLOAD_FAILED,
            "正文图片下载失败。",
            detail=str(first),
        ) from first

    results = sorted(
        [result for result in raw_results if isinstance(result, _DownloadedFile)],
        key=lambda item: item.first_order,
    )
    local_by_digest: Dict[str, str] = {}
    for record in results:
        existing_name = local_by_digest.get(record.sha256)
        if existing_name:
            record.temp_path.unlink(missing_ok=True)
            local_name = existing_name
        else:
            local_name = f"{record.first_order:03d}-{record.sha256[:8]}.{record.extension}"
            os.replace(str(record.temp_path), str(images_dir / local_name))
            local_by_digest[record.sha256] = local_name
        for asset in assets:
            if asset.source_url == record.source_url:
                asset.local_name = local_name
                asset.media_type = record.media_type
                asset.sha256 = record.sha256
                asset.size_bytes = record.size_bytes

    return DownloadSummary(
        file_count=len(local_by_digest),
        occurrence_count=len(assets),
        total_bytes=sum(record.size_bytes for record in results),
    )
