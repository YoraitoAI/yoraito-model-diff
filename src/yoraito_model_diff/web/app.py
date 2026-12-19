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
import subprocess
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Literal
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
from yoraito_model_diff.impact import impact_for_cell
from yoraito_model_diff import assistant, chat_store
from yoraito_model_diff.ai_summary import generate_ai_summary
from yoraito_model_diff.report import generate_markdown, generate_html, generate_json
from yoraito_model_diff.gsheets import parse_google_sheet_from_env
from yoraito_model_diff.result import compare_models, compare_paths
from yoraito_model_diff.redline import write_redline
from yoraito_model_diff.parser import _file_hash as file_fingerprint
from yoraito_model_diff.review import (
    FilesNotKept,
    ReviewError,
    ReviewStore,
    find_review_files,
    review_files_dir,
    save_review_files,
)
from yoraito_model_diff.schema import DiffReport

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
if (static_dir / "dist" / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(static_dir / "dist" / "assets")), name="assets")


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


def _compare_uploads(file_a: UploadFile, file_b: UploadFile, workdir: Path, with_impact: bool = True) -> DiffReport:
    """Save the two uploads under server-chosen names and compare them (single result builder)."""
    path_a = _save_upload(file_a, workdir, "a")
    path_b = _save_upload(file_b, workdir, "b")
    return compare_paths(path_a, path_b, name_a=_basename(file_a.filename), name_b=_basename(file_b.filename),
                         with_impact=with_impact)


# ---------------------------------------------------------------------------
# Routes (plain ``def`` so FastAPI runs the CPU-heavy work in a thread pool
# instead of blocking the event loop)
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def index():
    """Serve the main page: the built React app when present, else the legacy page."""
    dist_index = static_dir / "dist" / "index.html"
    if dist_index.exists():
        return HTMLResponse(content=dist_index.read_text(encoding="utf-8"))
    index_path = static_dir / "index.html"
    if index_path.exists():
        return HTMLResponse(content=index_path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>yoraito-model-diff</h1><p>Frontend not found.</p>")


@app.post("/api/diff")
def api_diff(file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    """Diff two uploaded model files. Returns the versioned result (docs/result.schema.json)."""
    with _workdir() as workdir:
        report = _compare_uploads(file_a, file_b, workdir)
        return JSONResponse(content=report.model_dump(mode="json"))


@app.post("/api/ai-summary")
def api_ai_summary(file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    """Generate an AI summary of changes (uses saved AI settings or environment; never returns a key)."""
    from yoraito_model_diff.ai_summary import summary_payload
    with _workdir() as workdir:
        report = _compare_uploads(file_a, file_b, workdir, with_impact=False)
        return JSONResponse(content={
            "summary": generate_ai_summary(report),
            "payload": summary_payload(report),  # what would be sent to a provider
        })


@app.post("/api/impact")
def api_impact(file_b: UploadFile = File(...), sheet: str = Form(...), cell: str = Form(...)):
    """Impact (downstream dependents) of one cell in file B."""
    with _workdir() as workdir:
        path_b = _save_upload(file_b, workdir, "b")
        return JSONResponse(content=impact_for_cell(parse_file(path_b), sheet, cell).model_dump(mode="json"))


@app.post("/api/export/{format}")
def api_export(format: str, file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    """Export the result in the requested format."""
    if format not in ("markdown", "html", "json", "pdf", "console"):
        raise HTTPException(status_code=400, detail=f"Unknown format: {format}")

    workdir = Path(tempfile.mkdtemp(prefix="yoraito-"))
    keep_workdir = False  # PDFs are streamed from the workdir, which is removed after the response is sent
    try:
        report = _compare_uploads(file_a, file_b, workdir)

        if format == "pdf":
            from yoraito_model_diff.report import generate_pdf
            pdf_path = workdir / "report.pdf"
            generate_pdf(report, str(pdf_path))  # raises FeatureUnavailable (501) if reportlab is missing
            keep_workdir = True
            return FileResponse(
                str(pdf_path), media_type="application/pdf", filename="diff_report.pdf",
                background=BackgroundTask(shutil.rmtree, workdir, ignore_errors=True),
            )

        if format == "markdown":
            content = generate_markdown(report)
        elif format == "html":
            content = generate_html(report)
        elif format == "json":
            content = generate_json(report)
        else:
            from yoraito_model_diff.report import generate_console
            content = generate_console(report)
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
    report = compare_models(parse_google_sheet_from_env(url_a), parse_google_sheet_from_env(url_b))
    return JSONResponse(content=report.model_dump(mode="json"))


@app.get("/api/llm-status")
def llm_status():
    """Check LLM availability (saved settings or environment; never returns a key)."""
    from yoraito_model_diff.llm import check_llm_available
    return check_llm_available()


@app.get("/api/ai/status")
def ai_status():
    """Is an AI provider configured? Reads saved AI settings / the environment; never returns a key."""
    from yoraito_model_diff import ai_config
    return JSONResponse(content=ai_config.public_status())


@app.get("/api/ai/settings")
def ai_settings_get():
    """The current AI provider settings (without the API key)."""
    from yoraito_model_diff import ai_config
    return JSONResponse(content=ai_config.public_status())


class AiSettingsBody(BaseModel):
    provider: str = "off"
    model: str = ""
    base_url: str = ""
    api_key: str = ""
    clear_api_key: bool = False


@app.post("/api/ai/settings")
def ai_settings_save(body: AiSettingsBody):
    """Save the AI provider chosen in the app; the key stays local and is never returned by the API."""
    from yoraito_model_diff import ai_config
    try:
        status = ai_config.save_settings(body.provider, body.model, body.base_url, body.api_key, body.clear_api_key)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return JSONResponse(content={**status, "saved": True})


# ---------------------------------------------------------------------------
# AI assistant (opt-in chat about the user's comparisons). It uses the AI settings above; this is only its
# on/off switch, the text a question would share, and the chat itself. See assistant.py.
# ---------------------------------------------------------------------------

class AiEnabledBody(BaseModel):
    enabled: bool


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=assistant.MAX_MESSAGE_CHARS)


class ChatBody(BaseModel):
    """Either ``question`` (the chat window: the server keeps and reloads this comparison's conversation), or the
    older ``messages`` (stateless: the caller sends the whole conversation and nothing is saved)."""

    messages: list[ChatMessage] | None = Field(default=None, min_length=1, max_length=40)
    question: str | None = Field(default=None, min_length=1, max_length=assistant.MAX_MESSAGE_CHARS)
    review_id: str | None = Field(default=None, max_length=64)


def _thread_for(store: ReviewStore, review_id: str | None) -> tuple[str | None, str]:
    """The comparison a conversation is about, and the conversation's key. ``None`` means the newest comparison;
    with no comparisons at all there is only the general conversation."""
    rid = review_id or store.latest_review_id()
    if rid is None:
        return None, chat_store.GENERAL
    if not store.has_review(rid):
        raise ReviewError(f"Unknown review: {rid}")
    return rid, rid


@app.get("/api/assistant/status")
def api_assistant_status():
    return JSONResponse(content=assistant.status())


@app.post("/api/assistant/enabled")
def api_assistant_enabled(body: AiEnabledBody):
    return JSONResponse(content=assistant.set_enabled(body.enabled))


@app.get("/api/assistant/context")
def api_assistant_context(review_id: str | None = None, question: str | None = Query(default=None, max_length=4000)):
    """The exact text a question would send along (so the user can see what is shared). Sends nothing.

    With ``question`` it also shows the help topics and changes that question would pull in."""
    store = _review_store()
    try:
        return JSONResponse(content={"context": assistant.build_context(store, review_id, question)})
    finally:
        store.close()


@app.get("/api/assistant/threads")
def api_assistant_threads(q: str = Query(default="", max_length=100), limit: int = Query(default=20, ge=1, le=100),
                          offset: int = Query(default=0, ge=0)):
    """One page of comparisons for the chat picker, newest first, each with its saved-chat size."""
    store = _review_store()
    try:
        return JSONResponse(content=store.list_review_page(q, limit, offset))
    finally:
        store.close()


@app.get("/api/assistant/history")
def api_assistant_history(review_id: str | None = None, before: int | None = Query(default=None, ge=1),
                          limit: int = Query(default=chat_store.PAGE, ge=1, le=200)):
    """The saved conversation of one comparison (newest page; pass ``before`` for older messages)."""
    store = _review_store()
    try:
        rid, thread = _thread_for(store, review_id)
        return JSONResponse(content={"review_id": rid, "thread": thread, **store.chat_page(thread, before, limit)})
    finally:
        store.close()


@app.delete("/api/assistant/history")
def api_assistant_clear(review_id: str | None = None):
    """Clear the saved conversation of one comparison. Other comparisons' chats are untouched."""
    store = _review_store()
    try:
        _, thread = _thread_for(store, review_id)
        store.chat_clear(thread)
        return JSONResponse(content={"cleared": thread})
    finally:
        store.close()


@app.post("/api/assistant/chat")
def api_assistant_chat(body: ChatBody):
    if (body.messages is None) == (body.question is None):
        raise assistant.InvalidQuestion("Send either a question or a list of messages.")
    store = _review_store()
    try:
        if body.messages is not None:
            result = assistant.answer(store, [m.model_dump() for m in body.messages], body.review_id)
            return JSONResponse(content=result)
        rid, thread = _thread_for(store, body.review_id)
        history = store.chat_turns(thread, assistant.MAX_TURNS - 1)
        result = assistant.answer(store, history + [{"role": "user", "content": body.question}], rid)
        saved = store.chat_add(thread, body.question, result["reply"], result["sources"], result["notes"])
        return JSONResponse(content={**result, "review_id": rid, "messages": saved})
    finally:
        store.close()


@app.get("/api/health")
def health():
    """Health check endpoint."""
    return {"status": "ok", "port": int(os.environ.get("YORAITO_PORT", DEFAULT_PORT))}


# ---------------------------------------------------------------------------
# Review workflow (Phase 7): start a review from two uploads, decide, sign off.
# Reviews live in a local DuckDB (YORAITO_REVIEW_DB, default reviews.db) and the
# review id is the handle the UI works with; no additional session state is kept.
# ---------------------------------------------------------------------------

class DecisionBody(BaseModel):
    target: str
    choice: Literal["approved", "rejected", "needs_info", "skipped"]
    comment: str = ""
    reviewer: str = "user"


class SignBody(BaseModel):
    reviewer: str = "user"


def _review_store() -> ReviewStore:
    return ReviewStore(os.environ.get("YORAITO_REVIEW_DB", "reviews.db"))


@app.post("/api/review/start")
def api_review_start(file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    """Diff two uploads and open a review for the result (a private copy of the files is kept for the Excel export)."""
    with _workdir() as workdir:
        path_a = _save_upload(file_a, workdir, "a")
        path_b = _save_upload(file_b, workdir, "b")
        report = compare_paths(path_a, path_b, name_a=_basename(file_a.filename), name_b=_basename(file_b.filename))
        store = _review_store()
        try:
            review_id = store.start_review(report)
        finally:
            store.close()
        save_review_files(review_id, path_a, path_b)
        return JSONResponse(content={"review_id": review_id, "report": report.model_dump(mode="json")})


@app.get("/api/review/list")
def api_review_list():
    store = _review_store()
    try:
        return JSONResponse(content={"reviews": store.list_reviews()})
    finally:
        store.close()


@app.get("/api/review/{review_id}")
def api_review_get(review_id: str):
    store = _review_store()
    try:
        report, status = store.get_review(review_id)
        return JSONResponse(content={"status": status, "report": report.model_dump(mode="json")})
    finally:
        store.close()


@app.post("/api/review/{review_id}/decide")
def api_review_decide(review_id: str, body: DecisionBody):
    store = _review_store()
    try:
        store.decide(review_id, body.target, body.choice, body.comment, body.reviewer)
        report, status = store.get_review(review_id)
        return JSONResponse(content={"status": status, "report": report.model_dump(mode="json")})
    finally:
        store.close()


class DecideRemainingBody(BaseModel):
    choice: Literal["approved", "rejected", "needs_info", "skipped"] = "approved"
    comment: str = "Accepted in bulk (all remaining items)"
    reviewer: str = "user"


@app.post("/api/review/{review_id}/decide-remaining")
def api_review_decide_remaining(review_id: str, body: DecideRemainingBody):
    """One decision for every item that has none yet; items already decided are not touched."""
    store = _review_store()
    try:
        count = store.decide_remaining(review_id, body.choice, body.comment, body.reviewer)
        report, status = store.get_review(review_id)
        return JSONResponse(content={"decided": count, "status": status, "report": report.model_dump(mode="json")})
    finally:
        store.close()


@app.post("/api/review/{review_id}/sign")
def api_review_sign(review_id: str, body: SignBody):
    store = _review_store()
    try:
        signature = store.sign_off(review_id, body.reviewer)
        report, status = store.get_review(review_id)
        return JSONResponse(content={"status": status, "signature": signature,
                                     "report": report.model_dump(mode="json")})
    finally:
        store.close()


@app.get("/api/review/{review_id}/verify")
def api_review_verify(review_id: str):
    store = _review_store()
    try:
        return JSONResponse(content={"ok": store.verify(review_id)})
    finally:
        store.close()


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _kept_files(review_id: str) -> tuple[Path, Path]:
    files = find_review_files(review_id)
    if files is None:
        raise FilesNotKept("This review has no copy of the two files yet. Choose the same two files you "
                           "compared, once, and the Excel view will work from then on.")
    return files


@app.post("/api/review/{review_id}/files")
def api_review_attach_files(review_id: str, file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    """Give a review its two files (for reviews made before they were kept). Each must match the review's fingerprint."""
    store = _review_store()
    try:
        report, _status = store.get_review(review_id)
    finally:
        store.close()
    with _workdir() as workdir:
        path_a = _save_upload(file_a, workdir, "a")
        path_b = _save_upload(file_b, workdir, "b")
        for side, path, expected in (("Before", path_a, report.files.a.sha256),
                                     ("After", path_b, report.files.b.sha256)):
            if file_fingerprint(path) != expected:
                raise ReviewError(f"The '{side}' file is not the one this review was made from "
                                  f"(expected {report.files.a.name if side == 'Before' else report.files.b.name}). "
                                  "Choose the same file you compared.")
        save_review_files(review_id, path_a, path_b)
    if find_review_files(review_id) is None:
        raise ReviewError("The files could not be saved next to the review database (is the folder writable?).")
    return JSONResponse(content={"ok": True})


def _redline_for_review(review_id: str, out_path: Path) -> None:
    """Write the highlighted workbook of a review, with the reviewer's decisions."""
    files = _kept_files(review_id)
    store = _review_store()
    try:
        report, _status = store.get_review(review_id)
    finally:
        store.close()
    write_redline(files[0], files[1], out_path, review=report,
                  name_a=report.files.a.name, name_b=report.files.b.name)


@app.get("/api/review/{review_id}/redline")
def api_review_redline(review_id: str):
    """Download the new file with the changes painted in (green added, red removed, amber changed)."""
    workdir = Path(tempfile.mkdtemp(prefix="yoraito-"))
    try:
        out = workdir / "changes.xlsx"
        _redline_for_review(review_id, out)
    except BaseException:
        shutil.rmtree(workdir, ignore_errors=True)
        raise
    return FileResponse(str(out), media_type=XLSX_MIME, filename=f"changes-{review_id}.xlsx",
                        background=BackgroundTask(shutil.rmtree, workdir, ignore_errors=True))


def _safe_zip_name(prefix: str, name: str) -> str:
    """A file name that is safe inside a zip, whatever the uploaded name looked like."""
    base = re.sub(r"[^\w.\- ()]", "_", Path(name or "file").name)[:120] or "file"
    return f"{prefix} - {base}"


@app.get("/api/review/{review_id}/download")
def api_review_download(review_id: str):
    """A zip with the two original files and the highlighted workbook, all from this computer's kept copies."""
    files = _kept_files(review_id)
    store = _review_store()
    try:
        report, _status = store.get_review(review_id)
    finally:
        store.close()
    workdir = Path(tempfile.mkdtemp(prefix="yoraito-"))
    try:
        redline = workdir / "changes.xlsx"
        write_redline(files[0], files[1], redline, review=report,
                      name_a=report.files.a.name, name_b=report.files.b.name)
        archive = workdir / "files.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(files[0], _safe_zip_name("before", report.files.a.name))
            z.write(files[1], _safe_zip_name("after", report.files.b.name))
            z.write(redline, "changes (differences highlighted).xlsx")
    except BaseException:
        shutil.rmtree(workdir, ignore_errors=True)
        raise
    return FileResponse(str(archive), media_type="application/zip", filename=f"comparison-{review_id}.zip",
                        background=BackgroundTask(shutil.rmtree, workdir, ignore_errors=True))


class DeleteBody(BaseModel):
    force: bool = False


@app.post("/api/review/{review_id}/archive")
def api_review_archive(review_id: str):
    store = _review_store()
    try:
        store.set_archived(review_id, True)
    finally:
        store.close()
    return JSONResponse(content={"ok": True})


@app.post("/api/review/{review_id}/unarchive")
def api_review_unarchive(review_id: str):
    store = _review_store()
    try:
        store.set_archived(review_id, False)
    finally:
        store.close()
    return JSONResponse(content={"ok": True})


@app.post("/api/review/{review_id}/delete")
def api_review_delete(review_id: str, body: DeleteBody | None = None):
    """Permanently remove a comparison and its kept files (a signed-off one only with ``force``)."""
    store = _review_store()
    try:
        store.delete_review(review_id, force=bool(body and body.force))
    finally:
        store.close()
    return JSONResponse(content={"ok": True})


@app.post("/api/review/{review_id}/redline/open")
def api_review_redline_open(review_id: str):
    """Write the highlighted workbook next to the review's files and open it in the default spreadsheet app.

    Safe because the server only answers this computer (see the security notes at the top).
    """
    _kept_files(review_id)  # also validates the id before it is used as a folder name
    folder = review_files_dir() / review_id
    for old in folder.glob("changes-*.xlsx"):  # earlier exports (best effort: one may still be open in Excel)
        try:
            old.unlink()
        except OSError:
            pass
    out = folder / f"changes-{datetime.now().strftime('%H%M%S')}.xlsx"
    _redline_for_review(review_id, out)
    return JSONResponse(content={"path": str(out), "opened": _open_in_default_app(out)})


def _open_in_default_app(path: Path) -> bool:
    try:
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except Exception:
        log.warning("could not open the highlighted workbook in a spreadsheet app", exc_info=True)
        return False


@app.get("/api/review/{review_id}/export")
def api_review_export(review_id: str):
    store = _review_store()
    try:
        package = store.export_package(review_id, Path(tempfile.mkdtemp(prefix="yoraito-")) / "review.json")
        return FileResponse(str(package), media_type="application/json",
                            filename=f"review-{review_id}.json",
                            background=BackgroundTask(package.unlink, True))
    finally:
        store.close()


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
