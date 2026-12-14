"""Understand screenshots: ask Claude what an image shows, and remember the answer."""
from app import config, db, llm
from app.models import ImageNote
from ingestion.crawler import PoliteFetcher

IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}
MAX_IMAGE_BYTES = 5_000_000  # Claude's image limit
PROMPT_VERSION = "image_v1"

PROMPT = """This image is from the help-center article "{title}" (alt text: "{alt}").
Describe what the screenshot shows so that someone could answer a question from your description.
Name the screen, the menu items, buttons, field names and any values you can read."""


async def describe_image(fetcher: PoliteFetcher, image_url: str, article_url: str,
                         article_title: str, alt: str) -> str | None:
    """Return a text description of the image, or None if we cannot use it."""
    cached = db.get_image_description(image_url)  # the same image is never paid for twice
    if cached:
        return cached

    response = await fetcher.get(image_url)
    if response is None or response.status_code != 200:
        return None
    media_type = response.headers.get("content-type", "").split(";")[0].strip()
    if media_type not in IMAGE_TYPES or len(response.content) > MAX_IMAGE_BYTES:
        return None

    # A cheap model is enough to read a screenshot.
    # 🔴 YOUR WORK: compare FAST_MODEL and SMART_MODEL on 20 screenshots and keep numbers for EVALS.md.
    note = await llm.ask(
        PROMPT.format(title=article_title, alt=alt),
        ImageNote,
        model=config.FAST_MODEL,
        image=(response.content, media_type),
        max_tokens=500,
    )
    description = f"{note.description} Text in image: {note.visible_text}"
    db.save_image(image_url, article_url, description)
    return description
