"""One group of tests per agent in Task 1. Claude is faked, so these run offline.

Agents: answerer (app/chat.py), image_reader (multimodal/describe.py), ingestion (ingestion/sync.py)
"""
import asyncio
from types import SimpleNamespace

from app import chat, config, db, llm
from app.models import AnswerDraft, ImageNote
from fakes import FakeLLM
from ingestion import sync
from multimodal import describe


def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    db.init()


# ---------- answerer ----------
def test_answerer_sends_question_and_excerpts_with_strong_model(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    db.replace_chunks("https://h/a", "Add a gateway", [("text", "Open Settings then Payments and click Add Gateway.", None)])
    fake = FakeLLM({"AnswerDraft": AnswerDraft(answerable=True, answer="ok", used_urls=["https://h/a"])})
    monkeypatch.setattr(llm, "ask", fake)
    asyncio.run(chat.answer_question("How do I add a gateway?"))
    call = fake.calls[0]
    assert "How do I add a gateway?" in call["prompt"] and "Add Gateway" in call["prompt"]
    assert call["model"] == config.SMART_MODEL
    assert "ONLY" in call["system"]  # must answer only from the excerpts


def test_answerer_says_unknown_when_claude_says_not_answerable(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    db.replace_chunks("https://h/a", "Add a gateway", [("text", "Open Settings then Payments and click Add Gateway.", None)])
    fake = FakeLLM({"AnswerDraft": AnswerDraft(answerable=False, answer="", used_urls=[])})
    monkeypatch.setattr(llm, "ask", fake)
    response = asyncio.run(chat.answer_question("How do I add a gateway?"))
    assert response.answered is False and response.task_id is not None


def test_answerer_does_not_call_claude_when_nothing_matches(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    fake = FakeLLM({})
    monkeypatch.setattr(llm, "ask", fake)
    response = asyncio.run(chat.answer_question("Who won the world cup?"))
    assert response.answered is False and fake.calls == []  # saves money


def test_answerer_reuses_open_task_for_same_question(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    first = asyncio.run(chat.answer_question("Unknown thing?")).task_id
    second = asyncio.run(chat.answer_question("unknown thing?")).task_id
    assert first == second


# ---------- image reader ----------
class FakeFetcher:
    def __init__(self, response):
        self.response, self.requests = response, []

    async def get(self, url):
        self.requests.append(url)
        return self.response


def png(status=200, content_type="image/png"):
    return SimpleNamespace(status_code=status, headers={"content-type": content_type}, content=b"\x89PNG-bytes")


def test_image_reader_describes_with_cheap_model_and_caches(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    fake = FakeLLM({"ImageNote": ImageNote(description="The Payments screen", visible_text="Add Gateway")})
    monkeypatch.setattr(llm, "ask", fake)
    fetcher = FakeFetcher(png())
    text = asyncio.run(describe.describe_image(fetcher, "https://h/i.png", "https://h/a", "Gateway", "alt"))
    assert "Payments screen" in text and "Add Gateway" in text
    assert fake.calls[0]["model"] == config.FAST_MODEL
    assert fake.calls[0]["image"] == (b"\x89PNG-bytes", "image/png")
    again = asyncio.run(describe.describe_image(fetcher, "https://h/i.png", "https://h/a", "Gateway", "alt"))
    assert again == text and fake.count("ImageNote") == 1 and len(fetcher.requests) == 1  # cached


def test_image_reader_skips_non_images_and_broken_links(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    fake = FakeLLM({"ImageNote": ImageNote(description="x", visible_text="y")})
    monkeypatch.setattr(llm, "ask", fake)
    assert asyncio.run(describe.describe_image(FakeFetcher(png(content_type="text/html")), "u1", "a", "t", "")) is None
    assert asyncio.run(describe.describe_image(FakeFetcher(png(status=404)), "u2", "a", "t", "")) is None
    assert asyncio.run(describe.describe_image(FakeFetcher(None), "u3", "a", "t", "")) is None
    assert fake.calls == []


# ---------- ingestion ----------
HTML = '<div class="article-body"><h1>Refunds</h1><p>Refunds take 5 days.</p><img src="/s.png"></div>'


def page(status=200, text=HTML):
    return SimpleNamespace(status_code=status, text=text, headers={}, content=b"")


def test_ingestion_stores_text_and_screenshot_notes_then_skips_unchanged(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)

    async def fake_describe(fetcher, image_url, article_url, title, alt):
        return "A screenshot of the refund form"

    monkeypatch.setattr(sync, "describe_image", fake_describe)
    url = "https://h/refunds"
    db.mark_pending(url, "1")
    assert asyncio.run(sync._process_page(FakeFetcher(page()), url)) == "updated"
    kinds = sorted(row["kind"] for row in db.all_chunks())
    assert kinds == ["image", "text"]
    assert db.known_pages()[url]["status"] == "done"

    db.mark_pending(url, "2")  # sitemap says it changed, but the content is the same
    assert asyncio.run(sync._process_page(FakeFetcher(page()), url)) == "unchanged"


def test_ingestion_removes_deleted_page_and_marks_failures(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    url = "https://h/gone"
    db.mark_pending(url, "1")
    db.replace_chunks(url, "Gone", [("text", "old text", None)])
    assert asyncio.run(sync._process_page(FakeFetcher(page(status=404)), url)) == "removed"
    assert db.all_chunks() == []

    db.mark_pending(url, "2")
    assert asyncio.run(sync._process_page(FakeFetcher(page(status=500)), url)) == "failed"
    assert db.known_pages()[url]["status"] == "failed"
    assert url in db.pending_urls()  # will be tried again next time


def test_ingestion_refuses_a_sitemap_that_lost_most_pages(tmp_path, monkeypatch):
    fresh_db(tmp_path, monkeypatch)
    for i in range(30):
        db.mark_pending(f"https://h/{i}", "1")
        db.set_status(f"https://h/{i}", "done")

    async def fake_sitemap(fetcher, url):
        return {"https://h/0": "1"}  # 29 of 30 pages vanished

    class Dummy:
        async def close(self):
            pass

    monkeypatch.setattr(sync, "load_sitemap", fake_sitemap)
    monkeypatch.setattr(sync, "PoliteFetcher", Dummy)
    try:
        asyncio.run(sync.sync_once())
        raised = False
    except RuntimeError:
        raised = True
    assert raised
    assert db.known_pages()["https://h/5"]["status"] == "done"  # nothing was deleted
