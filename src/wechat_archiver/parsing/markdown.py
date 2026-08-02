import json
import re
from datetime import datetime, timezone
from typing import Dict

from bs4 import BeautifulSoup
from markdownify import markdownify

from ..errors import ArchiveError, ErrorCode
from ..models import ParsedArticle

REMOTE_IMAGE_PATTERN = re.compile(
    r"https?://(?:mmbiz\.qpic\.cn|mmbiz\.qlogo\.cn|mmecoa\.qpic\.cn)",
    re.I,
)


def _yaml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def render_markdown(article: ParsedArticle, archived_at: datetime) -> str:
    fragment = BeautifulSoup(article.content_html, "lxml")
    assets_by_marker: Dict[str, object] = {asset.marker: asset for asset in article.images}

    for node in fragment.select("img[data-archive-image]"):
        marker = str(node.get("data-archive-image", ""))
        asset = assets_by_marker.get(marker)
        if asset is None or not asset.local_name:
            raise ArchiveError(
                ErrorCode.OUTPUT_FAILED,
                "图片本地路径尚未准备完成。",
                detail=marker,
            )
        node.attrs = {
            "src": f"images/{asset.local_name}",
            "alt": asset.alt,
        }

    body = markdownify(
        str(fragment.body or fragment),
        heading_style="ATX",
        bullets="-",
        newline_style="SPACES",
    )
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()

    metadata = article.metadata
    published = metadata.published_at.isoformat() if metadata.published_at else ""
    archived = archived_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    front_matter = [
        "---",
        f"title: {_yaml_string(metadata.title)}",
        "account: {}".format(_yaml_string(metadata.account or "")),
        f"published_at: {_yaml_string(published)}",
        f"source_url: {_yaml_string(metadata.source_url)}",
        f"archived_at: {_yaml_string(archived)}",
        f"image_count: {len(article.images)}",
        "---",
        "",
        f"# {metadata.title}",
        "",
    ]
    result = "\n".join(front_matter) + body + "\n"

    if REMOTE_IMAGE_PATTERN.search(result):
        raise ArchiveError(ErrorCode.OUTPUT_FAILED, "Markdown 中仍存在远程正文图片。")
    return result
