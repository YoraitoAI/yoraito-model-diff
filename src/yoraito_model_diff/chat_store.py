"""Saved assistant chats: one conversation per comparison, kept in the review database on this computer.

A conversation is identified by its comparison's ``review_id`` (or ``"general"`` when there are no comparisons yet),
so two comparisons can never share messages. Only the newest ``KEEP_MESSAGES`` of a conversation are kept. Opening a
conversation reads one page of it, so the cost does not depend on how many comparisons or messages exist.

The text is stored as the user and the AI wrote it, unencrypted, in the same file as the comparisons.
"""

from __future__ import annotations

import json
from datetime import datetime

GENERAL = "general"
KEEP_MESSAGES = 200  # per conversation: the oldest beyond this are removed
PAGE = 50


def ensure_schema(conn) -> None:
    conn.execute("CREATE SEQUENCE IF NOT EXISTS chat_message_seq START 1")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS chat_messages (
            id BIGINT PRIMARY KEY DEFAULT nextval('chat_message_seq'),
            thread VARCHAR NOT NULL,
            role VARCHAR NOT NULL,
            content VARCHAR NOT NULL,
            sources VARCHAR,
            notes VARCHAR,
            created_at TIMESTAMP NOT NULL
        )
    """)


def _row(r) -> dict:
    return {"id": int(r[0]), "role": r[1], "content": r[2],
            "sources": json.loads(r[3]) if r[3] else [], "notes": json.loads(r[4]) if r[4] else [],
            "created_at": str(r[5])}


def add_exchange(conn, thread: str, question: str, reply: str, sources: list[str], notes: list[str]) -> list[dict]:
    """Save a question and its answer together (a failed answer leaves no half-conversation). Returns both rows."""
    now = datetime.now()
    out = []
    for role, content, src, nts in (("user", question, None, None), ("assistant", reply, sources, notes)):
        row = conn.execute(
            "INSERT INTO chat_messages (thread, role, content, sources, notes, created_at) VALUES (?, ?, ?, ?, ?, ?) "
            "RETURNING id, role, content, sources, notes, created_at",
            [thread, role, content, json.dumps(src) if src else None, json.dumps(nts) if nts else None, now]).fetchone()
        out.append(_row(row))
    conn.execute(
        "DELETE FROM chat_messages WHERE thread = ? AND id NOT IN "
        "(SELECT id FROM chat_messages WHERE thread = ? ORDER BY id DESC LIMIT ?)", [thread, thread, KEEP_MESSAGES])
    return out


def page(conn, thread: str, before: int | None = None, limit: int = PAGE) -> dict:
    """The newest ``limit`` messages of a conversation (older ones when ``before`` is a message id), oldest first."""
    limit = max(1, min(int(limit), 200))
    rows = conn.execute(
        "SELECT id, role, content, sources, notes, created_at FROM chat_messages "
        "WHERE thread = ? AND (? IS NULL OR id < ?) ORDER BY id DESC LIMIT ?",
        [thread, before, before, limit + 1]).fetchall()
    more = len(rows) > limit
    return {"messages": [_row(r) for r in reversed(rows[:limit])], "has_more": more}


def recent_turns(conn, thread: str, limit: int) -> list[dict]:
    """The last ``limit`` messages as ``{role, content}``, oldest first: what the AI is shown of the conversation."""
    rows = conn.execute("SELECT role, content FROM chat_messages WHERE thread = ? ORDER BY id DESC LIMIT ?",
                        [thread, limit]).fetchall()
    return [{"role": r[0], "content": r[1]} for r in reversed(rows)]


def clear(conn, thread: str) -> None:
    conn.execute("DELETE FROM chat_messages WHERE thread = ?", [thread])


def counts(conn, threads: list[str]) -> dict[str, tuple[int, str | None]]:
    """``{thread: (message count, time of the last message)}`` for the given conversations."""
    if not threads:
        return {}
    marks = ", ".join("?" for _ in threads)
    rows = conn.execute(f"SELECT thread, count(*), max(created_at) FROM chat_messages WHERE thread IN ({marks}) "
                        "GROUP BY thread", threads).fetchall()
    return {r[0]: (int(r[1]), str(r[2])) for r in rows}
