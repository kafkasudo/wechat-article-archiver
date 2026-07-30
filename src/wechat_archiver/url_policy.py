import asyncio
import ipaddress
import re
import socket
from typing import Iterable, Tuple
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from .errors import ArchiveError, ErrorCode

SHORT_ARTICLE_PATH = re.compile(r"^/s/[A-Za-z0-9_-]+$")
LEGACY_QUERY_KEYS: Tuple[str, ...] = ("__biz", "mid", "idx", "sn", "chksm")


def _split_and_validate_base(url: str, allowed_hosts: Iterable[str]) -> Tuple[object, str]:
    try:
        parts = urlsplit(url.strip())
        port = parts.port
    except (TypeError, ValueError) as exc:
        raise ArchiveError(ErrorCode.INVALID_URL, "链接格式无效。", detail=str(exc)) from exc

    if parts.scheme.lower() != "https":
        raise ArchiveError(ErrorCode.INVALID_URL, "只允许 HTTPS 链接。")
    if parts.username or parts.password:
        raise ArchiveError(ErrorCode.INVALID_URL, "链接中不能包含用户名或密码。")
    if port not in (None, 443):
        raise ArchiveError(ErrorCode.INVALID_URL, "链接中不能包含非标准端口。")

    hostname = (parts.hostname or "").lower().rstrip(".")
    if hostname not in set(allowed_hosts):
        raise ArchiveError(ErrorCode.UNSUPPORTED_URL, "链接不是受支持的微信公众号地址。")
    return parts, hostname


def normalize_article_url(url: str, allowed_hosts: Iterable[str]) -> str:
    parts, hostname = _split_and_validate_base(url, allowed_hosts)
    path = parts.path.rstrip("/") if parts.path != "/" else parts.path

    if SHORT_ARTICLE_PATH.fullmatch(path):
        query = ""
    elif path == "/s":
        try:
            pairs = parse_qsl(
                parts.query,
                keep_blank_values=False,
                strict_parsing=False,
                max_num_fields=50,
            )
        except ValueError as exc:
            raise ArchiveError(ErrorCode.INVALID_URL, "链接参数过多或格式无效。") from exc
        values = {}
        for key, value in pairs:
            if key in LEGACY_QUERY_KEYS and key not in values:
                values[key] = value
        required = {"__biz", "mid", "idx", "sn"}
        if not required.issubset(values):
            raise ArchiveError(ErrorCode.UNSUPPORTED_URL, "旧式公众号链接缺少文章识别参数。")
        query = urlencode([(key, values[key]) for key in LEGACY_QUERY_KEYS if key in values])
    else:
        raise ArchiveError(ErrorCode.UNSUPPORTED_URL, "仅支持 mp.weixin.qq.com/s 文章链接。")

    return urlunsplit(("https", hostname, path, query, ""))


def normalize_redirect_url(
    current_url: str,
    location: str,
    allowed_hosts: Iterable[str],
) -> str:
    target = urljoin(current_url, location)
    parts, hostname = _split_and_validate_base(target, allowed_hosts)
    return urlunsplit(("https", hostname, parts.path or "/", parts.query, ""))


def normalize_image_url(url: str, base_url: str, allowed_hosts: Iterable[str]) -> str:
    candidate = urljoin(base_url, url.strip())
    if candidate.startswith("http://"):
        candidate = "https://" + candidate[len("http://") :]
    parts, hostname = _split_and_validate_base(candidate, allowed_hosts)
    if not parts.path or parts.path == "/":
        raise ArchiveError(ErrorCode.INVALID_URL, "图片链接缺少有效路径。")
    return urlunsplit(("https", hostname, parts.path, parts.query, ""))


def _resolve_addresses(hostname: str) -> Tuple[str, ...]:
    addresses = []
    for item in socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM):
        address = item[4][0]
        if address not in addresses:
            addresses.append(address)
    return tuple(addresses)


async def ensure_public_host(hostname: str) -> None:
    try:
        addresses = await asyncio.to_thread(_resolve_addresses, hostname)
    except socket.gaierror as exc:
        raise ArchiveError(
            ErrorCode.FETCH_REJECTED,
            "目标主机无法解析。",
            detail=str(exc),
        ) from exc

    if not addresses:
        raise ArchiveError(ErrorCode.FETCH_REJECTED, "目标主机没有可用地址。")

    for value in addresses:
        try:
            address = ipaddress.ip_address(value)
        except ValueError as exc:
            raise ArchiveError(ErrorCode.FETCH_REJECTED, "目标主机地址无效。") from exc
        if not address.is_global:
            raise ArchiveError(ErrorCode.FETCH_REJECTED, "拒绝访问非公网地址。")
