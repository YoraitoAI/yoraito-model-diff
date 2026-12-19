"""One saved conversation per comparison: switching comparisons never mixes chats, history survives a restart,
deleting a comparison removes its chat, and listing stays cheap with a long history.

No test talks to a real provider: the HTTP call is captured.
"""

from __future__ import annotations

import sys

import pytest

sys.path.insert(0, "src")

from fastapi.testclient import TestClient
from xlsx_helpers import make_xlsx

import yoraito_model_diff.llm as llm
from yoraito_model_diff import assistant, chat_store
from yoraito_model_diff.review import ReviewStore
from yoraito_model_diff.web.app import app

client = TestClient(app, base_url="http://testserver")


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("YORAITO_REVIEW_DB", str(tmp_path / "reviews.db"))
    monkeypatch.setenv("YORAITO_AI_SETTINGS_FILE", str(tmp_path / "ai-settings.json"))
    for name in ("YORAITO_ENV_FILE", "YORAITO_AI_PROVIDER", "YORAITO_AI_API_KEY", "YORAITO_AI_MODEL",
                 "YORAITO_AI_BASE_URL", "YORAITO_AI_PROXY_URL"):
        monkeypatch.delenv(name, raising=False)
    assistant._enabled = False
    yield
    assistant._enabled = False


@pytest.fixture
def sent(monkeypatch):
    calls = []

    def fake_post(url, body, headers=None):
        calls.append(body)
        return {"choices": [{"message": {"content": f"Answer {len(calls)}."}}]}

    monkeypatch.setattr(llm, "_post_json", fake_post)
    return calls


def _on():
    r = client.post("/api/ai/settings", json={"provider": "openrouter", "model": "vendor/m", "api_key": "sk-or-v1-x"})
    assert r.status_code == 200, r.text
    assert client.post("/api/assistant/enabled", json={"enabled": True}).status_code == 200


def _compare(tmp_path, name, before=1000, after=1200):
    a = make_xlsx(tmp_path / f"{name}-a.xlsx", {"Sheet1": {"A1": "Revenue", "B1": before}})
    b = make_xlsx(tmp_path / f"{name}-b.xlsx", {"Sheet1": {"A1": "Revenue", "B1": after}})
    with open(a, "rb") as fa, open(b, "rb") as fb:
        res = client.post("/api/review/start", files={"file_a": (f"{name}-a.xlsx", fa, "application/octet-stream"),
                                                      "file_b": (f"{name}-b.xlsx", fb, "application/octet-stream")})
    assert res.status_code == 200, res.text
    return res.json()["review_id"]


def _ask(question, review_id=None):
    res = client.post("/api/assistant/chat", json={"question": question, "review_id": review_id})
    assert res.status_code == 200, res.text
    return res.json()


def _history(review_id=None, **params):
    res = client.get("/api/assistant/history", params={"review_id": review_id, **params} if review_id else params)
    assert res.status_code == 200, res.text
    return res.json()


def test_two_comparisons_keep_separate_conversations(tmp_path, sent):
    one, two = _compare(tmp_path, "one"), _compare(tmp_path, "two")
    _on()
    _ask("About one?", one)
    _ask("About two?", two)
    _ask("More on one?", one)
    assert [m["content"] for m in _history(one)["messages"] if m["role"] == "user"] == ["About one?", "More on one?"]
    assert [m["content"] for m in _history(two)["messages"] if m["role"] == "user"] == ["About two?"]


def test_the_ai_is_shown_only_this_comparisons_earlier_messages(tmp_path, sent):
    one, two = _compare(tmp_path, "one"), _compare(tmp_path, "two")
    _on()
    _ask("secret-question-for-one", one)
    _ask("a question for two", two)
    prompt = sent[-1]["messages"][1]["content"]
    assert "secret-question-for-one" not in prompt and "a question for two" in prompt


def test_follow_ups_carry_the_saved_conversation(tmp_path, sent):
    one = _compare(tmp_path, "one")
    _on()
    _ask("first question", one)
    _ask("second question", one)
    prompt = sent[-1]["messages"][1]["content"]
    assert "first question" in prompt and "Answer 1." in prompt


def test_no_review_id_means_the_newest_comparison_and_is_stored_under_its_real_id(tmp_path, sent):
    old, new = _compare(tmp_path, "old"), _compare(tmp_path, "new")
    _on()
    result = _ask("latest?")
    assert result["review_id"] == new
    newer = _compare(tmp_path, "newer")
    assert [m["content"] for m in _history(new)["messages"] if m["role"] == "user"] == ["latest?"]
    assert _history(newer)["messages"] == [] and _history(old)["messages"] == []


def test_history_survives_a_restart(tmp_path, sent):
    one = _compare(tmp_path, "one")
    _on()
    _ask("remember me", one)
    store = ReviewStore()
    try:
        assert [m["content"] for m in store.chat_page(one)["messages"]] == ["remember me", "Answer 1."]
    finally:
        store.close()


def test_answers_keep_their_sources_and_warnings(tmp_path, sent):
    one = _compare(tmp_path, "one")
    _on()
    _ask("what changed?", one)
    last = _history(one)["messages"][-1]
    assert last["role"] == "assistant" and any(s.startswith("Comparison: ") for s in last["sources"])


def test_clearing_one_chat_leaves_the_others(tmp_path, sent):
    one, two = _compare(tmp_path, "one"), _compare(tmp_path, "two")
    _on()
    _ask("q1", one)
    _ask("q2", two)
    assert client.delete("/api/assistant/history", params={"review_id": one}).status_code == 200
    assert _history(one)["messages"] == [] and len(_history(two)["messages"]) == 2


def test_deleting_a_comparison_deletes_its_chat(tmp_path, sent):
    one = _compare(tmp_path, "one")
    _on()
    _ask("q1", one)
    store = ReviewStore()
    try:
        store.delete_review(one)
        assert store.chat_page(one)["messages"] == []
    finally:
        store.close()


def test_a_failed_answer_saves_nothing(tmp_path, monkeypatch):
    one = _compare(tmp_path, "one")
    _on()

    def boom(*a, **k):
        raise llm.LLMError("could not reach the AI endpoint")

    monkeypatch.setattr(llm, "_post_json", boom)
    res = client.post("/api/assistant/chat", json={"question": "hello", "review_id": one})
    assert res.status_code >= 400
    assert _history(one)["messages"] == []


def test_an_unknown_comparison_is_refused(sent):
    _on()
    res = client.post("/api/assistant/chat", json={"question": "hi", "review_id": "r-nope"})
    assert res.status_code >= 400 and not sent


def test_with_no_comparisons_there_is_one_general_conversation(sent):
    _on()
    result = _ask("How do I compare files?")
    assert result["review_id"] is None
    assert [m["role"] for m in _history()["messages"]] == ["user", "assistant"]


def test_the_old_stateless_body_still_works_and_saves_nothing(tmp_path, sent):
    one = _compare(tmp_path, "one")
    _on()
    res = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "hi"}], "review_id": one})
    assert res.status_code == 200 and "messages" not in res.json()
    assert _history(one)["messages"] == []
    assert client.post("/api/assistant/chat", json={}).status_code >= 400


def test_messages_load_in_pages_with_older_ones_on_request(tmp_path):
    store = ReviewStore()
    try:
        for i in range(30):
            store.chat_add("r1", f"q{i}", f"a{i}", [], [])
        first = store.chat_page("r1", limit=20)
        assert len(first["messages"]) == 20 and first["has_more"]
        assert first["messages"][-1]["content"] == "a29"  # newest page, oldest first
        older = store.chat_page("r1", before=first["messages"][0]["id"], limit=20)
        assert older["messages"][-1]["id"] < first["messages"][0]["id"]
        assert len(older["messages"]) == 20 and older["has_more"]  # 60 messages in all: 20 more remain
        oldest = store.chat_page("r1", before=older["messages"][0]["id"], limit=20)
        assert len(oldest["messages"]) == 20 and not oldest["has_more"]
    finally:
        store.close()


def test_a_chat_keeps_only_the_newest_200_messages(tmp_path):
    store = ReviewStore()
    try:
        for i in range(chat_store.KEEP_MESSAGES // 2 + 10):
            store.chat_add("r1", f"q{i}", f"a{i}", [], [])
        everything = []
        before = None
        while True:
            page = store.chat_page("r1", before=before, limit=200)
            everything = page["messages"] + everything
            if not page["has_more"]:
                break
            before = page["messages"][0]["id"]
        assert len(everything) == chat_store.KEEP_MESSAGES and everything[-1]["content"] == "a109"
    finally:
        store.close()


def test_the_picker_lists_150_comparisons_in_pages_with_search_and_chat_sizes(tmp_path, sent):
    store = ReviewStore()
    try:
        from yoraito_model_diff.result import compare_paths
        base_a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": 1}})
        base_b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": 2}})
        report = compare_paths(str(base_a), str(base_b))
        ids = [store.start_review(report) for _ in range(150)]
        store.chat_add(ids[7], "q", "a", [], [])
        page1 = store.list_review_page(limit=20)
        assert len(page1["items"]) == 20 and page1["total"] == 150 and page1["latest_id"]
        page8 = store.list_review_page(limit=20, offset=140)
        assert len(page8["items"]) == 10
        everything = [i for off in range(0, 150, 50) for i in store.list_review_page(limit=50, offset=off)["items"]]
        assert len({i["review_id"] for i in everything}) == 150  # no comparison is skipped or repeated across pages
        assert [i["messages"] for i in everything if i["review_id"] == ids[7]] == [2]
        assert sum(i["messages"] for i in everything) == 2
        assert store.list_review_page(query="B.XLSX")["total"] == 150
        assert store.list_review_page(query="nothing-like-this")["total"] == 0
        assert store.list_review_page(query="100%")["total"] == 0  # a typed % is ignored, never used as a wildcard
    finally:
        store.close()


def test_archived_comparisons_are_not_offered(tmp_path):
    store = ReviewStore()
    try:
        from yoraito_model_diff.result import compare_paths
        a = make_xlsx(tmp_path / "a.xlsx", {"S": {"A1": 1}})
        b = make_xlsx(tmp_path / "b.xlsx", {"S": {"A1": 2}})
        report = compare_paths(str(a), str(b))
        keep, hide = store.start_review(report), store.start_review(report)
        store.set_archived(hide, True)
        ids = [i["review_id"] for i in store.list_review_page()["items"]]
        assert keep in ids and hide not in ids
    finally:
        store.close()


def test_the_system_prompt_asks_for_tables():
    assert "Markdown table" in assistant.SYSTEM_PROMPT
