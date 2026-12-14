import asyncio

from src import config, db
from src.feedback import learner, tracker


def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    db.init()


def make_draft(category="how_to", body="Hello Dana, open Settings. Best regards, The Support Team"):
    email_id = db.save_email("a@b.com", "Q", "How?")
    return db.save_draft(email_id, category, "topic", "Re: Q", body, 0.9, [], None, "pending", False, 0, "draft_v1")


def test_compare_outcomes():
    assert tracker.compare("Hello there friend", "Hello  there friend")[0] == "as_is"
    assert tracker.compare("Hello there, open Settings and click Save.", "Hello there, open Settings and then click Save now.")[0] == "edited"
    assert tracker.compare("Hello there", "Completely different text about something else entirely")[0] == "rewritten"


def test_learns_after_enough_edits_and_can_roll_back(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)

    async def fake_ask(prompt, schema, **kwargs):
        return learner.Rules(rules=["Keep replies under 80 words"])

    monkeypatch.setattr(learner.llm, "ask", fake_ask)
    monkeypatch.setattr(config, "LEARN_EVERY", 2)

    first = make_draft()
    second = make_draft()
    asyncio.run(tracker.record_outcome(first, "Hi. Open Settings, then click Save to finish."))
    result = asyncio.run(tracker.record_outcome(second, "Hi. Open Settings, then click Save to finish."))
    assert result["new_lesson_version"] == 1
    assert db.active_lesson("how_to") == (1, ["Keep replies under 80 words"])
    assert db.rollback_lesson("how_to") == 0
    assert db.active_lesson("how_to") == (0, [])
