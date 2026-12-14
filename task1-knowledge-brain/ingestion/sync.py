"""The daily job: compare the sitemap with memory and update only what changed.

Steps:
1. Read the sitemap.
2. Work out which pages are new, updated or removed.
3. Removed pages are forgotten right away. New and updated pages are marked 'pending'.
4. Read the pending pages in small batches. Every finished page is saved at once,
   so if the program stops halfway, the next run continues where it stopped.
"""
import asyncio
import logging

from app import config, db
from ingestion.crawler import PoliteFetcher
from ingestion.parser import hash_article, parse_article
from ingestion.sitemap import load_sitemap
from multimodal.describe import describe_image
from retrieval.chunker import chunk_text

log = logging.getLogger("sync")
_lock = asyncio.Lock()


def is_running() -> bool:
    return _lock.locked()


def diff_sitemap(live: dict[str, str | None], known) -> tuple[list[str], list[str], list[str]]:
    """Compare the sitemap (`live`) with what we know. Returns (added, updated, removed)."""
    added, updated = [], []
    for url, lastmod in live.items():
        old = known.get(url)
        if old is None or old["status"] == "removed":
            added.append(url)
        elif lastmod is None or lastmod != old["lastmod"]:
            # No lastmod in the sitemap means we cannot tell, so we look again.
            # The content hash stops us from redoing work if nothing changed.
            updated.append(url)
    removed = [url for url, row in known.items() if url not in live and row["status"] != "removed"]
    return added, updated, removed


async def sync_once() -> dict:
    async with _lock:
        fetcher = PoliteFetcher()
        try:
            live = await load_sitemap(fetcher, config.SITEMAP_URL)
            live = {u: m for u, m in live.items() if config.URL_MUST_CONTAIN in u}
            known = db.known_pages()
            if not live:
                raise RuntimeError("Sitemap has no pages. Refusing to continue.")
            added, updated, removed = diff_sitemap(live, known)

            # Safety: a broken sitemap must not wipe the memory.
            if len(known) > 20 and len(removed) > len(known) / 2:
                raise RuntimeError(f"{len(removed)} of {len(known)} pages vanished. Refusing to delete.")

            for url in removed:
                db.remove_page(url)
            for url in added + updated:
                db.mark_pending(url, live[url])

            results = await _process_pending(fetcher)
            summary = {"added": len(added), "updated": len(updated), "removed": len(removed), **results}
            log.info("Sync finished: %s", summary)
            return summary
        finally:
            await fetcher.close()


async def _process_pending(fetcher: PoliteFetcher) -> dict:
    urls = db.pending_urls()
    results: dict[str, int] = {}
    for start in range(0, len(urls), config.BATCH_SIZE):
        batch = urls[start:start + config.BATCH_SIZE]
        outcomes = await asyncio.gather(*[_process_page(fetcher, url) for url in batch])
        for outcome in outcomes:
            results[outcome] = results.get(outcome, 0) + 1
        log.info("Processed %d of %d pages", min(start + config.BATCH_SIZE, len(urls)), len(urls))
    return results


async def _process_page(fetcher: PoliteFetcher, url: str) -> str:
    try:
        response = await fetcher.get(url)
        if response is None or response.status_code >= 400 and response.status_code not in (404, 410):
            db.set_status(url, "failed")  # tried again next time
            return "failed"
        if response.status_code in (404, 410):
            db.remove_page(url)
            return "removed"

        article = parse_article(response.text, url)
        content_hash = hash_article(article)
        if content_hash == db.known_pages()[url]["content_hash"]:
            db.set_status(url, "done")  # the page was touched but its content is the same
            return "unchanged"

        text = f"Path: {article.path}\n{article.text}" if article.path else article.text
        chunks = [("text", piece, None) for piece in chunk_text(text)]
        for image_url, alt in article.images[:config.MAX_IMAGES_PER_ARTICLE]:
            description = await describe_image(fetcher, image_url, url, article.title, alt)
            if description:
                chunks.append(("image", f'Screenshot in "{article.title}": {description}', image_url))

        db.replace_chunks(url, article.title, chunks)
        db.mark_done(url, article.title, content_hash)
        return "updated"
    except Exception:  # one bad page must not stop the whole crawl
        log.exception("Failed on %s", url)
        db.set_status(url, "failed")
        return "failed"


async def daily_loop() -> None:
    while True:
        try:
            await sync_once()
        except Exception:
            log.exception("Daily sync failed")
        await asyncio.sleep(24 * 60 * 60)
