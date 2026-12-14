import asyncio

from app import chat, config, db, llm
from app.models import AnswerDraft


def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    db.init()


def test_unknown_question_creates_expert_task(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    response = asyncio.run(chat.answer_question("What is the weather in Paris?"))
    assert response.answered is False
    assert response.sources == []
    assert response.task_id is not None


def test_answer_has_sources(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    url = "https://h/gateway"
    db.replace_chunks(url, "Add a gateway", [("text", "Open Settings then Payments and click Add Gateway.", None)])

    async def fake_ask(prompt, schema, **kwargs):
        return AnswerDraft(answerable=True, answer="Open Settings > Payments.", used_urls=[url, "https://made-up"])

    monkeypatch.setattr(llm, "ask", fake_ask)
    response = asyncio.run(chat.answer_question("How do I add a payment gateway?"))
    assert response.answered is True
    assert [s.url for s in response.sources] == [url]  # the invented link is dropped


def test_expert_answer_flows_back_into_memory(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    task_id = asyncio.run(chat.answer_question("Do you offer refunds after 30 days?")).task_id
    assert chat.save_expert_answer(task_id, "Refunds are possible within 14 days only.")

    from retrieval.index import search
    hits = search("refunds within days")
    assert hits and hits[0].kind == "expert"
