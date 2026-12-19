"""The assistant's retrieval: does a question pull in the right help topics and the right changes?

This is the project's evaluation of the assistant's *grounding*, and it runs offline: no provider is called.
``GOLDEN_HELP`` is the set of questions people really ask about the app and the topic that must answer each one;
add a row when a question is found that the assistant answers badly (then fix the topic or its keywords).
``test_every_topic_is_reachable`` fails if a topic is added that no question can find.
"""

from __future__ import annotations

import pytest
from xlsx_helpers import make_xlsx
from fastapi.testclient import TestClient

import yoraito_model_diff.llm as llm
from yoraito_model_diff import assistant, assistant_knowledge
from yoraito_model_diff.web.app import app

client = TestClient(app, base_url="http://testserver")

# (question, topic id that must be among the retrieved topics)
GOLDEN_HELP = [
    ("How do I compare two files?", "compare-steps"),
    ("what does the amber colour mean", "excel-colours"),
    ("What do green and red mean in the Excel file?", "excel-colours"),
    ("is my file uploaded to the cloud?", "privacy"),
    ("Is my data private and safe?", "privacy"),
    ("where do I put my api key", "ai-settings"),
    ("which AI providers can I use?", "ai-settings"),
    ("how do I delete an old comparison", "activity-log"),
    ("how do I archive a comparison", "activity-log"),
    ("my key was refused", "ai-errors"),
    ("the AI says it timed out", "ai-errors"),
    ("how do i install on windows", "desktop-app"),
    ("Windows protected your PC message", "desktop-app"),
    ("can I export to pdf", "export"),
    ("how do I turn on the chatbot", "ai-chat"),
    ("what does high impact mean", "severity"),
    ("what checks does it raise?", "severity"),
    ("does it work with .xls files", "file-types"),
    ("how do I approve the changes / sign off", "signoff"),
    ("what happens when a row is inserted", "structure"),
    ("how do I open an old comparison in Google Sheets", "open-excel-sheets"),
    ("can Claude Desktop use this through MCP", "cli-mcp"),
    ("what is the AI summary and what does unverified mean", "ai-summary"),
    ("What is Model Diff?", "overview"),
    ("what does this tool do for finance reviewers", "overview"),
    ("What can you do?", "overview"),
    ("tell me about this app", "overview"),
]

# Questions about the data, or nothing to do with the app, must not drag help text in.
NO_HELP = ["what changed in revenue?", "which formulas changed?", "what is the riskiest change", "what did I compare recently?",
           "what is the capital of France", "hi", "summarize this report", "what is this change?"]


@pytest.mark.parametrize("question,topic", GOLDEN_HELP)
def test_help_questions_find_their_topic(question, topic):
    assert topic in [t["id"] for t in assistant.retrieve_help(question)]


@pytest.mark.parametrize("question", NO_HELP)
def test_data_questions_do_not_pull_in_help(question):
    assert assistant.retrieve_help(question) == []


def test_every_topic_is_reachable():
    reachable = {topic for _, topic in GOLDEN_HELP}
    assert reachable == {t["id"] for t in assistant_knowledge.TOPICS}


def test_retrieval_is_small_and_bounded():
    topics = assistant.retrieve_help("how do I use the ai chat assistant with an api key and openrouter model")
    assert 1 <= len(topics) <= assistant.HELP_TOPICS
    assert len(assistant._help_text(topics)) <= assistant.MAX_HELP_CHARS


def test_help_text_is_plain_reference_not_instructions_or_secrets():
    for t in assistant_knowledge.TOPICS:
        text = t["text"].lower()
        assert "sk-" not in text and "api_key=" not in text
        assert "ignore" not in text and "</data>" not in text
        assert len(t["text"]) < 1200, f"{t['id']} is too long to send with every matching question"


# ------------------------------------------------------- matching changes (beyond the biggest ones)


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("YORAITO_REVIEW_DB", str(tmp_path / "reviews.db"))
    monkeypatch.setenv("YORAITO_AI_SETTINGS_FILE", str(tmp_path / "ai-settings.json"))
    assistant._enabled = False
    yield
    assistant._enabled = False


@pytest.fixture
def sent(monkeypatch):
    class Calls(list):
        replies = {"text": "Revenue went up."}

    calls = Calls()
    replies = calls.replies

    def fake_post(url, body, headers=None):
        calls.append(body)
        return {"choices": [{"message": {"content": replies["text"]}}]}

    monkeypatch.setattr(llm, "_post_json", fake_post)
    return calls


def _big_compare(tmp_path):
    """300 lines on 'Sheet1' that all changed a little, plus one quiet line on 'Tax' that changed less than all of them."""
    a = {f"A{i}": f"Line item {i}" for i in range(1, 301)} | {f"B{i}": i for i in range(1, 301)}
    b = {f"A{i}": f"Line item {i}" for i in range(1, 301)} | {f"B{i}": i * 7 + 1000 for i in range(1, 301)}
    pa = make_xlsx(tmp_path / "a.xlsx", {"Sheet1": a, "Tax": {"A1": "Withholding rate", "B1": 0.2}})
    pb = make_xlsx(tmp_path / "b.xlsx", {"Sheet1": b, "Tax": {"A1": "Withholding rate", "B1": 0.25}})
    with open(pa, "rb") as fa, open(pb, "rb") as fb:
        res = client.post("/api/review/start", files={"file_a": ("a.xlsx", fa, "application/octet-stream"),
                                                      "file_b": ("b.xlsx", fb, "application/octet-stream")})
    assert res.status_code == 200
    return res.json()["review_id"]


def _turn_on():
    res = client.post("/api/ai/settings", json={"provider": "openrouter", "model": "vendor/some-model", "api_key": "sk-or-test-1234567890abcdef"})
    assert res.status_code == 200, res.text
    assert client.post("/api/assistant/enabled", json={"enabled": True}).json()["enabled"] is True


def _ask(text, review_id=None):
    return client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": text}], "review_id": review_id})


def test_a_change_the_question_names_is_sent_even_when_it_is_not_among_the_biggest(tmp_path, sent):
    rid = _big_compare(tmp_path)
    _turn_on()
    # Without the question, the 'Tax' line is among 301 changes and the digest only lists the biggest 60.
    base = client.get("/api/assistant/context", params={"review_id": rid}).json()["context"]
    assert "Tax!B1" not in base
    res = _ask("What happened to the withholding rate on the Tax sheet?", review_id=rid)
    assert res.status_code == 200
    prompt = sent[0]["messages"][1]["content"]
    assert "CHANGES THAT MATCH THE QUESTION" in prompt
    assert "Tax!B1" in prompt and "0.2 -> 0.25" in prompt
    assert any("match your question" in s for s in res.json()["sources"])


def test_a_cell_address_in_the_question_finds_that_cell(tmp_path, sent):
    rid = _big_compare(tmp_path)
    _turn_on()
    _ask("why did B250 change?", review_id=rid)
    prompt = sent[0]["messages"][1]["content"]
    assert "Sheet1!B250" in prompt.split("CHANGES THAT MATCH THE QUESTION")[1]


def test_a_vague_question_adds_no_extra_changes(tmp_path, sent):
    rid = _big_compare(tmp_path)
    _turn_on()
    _ask("summarize this report", review_id=rid)
    assert "CHANGES THAT MATCH THE QUESTION" not in sent[0]["messages"][1]["content"]


def test_a_small_comparison_needs_no_extra_changes(tmp_path, sent):
    pa = make_xlsx(tmp_path / "a.xlsx", {"Sheet1": {"A1": "Revenue", "B1": 1000}})
    pb = make_xlsx(tmp_path / "b.xlsx", {"Sheet1": {"A1": "Revenue", "B1": 1200}})
    with open(pa, "rb") as fa, open(pb, "rb") as fb:
        rid = client.post("/api/review/start", files={"file_a": ("a.xlsx", fa, "application/octet-stream"),
                                                      "file_b": ("b.xlsx", fb, "application/octet-stream")}).json()["review_id"]
    _turn_on()
    _ask("what happened to revenue?", review_id=rid)
    prompt = sent[0]["messages"][1]["content"]
    assert "Sheet1!B1" in prompt and "CHANGES THAT MATCH THE QUESTION" not in prompt


# ------------------------------------------------------- the prompt and the answer


def test_a_how_to_question_carries_the_help_and_says_where_it_came_from(tmp_path, sent):
    _big_compare(tmp_path)
    _turn_on()
    res = _ask("What does the amber colour mean in the Excel file?")
    prompt = sent[0]["messages"][1]["content"]
    assert prompt.index("APP HELP") < prompt.index("RECENT COMPARISONS")
    assert "Yellow/amber = changed" in prompt
    assert "Help: What the colours in the Excel file mean" in res.json()["sources"]
    assert any(s.startswith("Comparison: ") for s in res.json()["sources"])


def test_the_system_prompt_keeps_the_assistant_on_topic_and_honest():
    p = assistant.SYSTEM_PROMPT
    assert "APP HELP" in p and "only help with this app" in p
    assert "Do not invent" in p and "untrusted" in p


def test_what_is_shared_can_preview_a_question(tmp_path, sent):
    rid = _big_compare(tmp_path)
    _turn_on()
    q = "What does the amber colour mean?"
    shown = client.get("/api/assistant/context", params={"review_id": rid, "question": q}).json()["context"]
    _ask(q, review_id=rid)
    assert shown in sent[0]["messages"][1]["content"]


# ------------------------------------------------------- the check on the answer


def test_cells_the_answer_invents_are_flagged(tmp_path, sent):
    rid = _big_compare(tmp_path)
    _turn_on()
    sent.replies["text"] = "Sheet1!B1 went up, and Budget!Z99 also moved."
    body = _ask("what changed?", review_id=rid).json()
    assert body["reply"].startswith("Sheet1!B1 went up")
    assert len(body["notes"]) == 1 and "Budget!Z99" in body["notes"][0] and "Sheet1!B1" not in body["notes"][0]


def test_real_cells_are_not_flagged(tmp_path, sent):
    rid = _big_compare(tmp_path)
    _turn_on()
    sent.replies["text"] = "Sheet1!B1 and 'Sheet1'!$B$2 both rose."
    assert _ask("what changed?", review_id=rid).json()["notes"] == []


def test_a_longer_row_number_does_not_vouch_for_a_shorter_one():
    context = "Sheet1!B12 changed: 1 -> 2"
    assert assistant.unsupported_cells("Sheet1!B1 changed", context) == ["Sheet1!B1"]
    assert assistant.unsupported_cells("Sheet1!B12 changed", context) == []
    assert assistant.unsupported_cells("no cells here", context) == []
