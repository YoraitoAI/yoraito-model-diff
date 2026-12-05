"""Where a model file comes from: a local path, or an HTTPS URL for a hosted server.

The local CLI and desktop app use paths. A hosted MCP server cannot read the user's disk, so Claude.ai web
passes signed HTTPS URLs instead; the server downloads the file to a temporary path, compares it, and deletes
it. Local paths are refused in hosted mode unless ``YORAITO_MCP_ROOTS`` names the folders that may be read.
"""

from __future__ import annotations

import ipaddress
import os
import socket
import tempfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

from .errors import FileTooLarge, InputFileNotFound, ModelDiffError, UnsupportedFile

MAX_BYTES = 200 * 1024 * 1024
TIMEOUT_SECONDS = 60.0
MAX_REDIRECTS = 3
SUFFIXES = {".xlsx", ".csv"}
CONTENT_TYPES = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.ms-excel": ".xlsx",
    "text/csv": ".csv",
    "application/csv": ".csv",
    "text/plain": ".csv",
    "application/octet-stream": None,
}


def hosted() -> bool:
    """Whether this process serves remote users (set by the hosted deployment)."""
    return os.environ.get("YORAITO_MCP_HOSTED", "").strip().lower() in ("1", "true", "yes", "on")


def roots() -> list[Path]:
    """The local folders a hosted server may read, from ``YORAITO_MCP_ROOTS`` (path-separator separated)."""
    raw = os.environ.get("YORAITO_MCP_ROOTS", "").strip()
    return [Path(part).expanduser().resolve() for part in raw.split(os.pathsep) if part.strip()]


def is_url(value: str) -> bool:
    return value.strip().lower().startswith(("http://", "https://"))


def local_path(value: str) -> Path:
    """A local file, restricted to the configured roots and refused entirely in hosted mode without them."""
    path = Path(value).expanduser()
    try:
        resolved = path.resolve()
    except OSError:
        raise InputFileNotFound("The file was not found.") from None
    if not resolved.is_file():
        raise InputFileNotFound("The file was not found.")
    allowed = roots()
    if allowed and not any(resolved.is_relative_to(root) for root in allowed):
        raise ModelDiffError("This file is outside the folders this server is allowed to read.")
    if hosted() and not allowed:
        raise ModelDiffError("A hosted server reads model files from an HTTPS URL, not a local path.")
    if resolved.suffix.lower() not in SUFFIXES:
        raise UnsupportedFile("Use an .xlsx or .csv file.")
    if resolved.stat().st_size > MAX_BYTES:
        raise FileTooLarge(f"The file is larger than {MAX_BYTES // 1024 // 1024} MB.")
    return resolved


def _public_host(host: str) -> None:
    """Refuse loopback, private and link-local addresses so a URL cannot reach the server's network."""
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            addresses = [ipaddress.ip_address(info[4][0]) for info in socket.getaddrinfo(host, None)]
        except (OSError, ValueError):
            raise ModelDiffError("The URL's host could not be resolved.") from None
    for address in addresses:
        if (address.is_private or address.is_loopback or address.is_link_local or address.is_reserved
                or address.is_multicast or address.is_unspecified):
            raise ModelDiffError("The URL points to a private or local address.")


def _suffix(url: str, content_type: str) -> str:
    suffix = Path(urlsplit(url).path).suffix.lower()
    if suffix in SUFFIXES:
        return suffix
    by_type = CONTENT_TYPES.get(content_type.split(";", 1)[0].strip().lower())
    if by_type:
        return by_type
    raise UnsupportedFile("The URL must point to an .xlsx or .csv file.")


def download(url: str, *, client: httpx.Client | None = None) -> Path:
    """Download an HTTPS model file to a temporary path. The caller deletes it."""
    current = url.strip()
    owns_client = client is None
    client = client or httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=False)
    try:
        for _ in range(MAX_REDIRECTS + 1):
            parts = urlsplit(current)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise ModelDiffError("Use an http:// or https:// URL.")
            _public_host(parts.hostname)
            with client.stream("GET", current) as response:
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    if not location:
                        raise ModelDiffError("The URL redirected without a destination.")
                    current = urljoin(current, location)
                    continue
                if response.status_code != 200:
                    raise ModelDiffError(f"The URL returned HTTP {response.status_code}.")
                declared = response.headers.get("content-length")
                if declared and declared.isdigit() and int(declared) > MAX_BYTES:
                    raise FileTooLarge(f"The file is larger than {MAX_BYTES // 1024 // 1024} MB.")
                suffix = _suffix(current, response.headers.get("content-type", ""))
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as target:
                    size = 0
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > MAX_BYTES:
                            target.close()
                            Path(target.name).unlink(missing_ok=True)
                            raise FileTooLarge(f"The file is larger than {MAX_BYTES // 1024 // 1024} MB.")
                        target.write(chunk)
                return Path(target.name)
        raise ModelDiffError("The URL redirected too many times.")
    finally:
        if owns_client:
            client.close()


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
