"""Typed errors with user-safe messages.

Every message here is written to be shown to the end user (web, CLI or MCP) as-is:
no file-system paths, exception text, stack traces or cell contents. The technical
detail goes to the local log instead (see ``log.py``).

``UnsupportedFile`` and ``FeatureUnavailable`` also subclass ``ValueError`` /
``ImportError`` so code (and tests) that caught those keep working.
"""

from __future__ import annotations

import uuid


class ModelDiffError(Exception):
    """Base class: ``message`` is safe to show to users, ``code`` is stable for clients."""

    code = "error"
    http_status = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:  # str(e) is the safe message, never internal detail
        return self.message


class UnsupportedFile(ModelDiffError, ValueError):
    code = "unsupported_file"


class InputFileNotFound(ModelDiffError, FileNotFoundError):
    code = "file_not_found"
    http_status = 404


class FileTooLarge(ModelDiffError):
    code = "file_too_large"
    http_status = 413


class ParseLimitExceeded(ModelDiffError):
    code = "parse_limit_exceeded"
    http_status = 413


class CorruptWorkbook(ModelDiffError):
    code = "corrupt_workbook"
    http_status = 422


class ParseTimeout(ModelDiffError):
    code = "parse_timeout"
    http_status = 408


class SheetFetchError(ModelDiffError):
    code = "sheet_fetch_failed"
    http_status = 502


class FeatureUnavailable(ModelDiffError, ImportError):
    """An optional dependency is not installed."""

    code = "feature_unavailable"
    http_status = 501


def new_reference() -> str:
    """Short id that links a generic 'internal error' message to the full log entry."""
    return uuid.uuid4().hex[:6]


def internal_error_message(ref: str) -> str:
    return f"Internal error (ref {ref}). See the local log for details."
