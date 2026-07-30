import hashlib
import json
import re
import shutil
import tempfile
import unicodedata
import uuid
from pathlib import Path
from typing import Optional

from .errors import ArchiveError, ErrorCode
from .models import ArticleMetadata

UNSAFE_FILENAME_PATTERN = re.compile(r"""[\/\\:*?"<>|\x00-\x1f\x7f]+""")
WHITESPACE_PATTERN = re.compile(r"\s+")
LOCAL_IMAGE_PATTERN = re.compile(r"!\[[^\]]*\]\((images/[^)\s]+)\)")


def article_url_hash(normalized_url: str) -> str:
    return hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()[:8]


def safe_title(value: str, maximum: int = 80) -> str:
    normalized = unicodedata.normalize("NFKC", value)
    normalized = normalized.translate(str.maketrans("", "", "\u200b\u2060\ufeff"))
    normalized = UNSAFE_FILENAME_PATTERN.sub("-", normalized)
    normalized = WHITESPACE_PATTERN.sub(" ", normalized)
    normalized = normalized.strip(" .-")
    if not normalized:
        normalized = "未命名文章"
    return normalized[:maximum].rstrip(" .-")


def archive_directory_name(metadata: ArticleMetadata) -> str:
    published = metadata.published_at.strftime("%Y%m%d") if metadata.published_at else "unknown"
    return f"{published}-{safe_title(metadata.title)}-{article_url_hash(metadata.source_url)}"


def find_cached_archive(output_root: Path, normalized_url: str) -> Optional[Path]:
    if not output_root.exists():
        return None
    if not output_root.is_dir():
        raise ArchiveError(ErrorCode.OUTPUT_FAILED, "输出路径不是目录。")
    suffix = f"-{article_url_hash(normalized_url)}"
    for candidate in sorted(output_root.iterdir()):
        if (
            candidate.is_dir()
            and candidate.name.endswith(suffix)
            and (candidate / "article.md").is_file()
            and (candidate / "images").is_dir()
        ):
            return candidate.resolve()
    return None


def read_cached_title(article_md: Path) -> str:
    try:
        with article_md.open("r", encoding="utf-8") as handle:
            for index, line in enumerate(handle):
                if index > 20:
                    break
                if line.startswith("title: "):
                    raw = line[len("title: ") :].strip()
                    value = json.loads(raw)
                    if isinstance(value, str) and value:
                        return value
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        pass
    return article_md.parent.name


def create_temp_archive(output_root: Path) -> Path:
    try:
        output_root.mkdir(parents=True, exist_ok=True)
        if not output_root.is_dir():
            raise NotADirectoryError(str(output_root))
        return Path(
            tempfile.mkdtemp(
                prefix=".wechat-archive-tmp-",
                dir=str(output_root),
            )
        )
    except OSError as exc:
        raise ArchiveError(
            ErrorCode.OUTPUT_FAILED,
            "无法创建输出或临时目录。",
            detail=str(exc),
        ) from exc


def write_markdown(temp_dir: Path, markdown: str) -> Path:
    target = temp_dir / "article.md"
    try:
        target.write_text(markdown, encoding="utf-8")
    except OSError as exc:
        raise ArchiveError(
            ErrorCode.OUTPUT_FAILED,
            "写入 Markdown 文件失败。",
            detail=str(exc),
        ) from exc
    return target


def validate_artifact(temp_dir: Path) -> None:
    article_path = temp_dir / "article.md"
    images_dir = temp_dir / "images"
    if not article_path.is_file() or not images_dir.is_dir():
        raise ArchiveError(ErrorCode.OUTPUT_FAILED, "归档目录结构不完整。")

    try:
        markdown = article_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ArchiveError(
            ErrorCode.OUTPUT_FAILED,
            "无法读取生成的 Markdown。",
            detail=str(exc),
        ) from exc
    if not markdown.strip():
        raise ArchiveError(ErrorCode.OUTPUT_FAILED, "生成的 Markdown 为空。")

    referenced = set()
    for relative in LOCAL_IMAGE_PATTERN.findall(markdown):
        target = (temp_dir / relative).resolve()
        try:
            target.relative_to(temp_dir.resolve())
        except ValueError as exc:
            raise ArchiveError(ErrorCode.OUTPUT_FAILED, "Markdown 图片路径越界。") from exc
        if not target.is_file():
            raise ArchiveError(
                ErrorCode.OUTPUT_FAILED,
                "Markdown 引用的图片不存在。",
                detail=relative,
            )
        referenced.add(target)

    actual = {path.resolve() for path in images_dir.iterdir() if path.is_file()}
    if actual != referenced:
        raise ArchiveError(ErrorCode.OUTPUT_FAILED, "图片文件与 Markdown 引用不一致。")


def publish_artifact(
    temp_dir: Path,
    final_dir: Path,
    *,
    force: bool,
) -> Path:
    final_dir = final_dir.resolve()
    temp_dir = temp_dir.resolve()
    if final_dir.exists() and not force:
        raise ArchiveError(ErrorCode.OUTPUT_FAILED, "目标归档目录已经存在。")

    backup = None
    try:
        if final_dir.exists():
            backup = final_dir.with_name(f".{final_dir.name}-backup-{uuid.uuid4().hex[:8]}")
            final_dir.rename(backup)
        temp_dir.rename(final_dir)
    except OSError as exc:
        if backup and backup.exists() and not final_dir.exists():
            backup.rename(final_dir)
        raise ArchiveError(
            ErrorCode.OUTPUT_FAILED,
            "发布最终归档目录失败。",
            detail=str(exc),
        ) from exc
    else:
        if backup and backup.exists():
            shutil.rmtree(backup)
    return final_dir


def cleanup_temp_archive(temp_dir: Optional[Path]) -> None:
    if temp_dir is None or not temp_dir.exists():
        return
    if not temp_dir.name.startswith(".wechat-archive-tmp-"):
        raise ArchiveError(ErrorCode.OUTPUT_FAILED, "拒绝清理非本任务临时目录。")
    shutil.rmtree(temp_dir)
