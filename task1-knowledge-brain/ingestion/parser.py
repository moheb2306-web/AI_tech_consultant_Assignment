"""Turn one help-center HTML page into title, text and images."""
import hashlib
from dataclasses import dataclass
from urllib.parse import urljoin

from bs4 import BeautifulSoup

BODY_SELECTORS = ["#article-body", ".article-body", "article", "main", "body"]
NOISE_TAGS = ["script", "style", "nav", "footer", "header", "form", "noscript"]
SKIP_WORDS = ("icon", "logo", "emoji", "avatar", "sprite", "spacer")


@dataclass
class Article:
    title: str
    path: str                      # "Category > Folder" if the page shows a breadcrumb
    text: str
    images: list[tuple[str, str]]  # (image url, alt text)


def parse_article(html: str, page_url: str) -> Article:
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1") or soup.find("h2") or soup.title
    title = heading.get_text(" ", strip=True) if heading else page_url
    path = " > ".join(a.get_text(strip=True) for a in soup.select(".breadcrumb a"))

    body = next((node for sel in BODY_SELECTORS if (node := soup.select_one(sel))), soup)
    for tag in body(NOISE_TAGS):
        tag.decompose()

    images: list[tuple[str, str]] = []
    for img in body.find_all("img"):
        src = img.get("src") or img.get("data-src")
        if not src or _is_decoration(img, src):
            continue
        url = urljoin(page_url, src)
        if url not in [existing for existing, _ in images]:
            images.append((url, img.get("alt", "")))  # type: ignore

    return Article(title=title, path=path, text=body.get_text("\n", strip=True), images=images)


def _is_decoration(img, src: str) -> bool:
    lowered = src.lower().split("?")[0]
    if src.startswith("data:") or lowered.endswith(".svg"):
        return True
    if any(word in lowered for word in SKIP_WORDS):
        return True
    width = str(img.get("width", ""))
    return width.isdigit() and int(width) < 50


def hash_article(article: Article) -> str:
    """Same text + same images = same hash. Used to skip work when nothing really changed."""
    raw = article.text + "".join(url for url, _ in article.images)
    return hashlib.sha256(raw.encode()).hexdigest()
