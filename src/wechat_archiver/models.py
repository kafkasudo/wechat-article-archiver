from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional


@dataclass(frozen=True)
class ArticleMetadata:
    title: str
    account: Optional[str]
    published_at: Optional[datetime]
    source_url: str


@dataclass
class ImageAsset:
    order: int
    marker: str
    source_url: str
    alt: str
    local_name: Optional[str] = None
    media_type: Optional[str] = None
    sha256: Optional[str] = None
    size_bytes: Optional[int] = None


@dataclass
class ParsedArticle:
    metadata: ArticleMetadata
    content_html: str
    images: List[ImageAsset]


@dataclass(frozen=True)
class FetchResult:
    html: str
    final_url: str


@dataclass(frozen=True)
class DownloadSummary:
    file_count: int
    occurrence_count: int
    total_bytes: int


@dataclass(frozen=True)
class ArchiveResult:
    path: Path
    title: str
    account: Optional[str]
    image_count: int
    cached: bool = False
