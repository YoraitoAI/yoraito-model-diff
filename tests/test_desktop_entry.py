"""The desktop backend entry (desktop/desktop_entry.py): data migration, blocked routes, environment."""
import importlib.util
import os
from pathlib import Path

import pytest

ENTRY = Path(__file__).resolve().parent.parent / "desktop" / "desktop_entry.py"


@pytest.fixture(scope="module")
def entry():
    spec = importlib.util.spec_from_file_location("desktop_entry_under_test", ENTRY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _legacy(tmp_path):
    legacy = tmp_path / "yoraito-model-diff"
    (legacy / "review_files" / "r1").mkdir(parents=True)
    (legacy / "reviews.db").write_bytes(b"OLD-DB")
    (legacy / "reviews.db.wal").write_bytes(b"OLD-WAL")
    (legacy / "ai-settings.json").write_bytes(b'{"provider":"ollama"}')
    (legacy / "review_files" / "r1" / "a.xlsx").write_bytes(b"A")
    return legacy


def test_earlier_data_is_copied_and_the_original_is_left_alone(entry, tmp_path):
    legacy = _legacy(tmp_path)
    new = tmp_path / "Yoraito"
    new.mkdir()
    assert entry.migrate_legacy_data(new, legacy) == "copied earlier data"
    assert (new / "reviews.db").read_bytes() == b"OLD-DB"
    assert (new / "reviews.db.wal").read_bytes() == b"OLD-WAL"
    assert (new / "ai-settings.json").read_bytes() == b'{"provider":"ollama"}'
    assert (new / "review_files" / "r1" / "a.xlsx").read_bytes() == b"A"
    # the original is untouched
    assert (legacy / "reviews.db").read_bytes() == b"OLD-DB"
    assert (legacy / "review_files" / "r1" / "a.xlsx").exists()


def test_an_existing_new_database_is_never_overwritten(entry, tmp_path):
    legacy = _legacy(tmp_path)
    new = tmp_path / "Yoraito"
    new.mkdir()
    (new / "reviews.db").write_bytes(b"NEW-DB")
    assert entry.migrate_legacy_data(new, legacy) == "kept existing data"
    assert (new / "reviews.db").read_bytes() == b"NEW-DB"
    assert not (new / "review_files").exists()


def test_no_earlier_data_is_not_an_error(entry, tmp_path):
    new = tmp_path / "Yoraito"
    new.mkdir()
    assert entry.migrate_legacy_data(new, tmp_path / "nothing-here") == "no earlier data"


def test_a_failed_copy_leaves_no_half_copied_database(entry, tmp_path, monkeypatch):
    legacy = _legacy(tmp_path)
    new = tmp_path / "Yoraito"
    new.mkdir()

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(entry.shutil, "copytree", boom)
    with pytest.raises(OSError):
        entry.migrate_legacy_data(new, legacy)
    assert not (new / "reviews.db").exists() and not (new / "reviews.db.wal").exists()
    assert not (new / "ai-settings.json").exists()
    assert (legacy / "reviews.db").read_bytes() == b"OLD-DB"  # original intact, next start retries


def test_environment_points_all_data_at_the_yoraito_folder(entry, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("YORAITO_AI_PROVIDER", "openai")
    monkeypatch.setenv("YORAITO_AI_API_KEY", "sk-secret")
    monkeypatch.setenv("YORAITO_AI_SETTINGS_FILE", "/tmp/elsewhere.json")
    monkeypatch.setenv("YORAITO_GOOGLE_CREDENTIALS", "x.json")
    for name in ("YORAITO_REVIEW_DB", "YORAITO_REVIEW_FILES", "YORAITO_LOG_FILE", "YORAITO_NO_BROWSER"):
        monkeypatch.delenv(name, raising=False)
    base = entry.configure_environment()
    assert base == tmp_path / "Yoraito"
    assert Path(os.environ["YORAITO_REVIEW_DB"]) == base / "reviews.db"
    assert Path(os.environ["YORAITO_REVIEW_FILES"]) == base / "review_files"
    assert Path(os.environ["YORAITO_LOG_FILE"]).parent == base / "logs"
    for name in entry.SCRUBBED_ENV:
        assert name not in os.environ  # a stray setting cannot switch on a cloud service
    monkeypatch.delenv("YORAITO_REVIEW_DB")  # the entry set these for the test process: clean up
    monkeypatch.delenv("YORAITO_REVIEW_FILES")
    monkeypatch.delenv("YORAITO_LOG_FILE")
    monkeypatch.delenv("YORAITO_NO_BROWSER")


def test_routes_that_could_send_data_elsewhere_are_switched_off(entry):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()

    @app.post("/api/ai-summary")
    def _ai():
        return {"summary": "local AI"}

    @app.get("/api/llm-status")
    def _llm():
        return {"configured": False}

    @app.get("/api/ai/settings")
    def _ai_settings():
        return {"configured": False}

    @app.post("/api/diff-sheets")
    def _sheets():
        return {"sent": True}

    @app.get("/api/health")
    def _health():
        return {"status": "ok"}

    entry.block_external_routes(app)
    client = TestClient(app)
    # AI routes stay available: they only call out when the user saves a provider in AI settings.
    assert client.post("/api/ai-summary").status_code == 200
    assert client.get("/api/llm-status").status_code == 200
    assert client.get("/api/ai/settings").status_code == 200
    assert client.post("/api/diff-sheets").status_code == 404
    assert client.get("/api/health").json() == {"status": "ok"}


def test_the_parent_check_sees_this_process_and_a_dead_one(entry):
    assert entry._process_is_running(os.getpid())
    assert not entry._process_is_running(4_000_000)
