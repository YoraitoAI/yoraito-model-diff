"""Phase 1: release hygiene / hardening.

Covers: API docs off, no client-supplied credentials path, safe error messages,
parse limits (zip bomb, cell count, file size, time) through web, CLI and MCP,
and XML-bomb protection (defusedxml).
"""

import io
import sys
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import openpyxl
import pytest

sys.path.insert(0, "src")

from fastapi.testclient import TestClient

import yoraito_model_diff.gsheets as gsheets
import yoraito_model_diff.web.app as web_app
from yoraito_model_diff.ai_summary import generate_ai_summary
from yoraito_model_diff.cli import main as cli_main
from yoraito_model_diff.result import compare_models
from yoraito_model_diff.errors import (
    CorruptWorkbook,
    FileTooLarge,
    InputFileNotFound,
    ModelDiffError,
    ParseLimitExceeded,
    ParseTimeout,
    UnsupportedFile,
)
from yoraito_model_diff.limits import Limits, preflight_file
from yoraito_model_diff.parser import Model, Sheet, Cell, parse_file

client = TestClient(web_app.app)
safe_client = TestClient(web_app.app, raise_server_exceptions=False)


# ------------------------------------------------------------------ helpers

def make_xlsx(path: Path, sheets=None) -> Path:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, cells in (sheets or {"S": {"A1": "x", "B1": 1}}).items():
        ws = wb.create_sheet(title)
        for ref, value in cells.items():
            ws[ref] = value
    wb.save(path)
    return path


def rewrite_zip(src: Path, dst: Path, edits=None, extra=None) -> Path:
    """Copy an xlsx, optionally editing entries (name -> fn(bytes)->bytes) and adding entries."""
    edits = edits or {}
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename in edits:
                data = edits[item.filename](data)
            zout.writestr(item.filename, data)
        for name, data in (extra or {}).items():
            zout.writestr(name, data)
    return dst


def many_cells_xlsx(path: Path, rows=20, cols=20) -> Path:
    cells = {f"{openpyxl.utils.get_column_letter(c)}{r}": r * c for r in range(1, rows + 1) for c in range(1, cols + 1)}
    return make_xlsx(path, {"S": cells})


def upload(path_a: Path, path_b: Path, tc=client, headers=None):
    with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
        return tc.post("/api/diff", headers=headers, files={
            "file_a": ("a" + path_a.suffix, fa, "application/octet-stream"),
            "file_b": ("b" + path_b.suffix, fb, "application/octet-stream"),
        })


# ------------------------------------------------------ docs / credentials

@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"])
def test_api_docs_are_not_exposed(path):
    assert client.get(path).status_code == 404


def test_client_cannot_choose_a_credentials_path(monkeypatch):
    """The request field is gone; a stray credentials_path must never reach the Sheets loader."""
    monkeypatch.delenv(gsheets.CREDENTIALS_ENV, raising=False)
    model = Model(file_path="gsheets:x", file_hash="", sheets={"S": Sheet(name="S", cells={"A1": Cell("S", "A1", 1)})})
    monkeypatch.setattr(gsheets, "parse_google_sheet_public", lambda url, sheet_name=None: model)
    auth = MagicMock(side_effect=AssertionError("authenticated loader must not be called"))
    monkeypatch.setattr(gsheets, "parse_google_sheet_auth", auth)

    r = client.post("/api/diff-sheets", data={"url_a": "a", "url_b": "b", "credentials_path": "C:/Windows/secret.json"})
    assert r.status_code == 200
    auth.assert_not_called()


def test_credentials_come_only_from_the_environment(monkeypatch):
    seen = {}
    monkeypatch.setattr(gsheets, "parse_google_sheet_auth",
                        lambda url, path, names=None: seen.update(path=path) or Model("g", ""))
    monkeypatch.setenv(gsheets.CREDENTIALS_ENV, "/etc/yoraito/sa.json")
    gsheets.parse_google_sheet_from_env("sheet-id")
    assert seen["path"] == "/etc/yoraito/sa.json"


def test_mcp_sheets_tool_has_no_credentials_parameter():
    import inspect
    from yoraito_model_diff import mcp_server
    assert "credentials_path" not in inspect.signature(mcp_server.modeldiff_compare_sheets).parameters


# -------------------------------------------------------------- safe errors

def test_corrupt_workbook_returns_safe_message(tmp_path):
    bad = tmp_path / "bad.xlsx"
    bad.write_bytes(b"this is not a workbook")
    ok = make_xlsx(tmp_path / "ok.xlsx")
    r = upload(bad, ok)
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "corrupt_workbook"
    text = r.text
    for leak in ("Traceback", "yoraito-", str(tmp_path), "zipfile", "BadZipFile", "\\\\", "/tmp"):
        assert leak not in text, leak


def test_unsupported_type_has_code(tmp_path):
    ok = make_xlsx(tmp_path / "ok.xlsx")
    bat = tmp_path / "x.bat"
    bat.write_bytes(b"echo hi")
    r = upload(bat, ok)
    assert r.status_code == 400 and r.json()["code"] == "unsupported_file"


def test_unexpected_error_is_generic_and_logged(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("secret C:/Users/someone/private/model.xlsx password=hunter2")
    monkeypatch.setattr(web_app, "compare_paths", boom)
    fake_log = MagicMock()
    monkeypatch.setattr(web_app, "log", fake_log)

    ok = make_xlsx(tmp_path / "ok.xlsx")
    r = upload(ok, ok, tc=safe_client)
    assert r.status_code == 500
    body = r.json()
    assert body["code"] == "internal_error" and body["ref"] in body["detail"]
    assert "secret" not in r.text and "hunter2" not in r.text and "RuntimeError" not in r.text
    fake_log.error.assert_called_once()
    assert fake_log.error.call_args.kwargs.get("exc_info") is not None  # traceback goes to the log only


def test_missing_file_message_has_no_path():
    with pytest.raises(InputFileNotFound) as exc:
        parse_file(Path("C:/definitely/not/here.xlsx"))
    assert "here.xlsx" not in str(exc.value)


def test_ai_error_text_is_not_echoed():
    result = compare_models(
        Model("a", "", sheets={"S": Sheet("S", cells={"A1": Cell("S", "A1", 1)})}),
        Model("b", "", sheets={"S": Sheet("S", cells={"A1": Cell("S", "A1", 2)})}),
    )

    def failing_llm(system, user):
        raise RuntimeError("401 from https://internal.example/v1 key=sk-abc123")
    out = generate_ai_summary(result, failing_llm)
    assert out.startswith("AI summary failed")
    assert "internal.example" not in out and "sk-abc123" not in out


def test_cli_unexpected_error_prints_reference_not_details(monkeypatch, capsys):
    import io
    import logging
    import yoraito_model_diff.cli as cli
    from yoraito_model_diff.log import configure_logging, LOGGER_NAME
    # Mimic production: the log handler was created before capsys captured stderr,
    # so the traceback must not end up in what the user sees. Bind it to a sink.
    configure_logging()
    sink = io.StringIO()
    for h in logging.getLogger(LOGGER_NAME).handlers:
        if isinstance(h, logging.StreamHandler):
            h.stream = sink
    monkeypatch.setattr(cli, "_run", MagicMock(side_effect=RuntimeError("secret detail")))
    with pytest.raises(SystemExit) as exc:
        cli_main(["a.xlsx", "b.xlsx"])
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "ref " in err and "secret detail" not in err


def test_cli_debug_flag_shows_the_real_error(monkeypatch):
    import yoraito_model_diff.cli as cli
    monkeypatch.setattr(cli, "_run", MagicMock(side_effect=RuntimeError("secret detail")))
    with pytest.raises(RuntimeError):
        cli_main(["--debug", "a.xlsx", "b.xlsx"])


# -------------------------------------------------- limits: unit level

def test_zip_ratio_bomb_is_refused_before_loading(tmp_path):
    """A 60 MB all-zero entry compresses ~1000:1 -- refused with default limits."""
    src = make_xlsx(tmp_path / "src.xlsx")
    bomb = rewrite_zip(src, tmp_path / "bomb.xlsx", extra={"docProps/junk.bin": b"\0" * (60 * 1024 * 1024)})
    assert bomb.stat().st_size < 1024 * 1024  # tiny on disk
    with pytest.raises(ParseLimitExceeded):
        preflight_file(bomb, Limits())
    with pytest.raises(ParseLimitExceeded):
        parse_file(bomb)


def test_declared_dimension_over_cell_limit_is_refused_without_loading(tmp_path, monkeypatch):
    monkeypatch.setenv("YORAITO_MAX_CELLS", "100")
    big = many_cells_xlsx(tmp_path / "big.xlsx", 20, 20)  # 400 cells
    loaded = MagicMock(side_effect=AssertionError("workbook must not be loaded"))
    monkeypatch.setattr(openpyxl, "load_workbook", loaded)
    with pytest.raises(ParseLimitExceeded):
        parse_file(big)
    loaded.assert_not_called()


def test_cell_limit_is_enforced_again_when_dimension_lies(tmp_path, monkeypatch):
    monkeypatch.setenv("YORAITO_MAX_CELLS", "100")
    big = many_cells_xlsx(tmp_path / "big.xlsx", 20, 20)
    import re
    liar = rewrite_zip(big, tmp_path / "liar.xlsx", edits={
        "xl/worksheets/sheet1.xml": lambda b: re.sub(rb'<dimension ref="[^"]+"', b'<dimension ref="A1:A1"', b)})
    with pytest.raises(ParseLimitExceeded):
        parse_file(liar)


def test_file_size_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("YORAITO_MAX_FILE_MB", "0.001")
    with pytest.raises(FileTooLarge):
        parse_file(make_xlsx(tmp_path / "a.xlsx"))


def test_deadline_stops_a_slow_parse(tmp_path, monkeypatch):
    monkeypatch.setenv("YORAITO_PARSE_TIMEOUT_S", "0.000000001")
    with pytest.raises(ParseTimeout):
        parse_file(make_xlsx(tmp_path / "a.xlsx"))
    csv_path = tmp_path / "big.csv"
    csv_path.write_text("\n".join(",".join(str(c) for c in range(1, 11)) for _ in range(300)), encoding="utf-8")  # 3,000 cells
    with pytest.raises(ParseTimeout):
        parse_file(csv_path)


def test_csv_cell_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("YORAITO_MAX_CELLS", "50")
    csv_path = tmp_path / "x.csv"
    csv_path.write_text("\n".join(",".join(["1"] * 10) for _ in range(10)), encoding="utf-8")  # 100 cells
    with pytest.raises(ParseLimitExceeded):
        parse_file(csv_path)


def test_bad_limit_env_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("YORAITO_MAX_CELLS", "not-a-number")
    assert Limits.from_env().max_cells == Limits().max_cells


# ------------------------------------------- XML bombs (defusedxml)

def test_defusedxml_is_active():
    import openpyxl.xml
    assert openpyxl.xml.DEFUSEDXML is True


def test_billion_laughs_workbook_is_refused(tmp_path):
    src = make_xlsx(tmp_path / "src.xlsx")
    doctype = (b'<!DOCTYPE x [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">'
               b'<!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;">]>')

    def add_doctype(data: bytes) -> bytes:
        if data.startswith(b"<?xml"):
            decl_end = data.index(b"?>") + 2
            return data[:decl_end] + doctype + data[decl_end:]
        return doctype + data  # openpyxl writes workbook.xml without an XML declaration
    bomb = rewrite_zip(src, tmp_path / "laughs.xlsx", edits={"xl/workbook.xml": add_doctype})
    with pytest.raises(CorruptWorkbook) as exc:
        parse_file(bomb)
    assert "not allowed" in str(exc.value)


# ----------------------- limits surface identically through web, CLI and MCP

LIMIT_CASES = {
    "cells": ({"YORAITO_MAX_CELLS": "100"}, "more than 100 cells"),
    "file_size": ({"YORAITO_MAX_FILE_MB": "0.001"}, "larger than"),
    "timeout": ({"YORAITO_PARSE_TIMEOUT_S": "0.000000001"}, "took longer than"),
}


def _limit_files(tmp_path):
    big = many_cells_xlsx(tmp_path / "big.xlsx", 20, 20)
    return big, big


@pytest.mark.parametrize("case", LIMIT_CASES)
def test_limits_via_web(case, tmp_path, monkeypatch):
    env, phrase = LIMIT_CASES[case]
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    a, b = _limit_files(tmp_path)
    r = upload(a, b)
    assert r.status_code in (408, 413)
    assert phrase in r.json()["detail"]


@pytest.mark.parametrize("case", LIMIT_CASES)
def test_limits_via_cli(case, tmp_path, monkeypatch, capsys):
    env, phrase = LIMIT_CASES[case]
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    a, b = _limit_files(tmp_path)
    with pytest.raises(SystemExit) as exc:
        cli_main([str(a), str(b)])
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert phrase in err and "Traceback" not in err


@pytest.mark.parametrize("case", LIMIT_CASES)
def test_limits_via_mcp(case, tmp_path, monkeypatch):
    pytest.importorskip("mcp")
    import asyncio
    from yoraito_model_diff.mcp_server import mcp
    env, phrase = LIMIT_CASES[case]
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    a, b = _limit_files(tmp_path)

    async def call():
        try:
            result = await mcp.call_tool("modeldiff_compare", {"file_a": str(a), "file_b": str(b)})
        except Exception as e:  # SDKs differ: raise, or return an error result
            return str(e)
        assert getattr(result, "is_error", getattr(result, "isError", False))
        return result.content[0].text

    text = asyncio.run(call())
    assert phrase in text and "Traceback" not in text
