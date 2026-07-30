from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .config import Settings
from .errors import ArchiveError, ErrorCode
from .fetchers.browser import fetch_article_with_browser
from .fetchers.http import fetch_article_html
from .images.download import download_images
from .models import ArchiveResult
from .output import (
    archive_directory_name,
    cleanup_temp_archive,
    create_temp_archive,
    find_cached_archive,
    publish_artifact,
    read_cached_title,
    validate_artifact,
    write_markdown,
)
from .parsing.markdown import render_markdown
from .parsing.wechat import parse_wechat_article
from .url_policy import normalize_article_url


async def archive_article(
    url: str,
    output_root: Path,
    *,
    force: bool = False,
    browser_fallback: bool = False,
    settings: Optional[Settings] = None,
) -> ArchiveResult:
    settings = settings or Settings()
    normalized_url = normalize_article_url(url, settings.allowed_article_hosts)
    output_root = output_root.expanduser().resolve()

    existing = find_cached_archive(output_root, normalized_url)
    if existing is not None and not force:
        return ArchiveResult(
            path=existing,
            title=read_cached_title(existing / "article.md"),
            account=None,
            image_count=len(list((existing / "images").iterdir())),
            cached=True,
        )

    fetch_result = await fetch_article_html(normalized_url, settings)
    try:
        article = parse_wechat_article(fetch_result.html, normalized_url, settings)
    except ArchiveError as exc:
        if exc.code != ErrorCode.ARTICLE_STRUCTURE_CHANGED or not browser_fallback:
            raise
        browser_result = await fetch_article_with_browser(normalized_url, settings)
        article = parse_wechat_article(browser_result.html, normalized_url, settings)

    temp_dir = None
    try:
        temp_dir = create_temp_archive(output_root)
        await download_images(article.images, temp_dir / "images", settings)
        markdown = render_markdown(article, datetime.now(timezone.utc))
        write_markdown(temp_dir, markdown)
        validate_artifact(temp_dir)

        final_dir = existing or output_root / archive_directory_name(article.metadata)
        published = publish_artifact(
            temp_dir,
            final_dir,
            force=force and existing is not None,
        )
        temp_dir = None
        return ArchiveResult(
            path=published,
            title=article.metadata.title,
            account=article.metadata.account,
            image_count=len(article.images),
            cached=False,
        )
    except BaseException:
        cleanup_temp_archive(temp_dir)
        raise
