from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ImageFormat:
    media_type: str
    extension: str


def detect_image_format(data: bytes) -> Optional[ImageFormat]:
    if data.startswith(b"\xff\xd8\xff"):
        return ImageFormat("image/jpeg", "jpeg")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ImageFormat("image/png", "png")
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ImageFormat("image/gif", "gif")
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ImageFormat("image/webp", "webp")
    if len(data) >= 16 and data[4:8] == b"ftyp" and data[8:12] in {b"avif", b"avis"}:
        return ImageFormat("image/avif", "avif")
    return None
