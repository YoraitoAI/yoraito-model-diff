"""Where a model file comes from: a local path, or an HTTPS URL for a hosted server.

The local CLI and desktop app use paths. A hosted MCP server cannot read the user's disk, so Claude.ai web
passes signed HTTPS URLs instead; the shared code in :mod:`yoraito_core.hosted` downloads the file to a
temporary path, checks the host and size, and deletes it. This module only narrows the allowed types and
turns the shared errors into model-diff's user-safe ones.
"""

from __future__ import annotations

from contextlib import contextmanager

from yoraito_core import hosted as _hosted
from yoraito_core.hosted import HostedFileError, HostedFileNotFound, HostedFileTooLarge, HostedFileUnsupported

from .errors import FileTooLarge, InputFileNotFound, ModelDiffError, UnsupportedFile

SUFFIXES = {".xlsx", ".csv"}
MAX_BYTES = _hosted.MAX_BYTES


def hosted() -> bool:
    """Whether this process serves remote users."""
    return _hosted.hosted()


def is_url(value: str) -> bool:
    return _hosted.is_url(value)


def _translate(error: Exception):
    if isinstance(error, HostedFileNotFound):
        raise InputFileNotFound("The file was not found.") from None
    if isinstance(error, HostedFileTooLarge):
        raise FileTooLarge(f"The file is larger than {MAX_BYTES // 1024 // 1024} MB.") from None
    if isinstance(error, HostedFileUnsupported):
        raise UnsupportedFile("Use an .xlsx or .csv file.") from None
    raise ModelDiffError(str(error)) from None


def local_path(value: str):
    try:
        return _hosted.local_path(value, suffixes=SUFFIXES)
    except HostedFileError as error:
        _translate(error)


def download(url: str, *, client=None):
    try:
        return _hosted.download(url, client=client, suffixes=SUFFIXES)
    except HostedFileError as error:
        _translate(error)


@contextmanager
def model_file(value: str):
    """Yield a local path for a path or URL, and delete a downloaded copy afterwards."""
    if is_url(value):
        path = download(value)
        try:
            yield path
        finally:
            path.unlink(missing_ok=True)
    else:
        yield local_path(value)
