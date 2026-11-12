"""The launcher of the one-click program (installer_entry.py).

For a normal user, double-clicking the program has to just work: records go in the user's own data folder (not
wherever the program happened to be started from), a busy port is not a failure, and a second copy reuses the
running one.
"""

import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, "src")

import installer_entry as entry  # noqa: E402


def _unused_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def busy_port():
    """A port some other program is listening on."""
    holder = socket.socket()
    holder.bind(("127.0.0.1", 0))
    holder.listen()
    try:
        yield holder.getsockname()[1]
    finally:
        holder.close()


# --------------------------------------------------------------- where records live

def test_windows_records_go_to_localappdata(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    path = Path(entry.data_dir())
    assert path == tmp_path / "yoraito-model-diff" and path.is_dir()


def test_linux_records_follow_xdg_data_home(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert Path(entry.data_dir()) == tmp_path / "yoraito-model-diff"


def test_data_dir_is_never_the_current_folder(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    assert Path(entry.data_dir()).parent != Path.cwd()


# --------------------------------------------------------------- ports

def test_free_port_is_used_as_is():
    port = _unused_port()
    assert entry.choose_port(port) == (port, False)


def test_a_busy_port_is_skipped_not_an_error(busy_port, monkeypatch):
    monkeypatch.setattr(entry, "is_our_app", lambda port: False)   # something else owns it
    port, already = entry.choose_port(busy_port)
    assert port != busy_port and already is False
    assert busy_port < port <= busy_port + 20 and entry.port_is_free(port)


def test_a_running_copy_is_reused(busy_port, monkeypatch):
    monkeypatch.setattr(entry, "is_our_app", lambda port: True)
    assert entry.choose_port(busy_port) == (busy_port, True)


def test_another_program_is_not_mistaken_for_the_app(busy_port):
    # a plain TCP listener never answers /api/health
    assert entry.is_our_app(busy_port) is False


def test_port_is_free_reports_a_listener(busy_port):
    assert entry.port_is_free(busy_port) is False


def test_no_free_port_gives_a_clear_error(monkeypatch):
    monkeypatch.setattr(entry, "port_is_free", lambda port: False)
    monkeypatch.setattr(entry, "is_our_app", lambda port: False)
    with pytest.raises(RuntimeError, match="No free port"):
        entry.choose_port(17842)
