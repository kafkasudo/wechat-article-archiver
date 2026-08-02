import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple


def _linux_downloads_directory(home: Path) -> Path:
    config_file = home / ".config" / "user-dirs.dirs"
    try:
        content = config_file.read_text(encoding="utf-8")
    except OSError:
        return home / "Downloads"

    match = re.search(r'^XDG_DOWNLOAD_DIR="(?P<value>[^"]+)"', content, re.MULTILINE)
    if not match:
        return home / "Downloads"
    value = match.group("value")
    value = value.replace("${HOME}", str(home)).replace("$HOME", str(home))
    candidate = Path(value).expanduser()
    return candidate if candidate.is_absolute() else home / candidate


def default_output_root() -> Path:
    """Return the default archive root without creating it."""

    configured = os.environ.get("WXMD_OUTPUT_DIR")
    if configured:
        return Path(configured).expanduser()

    home = Path.home()
    if sys.platform.startswith("linux"):
        downloads = _linux_downloads_directory(home)
    else:
        downloads = home / "Downloads"
    return downloads / "wxmd"


@dataclass(frozen=True)
class Settings:
    """Runtime limits chosen to keep each user-triggered archive bounded."""

    allowed_article_hosts: Tuple[str, ...] = ("mp.weixin.qq.com",)
    allowed_image_hosts: Tuple[str, ...] = (
        "mmbiz.qpic.cn",
        "mmbiz.qlogo.cn",
        "mmecoa.qpic.cn",
    )
    page_connect_timeout_seconds: float = 10.0
    page_read_timeout_seconds: float = 20.0
    page_total_timeout_seconds: float = 30.0
    page_max_bytes: int = 5 * 1024 * 1024
    page_max_redirects: int = 5
    image_connect_timeout_seconds: float = 10.0
    image_read_timeout_seconds: float = 30.0
    image_max_bytes: int = 30 * 1024 * 1024
    image_total_max_bytes: int = 200 * 1024 * 1024
    image_max_count: int = 200
    image_concurrency: int = 2
    image_max_redirects: int = 3
    verify_public_dns: bool = True
    user_agent: str = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/138.0 Safari/537.36"
    )
