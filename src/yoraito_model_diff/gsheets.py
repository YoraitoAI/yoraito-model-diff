"""Google Sheets support for yoraito-model-diff.

Parse Google Sheets into the same Model format as Excel/CSV files.
Supports public sheets (no auth) and authenticated sheets (service account).
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any

from yoraito_model_diff.errors import FeatureUnavailable, ModelDiffError, ParseLimitExceeded, SheetFetchError
from yoraito_model_diff.limits import Limits
from yoraito_model_diff.log import get_logger
from yoraito_model_diff.parser import Model, Sheet, Cell

log = get_logger("gsheets")
FETCH_TIMEOUT_S = 30
CREDENTIALS_ENV = "YORAITO_GOOGLE_CREDENTIALS"
_FETCH_FAILED = ("Could not fetch the Google Sheet. Check the link and that sharing is set to "
                 "'anyone with the link can view'.")


def _extract_sheet_id(url_or_id: str) -> str:
    """Extract spreadsheet ID from a Google Sheets URL or return as-is if already an ID."""
    # Match URL patterns
    patterns = [
        r"/spreadsheets/d/([a-zA-Z0-9_-]+)",
        r"key=([a-zA-Z0-9_-]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, url_or_id)
        if match:
            return match.group(1)
    # Assume it's already an ID
    return url_or_id


def parse_google_sheet_public(url_or_id: str, sheet_name: str | None = None) -> Model:
    """Parse a public Google Sheet via CSV export (no auth required).

    Only works for publicly shared sheets. Exports each sheet as CSV.
    """
    import urllib.request

    sheet_id = _extract_sheet_id(url_or_id)
    model = Model(file_path=f"gsheets:{sheet_id}", file_hash="")

    # Get sheet list via the public HTML page
    # Use the CSV export endpoint for each sheet
    # First, try to get the list of sheet names
    try:
        import json
        # Use the Google Sheets API v4 (public, no key needed for public sheets)
        # Fallback: try CSV export for default sheet
        csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv"
        if sheet_name:
            # Need gid; try to find it
            csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&sheet={sheet_name}"

        max_bytes = Limits.from_env().max_file_bytes
        with urllib.request.urlopen(csv_url, timeout=FETCH_TIMEOUT_S) as response:
            raw = response.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise ParseLimitExceeded("The Google Sheet is larger than the size limit.")
        content = raw.decode("utf-8")

        _parse_csv_content(content, "Sheet1", model)
        model.file_hash = hashlib.sha256(content.encode()).hexdigest()
        return model
    except ModelDiffError:
        raise
    except Exception:
        log.warning("gsheets_public_fetch_failed", exc_info=True)
        raise SheetFetchError(_FETCH_FAILED)


def parse_google_sheet_auth(url_or_id: str, credentials_path: str | None = None,
                           sheet_names: list[str] | None = None) -> Model:
    """Parse a Google Sheet using gspread with service account auth.

    Args:
        url_or_id: Google Sheets URL or spreadsheet ID
        credentials_path: Path to service account JSON credentials file
        sheet_names: Optional list of sheet names to parse (default: all)

    Returns:
        Model object with all sheets parsed
    """
    try:
        import gspread
        from google.oauth2.service_account import Credentials
    except ImportError:
        raise FeatureUnavailable("Authenticated Google Sheets needs extra packages. "
                                 "Install with: pip install \"yoraito-model-diff[sheets]\"")

    sheet_id = _extract_sheet_id(url_or_id)

    try:
        if credentials_path:
            scopes = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
            creds = Credentials.from_service_account_file(credentials_path, scopes=scopes)
            gc = gspread.authorize(creds)
        else:
            # Try default credentials
            gc = gspread.service_account()

        spreadsheet = gc.open_by_key(sheet_id)
    except Exception:
        log.warning("gsheets_auth_open_failed", exc_info=True)
        raise SheetFetchError("Could not open the Google Sheet with the configured service account. "
                              "Check the link and that the sheet is shared with it.")
    model = Model(file_path=f"gsheets:{sheet_id}", file_hash="")

    all_content = []
    for ws in spreadsheet.worksheets():
        if sheet_names and ws.title not in sheet_names:
            continue

        sheet = Sheet(name=ws.title, dimensions=(ws.row_count, ws.col_count))

        # Get all values
        values = ws.get_all_values()
        for row_idx, row in enumerate(values, 1):
            for col_idx, value in enumerate(row, 1):
                if value == "":
                    continue
                from openpyxl.utils import get_column_letter
                ref = f"{get_column_letter(col_idx)}{row_idx}"

                # Check if it's a formula
                formula = None
                if isinstance(value, str) and value.startswith("="):
                    formula = value

                # Try to convert to number
                parsed_value = value
                try:
                    if "." in str(value):
                        parsed_value = float(value)
                    else:
                        parsed_value = int(value)
                except (ValueError, TypeError):
                    pass

                sheet.cells[ref] = Cell(
                    sheet=ws.title,
                    ref=ref,
                    value=parsed_value,
                    formula=formula,
                )

        model.sheets[ws.title] = sheet
        all_content.append(str(values))

    model.file_hash = hashlib.sha256("".join(all_content).encode()).hexdigest()
    return model


def parse_google_sheet(url_or_id: str, credentials_path: str | None = None,
                      sheet_names: list[str] | None = None, public: bool = False) -> Model:
    """Parse a Google Sheet into a Model.

    Args:
        url_or_id: Google Sheets URL or spreadsheet ID
        credentials_path: Path to service account JSON (for authenticated access)
        sheet_names: Optional list of sheet names to parse
        public: If True, try public CSV export (no auth)

    Returns:
        Model object
    """
    if public:
        return parse_google_sheet_public(url_or_id)
    return parse_google_sheet_auth(url_or_id, credentials_path, sheet_names)


def parse_google_sheet_from_env(url_or_id: str, sheet_names: list[str] | None = None) -> Model:
    """Parse a Google Sheet using server-side configuration only.

    If ``YORAITO_GOOGLE_CREDENTIALS`` (path to a service-account JSON) is set in the
    environment, use authenticated access; otherwise the public CSV export. The
    credentials path is NEVER taken from a request, a CLI argument or an MCP call.
    """
    credentials_path = os.environ.get(CREDENTIALS_ENV, "").strip()
    if credentials_path:
        return parse_google_sheet_auth(url_or_id, credentials_path, sheet_names)
    return parse_google_sheet_public(url_or_id)


def _parse_csv_content(content: str, sheet_name: str, model: Model):
    """Parse CSV content into a Sheet."""
    import csv
    import io

    reader = csv.reader(io.StringIO(content))
    sheet = Sheet(name=sheet_name)
    row_idx = 1
    for row in reader:
        for col_idx, value in enumerate(row, 1):
            if value == "":
                continue
            from openpyxl.utils import get_column_letter
            ref = f"{get_column_letter(col_idx)}{row_idx}"

            parsed_value = value
            try:
                if "." in str(value):
                    parsed_value = float(value)
                else:
                    parsed_value = int(value)
            except (ValueError, TypeError):
                pass

            sheet.cells[ref] = Cell(
                sheet=sheet_name,
                ref=ref,
                value=parsed_value,
            )
        row_idx += 1

    if sheet.cells:
        max_col = max(int(''.join(c for c in ref if c.isalpha()) and __import__('openpyxl.utils', fromlist=['column_index_from_string']).column_index_from_string(''.join(c for c in ref if c.isalpha())) or 0) for ref in sheet.cells)
        max_row = max(int(''.join(c for c in ref if c.isdigit())) for ref in sheet.cells)
        sheet.dimensions = (max_row, max_col)

    model.sheets[sheet_name] = sheet
