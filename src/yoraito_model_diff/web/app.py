"""FastAPI web application for yoraito-model-diff.

Runs locally on port 17842. All processing happens on the user's machine.
Files never leave the computer.

Security model (this server has no login, so it must not be reachable by
arbitrary web pages):
  * Uploaded file names are never used as paths (see ``_save_upload``).
  * Host header must be localhost (blocks DNS-rebinding).
  * Cross-origin requests are only allowed from localhost origins, and
    state-changing requests carrying a foreign ``Origin`` are rejected
    (CORS alone does not stop a browser from *sending* a simple POST).
  * Uploaded copies live in a temp dir that is always deleted.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

from yoraito_model_diff.errors import (
    FileTooLarge,
    ModelDiffError,
    UnsupportedFile,
    internal_error_message,
    new_reference,
)
from yoraito_model_diff.log import configure_logging, get_logger
from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.diff import diff_models
from yoraito_model_diff.impact import analyze_impact
from yoraito_model_diff.ai_summary import generate_ai_summary
from yoraito_model_diff.report import generate_markdown, generate_html, generate_json
from yoraito_model_diff.gsheets import parse_google_sheet_from_env

DEFAULT_PORT = 17842
ALLOWED_UPLOAD_SUFFIXES = {".xlsx", ".xls", ".csv"}  # .xls gets a clear "unsupported" error from the parser
MAX_UPLOAD_BYTES = int(os.environ.get("YORAITO_MAX_UPLOAD_MB", "50")) * 1024 * 1024
LOCAL_ORIGIN_RE = re.compile(r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$")

log = get_logger("web")

# No auto-generated API docs: they are not needed by the UI and only advertise the surface.
app = FastAPI(
    title="yoraito-model-diff",
    description="Diff two Excel/CSV financial models. Local-first, no cloud.",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# Only the machine itself may talk to this server.
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"],
)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=LOCAL_ORIGIN_RE.pattern,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.exception_handler(ModelDiffError)
async def handle_model_diff_error(request: Request, exc: ModelDiffError):
    """Expected, user-fixable problems: send the safe message and a stable code."""
    return JSONResponse(status_code=exc.http_status, content={"detail": exc.message, "code": exc.code})


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception):
    """Anything else: never leak exception text, paths or stack traces to the client."""
    ref = new_reference()
    log.error("internal_error ref=%s path=%s", ref, request.url.path, exc_info=exc)
    return JSONResponse(status_code=500, content={
        "detail": internal_error_message(ref), "code": "internal_error", "ref": ref})


@app.middleware("http")
async def reject_foreign_origin_writes(request: Request, call_next):
    """Block cross-site form posts: a browser sends them even when CORS denies the reply."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin and not LOCAL_ORIGIN_RE.match(origin):
        return JSONResponse(status_code=403, content={"detail": "Cross-origin requests are not allowed."})
    return await call_next(request)


# Static files
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir), html=True), name="static")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _basename(filename: str | None) -> str:
    """Last path component of a client-supplied name, for display only."""
    return re.split(r"[\\/]", filename or "")[-1]


def _save_upload(upload: UploadFile, dest_dir: Path, stem: str) -> Path:
    """Save an upload under a server-chosen name.

    Only the (whitelisted) extension of the client's file name is kept, so a
    name like ``../../evil.xlsx`` can never escape ``dest_dir``.
    """
    suffix = os.path.splitext(_basename(upload.filename))[1].lower()
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        raise UnsupportedFile(f"Unsupported file type: {suffix or '(none)'}. Use .xlsx or .csv.")
    dest = dest_dir / f"{stem}{suffix}"
    written = 0
    with open(dest, "wb") as out:
        while chunk := upload.file.read(1024 * 1024):
            written += len(chunk)
            if written > MAX_UPLOAD_BYTES:
                raise FileTooLarge(f"File too large (limit {MAX_UPLOAD_BYTES // (1024 * 1024)} MB).")
            out.write(chunk)
    return dest


@contextmanager
def _workdir():
    """A private temp dir that is always removed, even on errors."""
    d = Path(tempfile.mkdtemp(prefix="yoraito-"))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _parse_and_diff(file_a: UploadFile, file_b: UploadFile, workdir: Path):
    path_a = _save_upload(file_a, workdir, "a")
    path_b = _save_upload(file_b, workdir, "b")
    return diff_models(parse_file(path_a), parse_file(path_b))


def _diff_payload(result, names: dict[str, str]) -> dict[str, Any]:
    return {
        **names,
        "summary": {
            "total_changes": result.total_changes,
            "cells_changed": result.cells_changed,
            "cells_added": result.cells_added,
            "cells_removed": result.cells_removed,
            "cells_format_changed": result.cells_format_changed,
        },
        "sheets": {
            "added": result.sheets_added,
            "removed": result.sheets_removed,
            "unchanged": result.sheets_unchanged,
            "renamed": [{"old": o, "new": n} for o, n in result.sheets_renamed],
        },
        "named_ranges": {
            "added": result.named_ranges_added,
            "removed": result.named_ranges_removed,
            "changed": [{"name": n, "old_ref": o, "new_ref": n2} for n, o, n2 in result.named_ranges_changed],
        },
        "changes": [
            {
                "sheet": c.sheet,
                "cell": c.cell_ref,
                "type": c.change_type,
                "old_value": _json_safe(c.old_value),
                "new_value": _json_safe(c.new_value),
                "old_formula": c.old_formula,
                "new_formula": c.new_formula,
                "old_format": c.old_format,
                "new_format": c.new_format,
            }
            for c in result.cell_changes
        ],
    }


# ---------------------------------------------------------------------------
# Routes (plain ``def`` so FastAPI runs the CPU-heavy work in a thread pool
# instead of blocking the event loop)
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def index():
    """Serve the main page."""
    index_path = static_dir / "index.html"
    if index_path.exists():
        return HTMLResponse(content=index_path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>yoraito-model-diff</h1><p>Frontend not found.</p>")


@app.post("/api/diff")
def api_diff(file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    """Diff two uploaded model files."""
    with _workdir() as workdir:
        result = _parse_and_diff(file_a, file_b, workdir)
        return JSONResponse(content=_diff_payload(
            result, {"file_a": _basename(file_a.filename), "file_b": _basename(file_b.filename)}))


@app.post("/api/ai-summary")
def api_ai_summary(file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    """Generate AI summary of changes."""
    with _workdir() as workdir:
        result = _parse_and_diff(file_a, file_b, workdir)
        return JSONResponse(content={"summary": generate_ai_summary(result)})


@app.post("/api/impact")
def api_impact(file_b: UploadFile = File(...), sheet: str = Form(...), cell: str = Form(...)):
    """Get impact analysis for a changed cell."""
    with _workdir() as workdir:
        path_b = _save_upload(file_b, workdir, "b")
        results = analyze_impact(parse_file(path_b), [(sheet, cell, "changed")])
        if results:
            r = results[0]
            data = {
                "sheet": r.sheet,
                "cell": r.cell_ref,
                "direct_dependents": r.direct_dependents,
                "all_dependents": r.all_dependents,
                "impact_count": r.impact_count,
                "is_high_impact": r.is_high_impact,
                "impact_chain": r.impact_chain,
            }
        else:
            data = {"sheet": sheet, "cell": cell, "dependents": []}
        return JSONResponse(content=data)


@app.post("/api/export/{format}")
def api_export(format: str, file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    """Export diff report in specified format."""
    if format not in ("markdown", "html", "json", "pdf", "console"):
        raise HTTPException(status_code=400, detail=f"Unknown format: {format}")

    workdir = Path(tempfile.mkdtemp(prefix="yoraito-"))
    keep_workdir = False  # PDFs are streamed from the workdir, which is removed after the response is sent
    try:
        result = _parse_and_diff(file_a, file_b, workdir)

        if format == "pdf":
            from yoraito_model_diff.report import generate_pdf
            pdf_path = workdir / "report.pdf"
            generate_pdf(result, str(pdf_path))  # raises FeatureUnavailable (501) if reportlab is missing
            keep_workdir = True
            return FileResponse(
                str(pdf_path), media_type="application/pdf", filename="diff_report.pdf",
                background=BackgroundTask(shutil.rmtree, workdir, ignore_errors=True),
            )

        if format == "markdown":
            content = generate_markdown(result)
        elif format == "html":
            content = generate_html(result)
        elif format == "json":
            content = generate_json(result)
        else:
            from yoraito_model_diff.report import generate_console
            content = generate_console(result)
        return JSONResponse(content={"content": content, "format": format})
    finally:
        if not keep_workdir:
            shutil.rmtree(workdir, ignore_errors=True)


@app.post("/api/diff-sheets")
def api_diff_sheets(url_a: str = Form(...), url_b: str = Form(...)):
    """Diff two Google Sheets by URL.

    Credentials (if any) come from the server environment (YORAITO_GOOGLE_CREDENTIALS),
    never from the request.
    """
    result = diff_models(parse_google_sheet_from_env(url_a), parse_google_sheet_from_env(url_b))
    return JSONResponse(content=_diff_payload(result, {"url_a": url_a, "url_b": url_b}))


@app.get("/api/llm-status")
def llm_status():
    """Check LLM availability."""
    from yoraito_model_diff.llm import check_llm_available
    return check_llm_available()


@app.get("/api/health")
def health():
    """Health check endpoint."""
    return {"status": "ok", "port": int(os.environ.get("YORAITO_PORT", DEFAULT_PORT))}


def _json_safe(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def main():
    """Run the web server."""
    import uvicorn
    configure_logging()
    port = int(os.environ.get("YORAITO_PORT", DEFAULT_PORT))
    print(f"Starting yoraito-model-diff web app on http://localhost:{port}")
    print(f"Open your browser to http://localhost:{port}")
    uvicorn.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
