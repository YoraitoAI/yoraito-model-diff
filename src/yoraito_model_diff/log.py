"""Logging setup shared by the CLI, web app and MCP server.

* Logs go to **stderr** (the MCP server uses stdout for its protocol).
* Optional file: set ``YORAITO_LOG_FILE``.
* ``YORAITO_LOG_LEVEL`` (default INFO). At INFO and below we log event codes and
  counts only -- never cell contents or file paths. Tracebacks are logged at ERROR.
"""

from __future__ import annotations

import logging
import os

LOGGER_NAME = "yoraito_model_diff"
_configured = False


def get_logger(name: str | None = None) -> logging.Logger:
    return logging.getLogger(f"{LOGGER_NAME}.{name}" if name else LOGGER_NAME)


def configure_logging(debug: bool = False) -> None:
    """Idempotent: safe to call from every entry point."""
    global _configured
    if _configured:
        return
    level_name = "DEBUG" if debug else os.environ.get("YORAITO_LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    root = logging.getLogger(LOGGER_NAME)
    root.setLevel(level)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handler = logging.StreamHandler()  # stderr
    handler.setFormatter(fmt)
    root.addHandler(handler)
    log_file = os.environ.get("YORAITO_LOG_FILE")
    if log_file:
        try:
            fh = logging.FileHandler(log_file, encoding="utf-8")
            fh.setFormatter(fmt)
            root.addHandler(fh)
        except OSError:
            root.warning("log_file_unwritable")
    root.propagate = False
    _configured = True
