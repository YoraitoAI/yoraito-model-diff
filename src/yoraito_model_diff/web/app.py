"""FastAPI web application for yoraito-model-diff.

Runs locally on port 17842. All processing happens on the user's machine.
Files never leave the computer.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from yoraito_model_diff.parser import parse_file
from yoraito_model_diff.diff import diff_models
from yoraito_model_diff.formula import summarize_formula_change
from yoraito_model_diff.impact import analyze_impact
from yoraito_model_diff.ai_summary import generate_ai_summary
from yoraito_model_diff.report import generate_markdown, generate_html, generate_json
from yoraito_model_diff.shifted import detect_shifts
from yoraito_model_diff.version import save_version, list_versions, diff_versions, VersionHistory
from yoraito_model_diff.gsheets import parse_google_sheet

DEFAULT_PORT = 17842

app = FastAPI(
    title="yoraito-model-diff",
    description="Diff two Excel/CSV financial models. Local-first, no cloud.",
    version="0.1.0",
)

# CORS for Excel/Sheets add-ins calling localhost
from fastapi.middleware.cors import CORSMiddleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir), html=True), name="static")


@app.get("/", response_class=HTMLResponse)
async def index():
    """Serve the main page."""
    index_path = static_dir / "index.html"
    if index_path.exists():
        return HTMLResponse(content=index_path.read_text())
    return HTMLResponse(content="<h1>yoraito-model-diff</h1><p>Frontend not found.</p>")


@app.post("/api/diff")
async def api_diff(file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    """Diff two uploaded model files."""
    # Save uploaded files to temp directory
    tmp_dir = Path(tempfile.mkdtemp(prefix="yoraito-"))
    path_a = tmp_dir / file_a.filename
    path_b = tmp_dir / file_b.filename

    with open(path_a, "wb") as f:
        shutil.copyfileobj(file_a.file, f)
    with open(path_b, "wb") as f:
        shutil.copyfileobj(file_b.file, f)

    try:
        model_a = parse_file(path_a)
        model_b = parse_file(path_b)
        result = diff_models(model_a, model_b)

        # Build response
        data = {
            "file_a": file_a.filename,
            "file_b": file_b.filename,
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
        return JSONResponse(content=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        # Clean up temp files
        shutil.rmtree(tmp_dir, ignore_errors=True)


@app.post("/api/ai-summary")
async def api_ai_summary(file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    """Generate AI summary of changes."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="yoraito-"))
    path_a = tmp_dir / file_a.filename
    path_b = tmp_dir / file_b.filename

    with open(path_a, "wb") as f:
        shutil.copyfileobj(file_a.file, f)
    with open(path_b, "wb") as f:
        shutil.copyfileobj(file_b.file, f)

    try:
        model_a = parse_file(path_a)
        model_b = parse_file(path_b)
        result = diff_models(model_a, model_b)
        summary = generate_ai_summary(result)
        return JSONResponse(content={"summary": summary})
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@app.post("/api/impact")
async def api_impact(file_b: UploadFile = File(...), sheet: str = Form(...), cell: str = Form(...)):
    """Get impact analysis for a changed cell."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="yoraito-"))
    path_b = tmp_dir / file_b.filename

    with open(path_b, "wb") as f:
        shutil.copyfileobj(file_b.file, f)

    try:
        model_b = parse_file(path_b)
        changed_cells = [(sheet, cell, "changed")]
        results = analyze_impact(model_b, changed_cells)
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
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@app.post("/api/export/{format}")
async def api_export(format: str, file_a: UploadFile = File(...), file_b: UploadFile = File(...)):
    """Export diff report in specified format."""
    if format not in ("markdown", "html", "json", "pdf", "console"):
        raise HTTPException(status_code=400, detail=f"Unknown format: {format}")

    tmp_dir = Path(tempfile.mkdtemp(prefix="yoraito-"))
    path_a = tmp_dir / file_a.filename
    path_b = tmp_dir / file_b.filename

    with open(path_a, "wb") as f:
        shutil.copyfileobj(file_a.file, f)
    with open(path_b, "wb") as f:
        shutil.copyfileobj(file_b.file, f)

    try:
        model_a = parse_file(path_a)
        model_b = parse_file(path_b)
        result = diff_models(model_a, model_b)

        if format == "markdown":
            content = generate_markdown(result)
            return JSONResponse(content={"content": content, "format": "markdown"})
        elif format == "html":
            content = generate_html(result)
            return JSONResponse(content={"content": content, "format": "html"})
        elif format == "json":
            content = generate_json(result)
            return JSONResponse(content={"content": content, "format": "json"})
        elif format == "console":
            from yoraito_model_diff.report import generate_console
            content = generate_console(result)
            return JSONResponse(content={"content": content, "format": "console"})
        elif format == "pdf":
            pdf_path = tmp_dir / "report.pdf"
            from yoraito_model_diff.report import generate_pdf
            generate_pdf(result, str(pdf_path))
            return FileResponse(str(pdf_path), media_type="application/pdf", filename="diff_report.pdf")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        pass  # Don't clean up yet for PDF download


@app.post("/api/diff-sheets")
async def api_diff_sheets(url_a: str = Form(...), url_b: str = Form(...), credentials_path: str = Form("")):
    """Diff two Google Sheets by URL."""
    try:
        if credentials_path:
            model_a = parse_google_sheet(url_a, credentials_path=credentials_path)
            model_b = parse_google_sheet(url_b, credentials_path=credentials_path)
        else:
            model_a = parse_google_sheet(url_a, public=True)
            model_b = parse_google_sheet(url_b, public=True)

        result = diff_models(model_a, model_b)

        data = {
            "url_a": url_a,
            "url_b": url_b,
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
                }
                for c in result.cell_changes
            ],
        }
        return JSONResponse(content=data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/llm-status")
async def llm_status():
    """Check LLM availability."""
    from yoraito_model_diff.llm import check_llm_available
    return check_llm_available()


@app.get("/api/health")
async def health():
    """Health check endpoint."""
    return {"status": "ok", "port": DEFAULT_PORT}


def _json_safe(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def main():
    """Run the web server."""
    import uvicorn
    port = int(os.environ.get("YORAITO_PORT", DEFAULT_PORT))
    print(f"Starting yoraito-model-diff web app on http://localhost:{port}")
    print(f"Open your browser to http://localhost:{port}")
    uvicorn.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
