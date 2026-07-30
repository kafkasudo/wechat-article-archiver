from enum import Enum
from typing import Optional


class ErrorCode(str, Enum):
    INVALID_URL = "INVALID_URL"
    UNSUPPORTED_URL = "UNSUPPORTED_URL"
    FETCH_TIMEOUT = "FETCH_TIMEOUT"
    FETCH_REJECTED = "FETCH_REJECTED"
    VERIFICATION_REQUIRED = "VERIFICATION_REQUIRED"
    RATE_LIMITED = "RATE_LIMITED"
    LOGIN_REQUIRED = "LOGIN_REQUIRED"
    PAYWALLED = "PAYWALLED"
    ARTICLE_UNAVAILABLE = "ARTICLE_UNAVAILABLE"
    ARTICLE_STRUCTURE_CHANGED = "ARTICLE_STRUCTURE_CHANGED"
    IMAGE_DOWNLOAD_FAILED = "IMAGE_DOWNLOAD_FAILED"
    OUTPUT_FAILED = "OUTPUT_FAILED"
    BROWSER_UNAVAILABLE = "BROWSER_UNAVAILABLE"
    INTERNAL_ERROR = "INTERNAL_ERROR"


EXIT_CODES = {
    ErrorCode.INVALID_URL: 2,
    ErrorCode.UNSUPPORTED_URL: 2,
    ErrorCode.VERIFICATION_REQUIRED: 3,
    ErrorCode.RATE_LIMITED: 3,
    ErrorCode.LOGIN_REQUIRED: 3,
    ErrorCode.PAYWALLED: 3,
    ErrorCode.ARTICLE_UNAVAILABLE: 3,
    ErrorCode.FETCH_TIMEOUT: 4,
    ErrorCode.FETCH_REJECTED: 4,
    ErrorCode.IMAGE_DOWNLOAD_FAILED: 4,
    ErrorCode.ARTICLE_STRUCTURE_CHANGED: 5,
    ErrorCode.BROWSER_UNAVAILABLE: 5,
    ErrorCode.OUTPUT_FAILED: 6,
    ErrorCode.INTERNAL_ERROR: 1,
}


class ArchiveError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        detail: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail
        self.exit_code = EXIT_CODES[code]

    def __str__(self) -> str:
        return self.message
