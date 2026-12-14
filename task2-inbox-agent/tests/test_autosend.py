import asyncio

from src import config, db
from src.feedback import autosend, tracker


def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    db.init()


def send_unchanged(category):
    email_id = db.save_email("a@b.com", "Q", "How?")
    draft_id = db.save_draft(email_id, category, "t", "S", "Same text every time.", 0.95, [], None, "pending", False, 0, "v1")
    asyncio.run(tracker.record_outcome(draft_id, "Same text every time."))


def test_auto_send_after_20_unchanged(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    for _ in range(19):
        send_unchanged("how_to")
    assert not autosend.allowed("how_to", 0.95, None)
    send_unchanged("how_to")
    assert autosend.allowed("how_to", 0.95, None)


def test_one_edit_removes_freedom(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    monkeypatch.setattr(config, "LEARN_EVERY", 99)  # no learning in this test
    for _ in range(20):
        send_unchanged("how_to")
    email_id = db.save_email("a@b.com", "Q", "How?")
    draft_id = db.save_draft(email_id, "how_to", "t", "S", "Same text every time.", 0.95, [], None, "auto_sent", True, 0, "v1")
    asyncio.run(tracker.record_outcome(draft_id, "Totally different answer from the human reviewer."))
    assert not autosend.allowed("how_to", 0.95, None)
    assert db.get_state("how_to")["streak"] == 0


def test_money_topics_never_auto(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    for _ in range(25):
        send_unchanged("refund")
    assert not autosend.allowed("refund", 0.99, None)


def test_low_confidence_or_worry_blocks_auto(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    for _ in range(20):
        send_unchanged("follow_up")
    assert autosend.allowed("follow_up", 0.95, None)
    assert not autosend.allowed("follow_up", 0.5, None)
    assert not autosend.allowed("follow_up", 0.95, "Customer sounds angry")
