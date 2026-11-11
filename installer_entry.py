"""Entry point for the one-file installer (PyInstaller) -- starts the local web app.

Runs the server in the foreground (the console window is how users see the URL
and stop the app with Ctrl+C / closing the window) and opens the browser once.
"""
import os
import sys
import threading
import webbrowser

# Running without a console (--noconsole): uvicorn's logging expects real streams.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

bundle_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
src_dir = os.path.join(bundle_dir, "src")
if os.path.isdir(src_dir):
    sys.path.insert(0, src_dir)

from yoraito_model_diff.web.app import DEFAULT_PORT, main  # noqa: E402


def _open_browser(port: int) -> None:
    webbrowser.open(f"http://localhost:{port}")


if __name__ == "__main__":
    port = int(os.environ.get("YORAITO_PORT", DEFAULT_PORT))
    if os.environ.get("YORAITO_NO_BROWSER") != "1":
        threading.Timer(1.5, _open_browser, args=(port,)).start()
    main()  # blocks until the user stops the server
