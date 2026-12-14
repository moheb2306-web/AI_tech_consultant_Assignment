import asyncio
import json

from app import config, db, llm
from evaluation import make_questions
from evaluation.make_questions import GeneratedQuestion
from fakes import FakeLLM

LONG = "To add a payment gateway open Settings, choose Payments and click Add Gateway. " * 5


def test_generated_questions_keep_only_words_found_in_the_passage(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setattr(make_questions, "PATH", tmp_path / "questions.json")
    (tmp_path / "questions.json").write_text("[]", encoding="utf-8")
    db.init()
    db.replace_chunks("https://h/gateway", "Gateway", [("text", LONG, None)])
    fake = FakeLLM({"GeneratedQuestion": GeneratedQuestion(question="How do I add a gateway?", must_include=["Add Gateway", "invented words"])})
    monkeypatch.setattr(llm, "ask", fake)
    asyncio.run(make_questions.main(1))
    saved = json.loads((tmp_path / "questions.json").read_text(encoding="utf-8"))
    assert saved[0]["must_include"] == ["Add Gateway"]          # the invented phrase is dropped
    assert saved[0]["source_url"] == "https://h/gateway" and saved[0]["should_answer"] is True
