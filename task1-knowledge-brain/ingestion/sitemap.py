"""Read the sitemap: which pages exist and when each one last changed."""
import xml.etree.ElementTree as ET


def _name(element: ET.Element) -> str:
    return element.tag.split("}")[-1]  # drop the XML namespace


def parse_sitemap(xml_text: str) -> tuple[dict[str, str | None], list[str]]:
    """Return ({page_url: lastmod}, [child sitemap urls])."""
    root = ET.fromstring(xml_text)
    is_index = _name(root) == "sitemapindex"
    pages: dict[str, str | None] = {}
    children: list[str] = []
    for entry in root:
        loc = lastmod = None
        for field in entry:
            if _name(field) == "loc":
                loc = (field.text or "").strip()
            elif _name(field) == "lastmod":
                lastmod = (field.text or "").strip()
        if not loc:
            continue
        if is_index:
            children.append(loc)
        else:
            pages[loc] = lastmod
    return pages, children


async def load_sitemap(fetcher, url: str, depth: int = 0) -> dict[str, str | None]:
    """Download the sitemap (and any child sitemaps). Raises if it cannot be read."""
    response = await fetcher.get(url)
    if response is None or response.status_code != 200:
        raise RuntimeError(f"Could not read the sitemap: {url}")
    pages, children = parse_sitemap(response.text)
    if depth < 3:
        for child in children:
            pages.update(await load_sitemap(fetcher, child, depth + 1))
    return pages
