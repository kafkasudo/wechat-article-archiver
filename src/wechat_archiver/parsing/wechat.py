import html as html_module
import json
import re
from datetime import datetime
from typing import List, Optional
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from ..config import Settings
from ..errors import ArchiveError, ErrorCode
from ..models import ArticleMetadata, ImageAsset, ParsedArticle
from ..url_policy import normalize_image_url

CT_PATTERN = re.compile(r"""\bvar\s+ct\s*=\s*["'](?P<value>\d{9,13})["']\s*;""")
NICKNAME_PATTERN = re.compile(
    r"""\bvar\s+nickname\s*=\s*htmlDecode\("(?P<value>(?:\\.|[^"\\])*)"\)\s*;"""
)
PLACEHOLDER_IMAGE_PARTS = (
    "pic_blank.gif",
    "loading.gif",
    "transparent.gif",
    "spacer.gif",
)
STATUS_PATTERNS = (
    (
        ErrorCode.RATE_LIMITED,
        ("访问过于频繁", "操作过于频繁", "请求过于频繁", "操作频繁"),
        "平台提示访问过于频繁，已停止请求，请稍后再试。",
    ),
    (
        ErrorCode.VERIFICATION_REQUIRED,
        ("环境异常", "完成验证", "安全验证", "进行验证"),
        "文章页面要求安全验证，程序不会尝试绕过。",
    ),
    (
        ErrorCode.LOGIN_REQUIRED,
        ("登录后可查看", "请在微信客户端打开", "需要登录"),
        "文章需要登录或在微信客户端访问。",
    ),
    (
        ErrorCode.PAYWALLED,
        ("付费后阅读", "购买后可阅读", "付费内容"),
        "文章是付费内容，程序不会尝试绕过。",
    ),
    (
        ErrorCode.ARTICLE_UNAVAILABLE,
        (
            "已被发布者删除",
            "内容已删除",
            "此内容因违规无法查看",
            "内容因违规无法查看",
            "该内容已无法查看",
        ),
        "文章已删除、违规或当前不可查看。",
    ),
)
UNWANTED_SELECTORS = (
    "mpprofile",
    "mp-common-profile",
    "mp-miniprogram",
    "mpvoice",
    "qqmusic",
    "iframe",
    "form",
    "button",
    "input",
    "canvas",
    "svg",
    ".mp_profile_iframe_wrp",
    ".js_pc_qr_code",
    ".rich_media_tool",
    ".jump_wx_qrcode",
)
INVISIBLE_METADATA_CHARACTERS = str.maketrans("", "", "\u200b\u2060\ufeff")


def _clean_metadata_text(value: str) -> str:
    return " ".join(value.translate(INVISIBLE_METADATA_CHARACTERS).split())


def _visible_text(node: Tag) -> str:
    return " ".join(node.stripped_strings)


def _has_meaningful_content(content: Optional[Tag]) -> bool:
    if content is None:
        return False
    text = _visible_text(content)
    if len(text) >= 10:
        return True
    return bool(content.select_one("img[data-src], img[data-original], img[src]"))


def _page_status_text(soup: BeautifulSoup) -> str:
    values: List[str] = []
    if soup.title:
        values.append(soup.title.get_text(" ", strip=True))
    for string in soup.find_all(string=True):
        parent = string.parent
        if parent and parent.name in {"script", "style", "noscript"}:
            continue
        value = str(string).strip()
        if value:
            values.append(value)
        if sum(len(item) for item in values) > 50_000:
            break
    return " ".join(values)


def _raise_known_page_status(soup: BeautifulSoup) -> None:
    page_text = _page_status_text(soup)
    for code, patterns, message in STATUS_PATTERNS:
        if any(pattern in page_text for pattern in patterns):
            raise ArchiveError(code, message)


def _extract_title(soup: BeautifulSoup) -> str:
    title_node = soup.select_one("#activity-name")
    if title_node:
        value = _clean_metadata_text(title_node.get_text(" ", strip=True))
        if value:
            return value

    og_title = soup.select_one('meta[property="og:title"]')
    if og_title and og_title.get("content"):
        value = _clean_metadata_text(str(og_title["content"]))
        if value:
            return value

    if soup.title:
        value = _clean_metadata_text(soup.title.get_text(" ", strip=True))
        value = re.sub(r"\s*[-_]\s*微信公众平台\s*$", "", value).strip()
        if value:
            return value
    raise ArchiveError(ErrorCode.ARTICLE_STRUCTURE_CHANGED, "无法提取文章标题。")


def _extract_account(soup: BeautifulSoup) -> Optional[str]:
    node = soup.select_one("#js_name")
    if node:
        value = _clean_metadata_text(node.get_text(" ", strip=True))
        if value:
            return value

    for script in soup.find_all("script"):
        value = script.string or script.get_text()
        match = NICKNAME_PATTERN.search(value)
        if not match:
            continue
        raw = match.group("value")
        try:
            decoded = json.loads('"' + raw + '"')
        except json.JSONDecodeError:
            decoded = raw
        decoded = _clean_metadata_text(html_module.unescape(decoded))
        if decoded:
            return decoded
    return None


def _extract_published_at(soup: BeautifulSoup) -> Optional[datetime]:
    time_node = soup.select_one("time[datetime]")
    if time_node:
        raw = str(time_node.get("datetime", "")).strip()
        if raw:
            try:
                return datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                pass

    for script in soup.find_all("script"):
        value = script.string or script.get_text()
        match = CT_PATTERN.search(value)
        if not match:
            continue
        timestamp = int(match.group("value"))
        if timestamp > 10_000_000_000:
            timestamp //= 1000
        try:
            return datetime.fromtimestamp(timestamp, tz=ZoneInfo("Asia/Shanghai"))
        except (OSError, OverflowError, ValueError):
            return None
    return None


def _is_emotion_image(node: Tag) -> bool:
    classes = set(node.get("class", []))
    return bool(classes.intersection({"we-emoji", "icon_emotion_single", "emoji"}))


def _is_tiny_image(node: Tag) -> bool:
    values = []
    for name in ("width", "height", "data-w"):
        raw = node.get(name)
        if raw is None:
            continue
        match = re.search(r"\d+", str(raw))
        if match:
            values.append(int(match.group()))
    return bool(values) and all(value <= 2 for value in values)


def _image_candidate(node: Tag) -> Optional[str]:
    for name in ("data-src", "data-original", "src"):
        value = node.get(name)
        if value and str(value).strip():
            return str(value).strip()
    return None


def _clean_link(node: Tag, source_url: str) -> None:
    href = str(node.get("href", "")).strip()
    if not href:
        node.unwrap()
        return
    absolute = urljoin(source_url, href)
    if urlsplit(absolute).scheme not in {"http", "https"}:
        node.unwrap()
        return
    node.attrs = {"href": absolute}


def _prepare_content(
    content: Tag,
    source_url: str,
    settings: Settings,
) -> tuple:
    fragment = BeautifulSoup(str(content), "lxml")
    root = fragment.select_one("#js_content")
    if root is None:
        raise ArchiveError(ErrorCode.ARTICLE_STRUCTURE_CHANGED, "正文节点复制失败。")

    for selector in UNWANTED_SELECTORS:
        for node in root.select(selector):
            node.decompose()
    for node in root.find_all(["script", "style", "noscript"]):
        node.decompose()
    for comment in root.find_all(string=lambda value: isinstance(value, Comment)):
        comment.extract()

    assets: List[ImageAsset] = []
    for node in list(root.find_all("img")):
        if _is_emotion_image(node):
            node.replace_with(NavigableString(str(node.get("alt", ""))))
            continue

        candidate = _image_candidate(node)
        if (
            not candidate
            or candidate.lower().startswith("data:")
            or any(part in candidate.lower() for part in PLACEHOLDER_IMAGE_PARTS)
            or _is_tiny_image(node)
        ):
            node.decompose()
            continue

        try:
            source = normalize_image_url(
                candidate,
                source_url,
                settings.allowed_image_hosts,
            )
        except ArchiveError as exc:
            raise ArchiveError(
                ErrorCode.IMAGE_DOWNLOAD_FAILED,
                "正文包含不受支持的图片地址，已停止归档。",
                detail=candidate,
            ) from exc

        order = len(assets) + 1
        marker = str(order)
        alt = str(node.get("alt", "")).strip() or f"插图 {order}"
        assets.append(
            ImageAsset(
                order=order,
                marker=marker,
                source_url=source,
                alt=alt,
            )
        )
        node.attrs = {
            "alt": alt,
            "data-archive-image": marker,
        }

    for node in list(root.find_all("a")):
        _clean_link(node, source_url)

    for node in root.find_all(["section", "center"]):
        node.name = "div"
    for node in list(root.find_all(["span", "font"])):
        node.unwrap()

    for node in root.find_all(True):
        if node.name == "a":
            continue
        if node.name == "img":
            node.attrs = {
                key: value
                for key, value in node.attrs.items()
                if key in {"alt", "data-archive-image"}
            }
            continue
        node.attrs = {}

    content_html = "".join(str(child) for child in root.contents)
    return content_html, assets


def parse_wechat_article(
    html: str,
    source_url: str,
    settings: Settings,
) -> ParsedArticle:
    soup = BeautifulSoup(html, "lxml")
    content = soup.select_one("#js_content")
    if not _has_meaningful_content(content):
        _raise_known_page_status(soup)
        raise ArchiveError(
            ErrorCode.ARTICLE_STRUCTURE_CHANGED,
            "未找到有效正文，页面结构可能已经变化。",
        )

    title = _extract_title(soup)
    if len(title) > 300:
        raise ArchiveError(ErrorCode.ARTICLE_STRUCTURE_CHANGED, "文章标题长度异常。")

    metadata = ArticleMetadata(
        title=title,
        account=_extract_account(soup),
        published_at=_extract_published_at(soup),
        source_url=source_url,
    )
    content_html, assets = _prepare_content(content, source_url, settings)
    if len(assets) > settings.image_max_count:
        raise ArchiveError(
            ErrorCode.IMAGE_DOWNLOAD_FAILED,
            f"正文图片超过单篇上限（{settings.image_max_count} 张）。",
        )
    if len(BeautifulSoup(content_html, "lxml").get_text(" ", strip=True)) < 3 and not assets:
        raise ArchiveError(ErrorCode.ARTICLE_STRUCTURE_CHANGED, "清洗后的正文为空。")

    return ParsedArticle(metadata=metadata, content_html=content_html, images=assets)
