from app import config, db
from ingestion.sync import diff_sitemap
from retrieval.index import search


def test_diff_sitemap():
    known = {
        "a": {"lastmod": "1", "status": "done"},
        "b": {"lastmod": "1", "status": "done"},
        "c": {"lastmod": "1", "status": "removed"},
        "e": {"lastmod": "1", "status": "done"},
    }
    live = {"a": "2", "c": "1", "d": "1", "e": "1"}
    added, updated, removed = diff_sitemap(live, known)
    assert sorted(added) == ["c", "d"]   # "c" came back, "d" is new
    assert updated == ["a"]              # only "a" has a newer lastmod
    assert removed == ["b"]              # "b" left the sitemap


def test_removed_page_stops_appearing(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    db.init()
    db.mark_pending("https://h/a", "1")
    db.replace_chunks("https://h/a", "Refunds", [("text", "How refunds work for members", None)])
    assert search("refunds")
    db.remove_page("https://h/a")
    assert search("refunds") == []
