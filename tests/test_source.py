"""Local paths and HTTPS URLs for model files, including the hosted restrictions."""

from __future__ import annotations

import httpx
import pytest

from yoraito_core import hosted as core_hosted
from yoraito_model_diff import source
from yoraito_model_diff.errors import FileTooLarge, InputFileNotFound, ModelDiffError, UnsupportedFile


def _xlsx(path):
    path.write_bytes(b"not really a workbook")
    return path


def test_a_local_file_is_used_when_no_roots_are_set(tmp_path, monkeypatch):
    monkeypatch.delenv("YORAITO_MCP_ROOTS", raising=False)
    monkeypatch.delenv("YORAITO_MCP_HOSTED", raising=False)
    path = _xlsx(tmp_path / "model.xlsx")
    assert source.local_path(str(path)) == path.resolve()


def test_roots_refuse_a_file_outside_them(tmp_path, monkeypatch):
    inside = tmp_path / "inside"
    inside.mkdir()
    allowed = _xlsx(inside / "ok.xlsx")
    outside = _xlsx(tmp_path / "outside.xlsx")
    monkeypatch.setenv("YORAITO_MCP_ROOTS", str(inside))
    assert source.local_path(str(allowed)) == allowed.resolve()
    with pytest.raises(ModelDiffError, match="outside the folders"):
        source.local_path(str(outside))


def test_hosted_mode_refuses_a_local_path_without_roots(tmp_path, monkeypatch):
    monkeypatch.delenv("YORAITO_MCP_ROOTS", raising=False)
    monkeypatch.setenv("YORAITO_MCP_HOSTED", "1")
    path = _xlsx(tmp_path / "model.xlsx")
    with pytest.raises(ModelDiffError, match="HTTPS URL"):
        source.local_path(str(path))


def test_a_missing_file_is_reported_without_a_path(tmp_path):
    with pytest.raises(InputFileNotFound, match="not found"):
        source.local_path(str(tmp_path / "missing.xlsx"))


def test_an_unsupported_suffix_is_refused(tmp_path):
    path = tmp_path / "model.xls"
    path.write_bytes(b"x")
    with pytest.raises(UnsupportedFile):
        source.local_path(str(path))


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/model.xlsx",
    "http://localhost/model.xlsx",
    "http://10.0.0.1/model.xlsx",
    "http://192.168.1.5/model.xlsx",
    "http://[::1]/model.xlsx",
    "ftp://example.com/model.xlsx",
    "file:///tmp/model.xlsx",
])
def test_a_private_or_non_http_url_is_refused(url):
    with pytest.raises(ModelDiffError):
        source.download(url)


def test_a_downloaded_file_is_returned_and_removed(tmp_path):
    def handler(request):
        assert request.url.path == "/model.xlsx"
        return httpx.Response(200, headers={"content-type": "application/octet-stream"}, content=b"abc")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    path = source.download("https://93.184.216.34/model.xlsx", client=client)
    try:
        assert path.read_bytes() == b"abc"
    finally:
        path.unlink(missing_ok=True)


def test_a_redirect_is_followed_and_validated():
    def handler(request):
        if request.url.path == "/start.xlsx":
            return httpx.Response(302, headers={"location": "/next.xlsx"})
        return httpx.Response(200, headers={"content-type": "text/csv"}, content=b"a,b\n1,2\n")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    path = source.download("https://93.184.216.34/start.xlsx", client=client)
    try:
        assert path.suffix == ".xlsx"  # the path decides the suffix, not the response type
        assert path.read_bytes() == b"a,b\n1,2\n"
    finally:
        path.unlink(missing_ok=True)


def test_an_oversized_download_is_refused(monkeypatch):
    monkeypatch.setattr(core_hosted, "MAX_BYTES", 4)

    def handler(request):
        return httpx.Response(200, headers={"content-type": "text/csv"}, content=b"12345")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(FileTooLarge):
        source.download("https://93.184.216.34/model.csv", client=client)


def test_model_file_deletes_the_downloaded_copy(tmp_path, monkeypatch):
    downloaded = tmp_path / "model.csv"
    downloaded.write_bytes(b"a,b\n1,2\n")
    monkeypatch.setattr(source, "download", lambda url: downloaded)
    with source.model_file("https://93.184.216.34/model.csv") as path:
        assert path.is_file()
    assert not downloaded.exists()
