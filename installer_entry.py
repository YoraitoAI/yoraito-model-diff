"""Entry point for the one-click program (PyInstaller): starts the local web app for a normal user.

Double-click -> a console window opens (it shows the address and is how you stop the app: close it), the
browser opens on the app, and everything stays on this computer.

For people who are not developers it also:
* keeps the review records (``reviews.db``) in the user's own data folder, not in whatever folder the program
  happened to be started from (often Downloads);
* finds a free port if the usual one is busy, and re-opens the browser if the app is already running;
* shows what went wrong, and waits, instead of closing the window instantly on an error.
"""
import json
import os
import socket
import sys
import threading
import urllib.request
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


def data_dir() -> str:
    """Where this user's review records live (created if missing)."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    path = os.path.join(base, "yoraito-model-diff")
    os.makedirs(path, exist_ok=True)
    return path


def port_is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def is_our_app(port: int) -> bool:
    """Is yoraito-model-diff already answering on this port?"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1.5) as r:
            return json.load(r).get("status") == "ok"
    except Exception:
        return False


def choose_port(preferred: int) -> tuple[int, bool]:
    """(port, already_running). Prefer the usual port; reuse a running copy; else the next free one."""
    if port_is_free(preferred):
        return preferred, False
    if is_our_app(preferred):
        return preferred, True
    for port in range(preferred + 1, preferred + 21):
        if port_is_free(port):
            return port, False
    raise RuntimeError(f"No free port found between {preferred} and {preferred + 20}.")


def _open_browser(port: int) -> None:
    webbrowser.open(f"http://localhost:{port}")


def _wait_for_key() -> None:
    """Keep the window open so the user can read an error (only when a person is at the keyboard)."""
    try:
        if sys.stdin is not None and sys.stdin.isatty():
            input("\nPress Enter to close this window...")
    except Exception:
        pass


if __name__ == "__main__":
    try:
        os.environ.setdefault("YORAITO_REVIEW_DB", os.path.join(data_dir(), "reviews.db"))
        preferred = int(os.environ.get("YORAITO_PORT", DEFAULT_PORT))
        port, already_running = choose_port(preferred)
        url = f"http://localhost:{port}"
        if already_running:
            print(f"yoraito-model-diff is already running at {url}. Opening it in your browser.")
            if os.environ.get("YORAITO_NO_BROWSER") != "1":
                _open_browser(port)
            sys.exit(0)
        os.environ["YORAITO_PORT"] = str(port)
        print("=" * 60)
        print("  yoraito-model-diff")
        print(f"  Open {url} if your browser does not open by itself.")
        print("  Your files stay on this computer; nothing is uploaded.")
        print(f"  Your review records are saved in: {os.environ['YORAITO_REVIEW_DB']}")
        print("  Keep this window open while you use the app. Close it to stop.")
        print("=" * 60)
        if os.environ.get("YORAITO_NO_BROWSER") != "1":
            threading.Timer(1.5, _open_browser, args=(port,)).start()
        main()  # blocks until the user stops the server
    except SystemExit:
        raise
    except KeyboardInterrupt:
        pass
    except Exception as exc:  # a normal user needs to see this, not a window that vanishes
        print(f"\nSorry, yoraito-model-diff could not start: {exc}")
        _wait_for_key()
        sys.exit(1)
