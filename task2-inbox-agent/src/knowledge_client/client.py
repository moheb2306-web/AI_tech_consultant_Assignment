"""Talks to Task 1 over HTTP. Task 2 never imports Task 1 code."""
import asyncio

import httpx

from src import config


class KnowledgeUnavailable(Exception):
    """The Knowledge Brain could not be reached."""


async def search(query: str, k: int = 4) -> list[dict]:
    """Return matching help-center pieces: [{"title", "url", "text", "score", ...}]."""
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.get(f"{config.KNOWLEDGE_API_URL}/search", params={"q": query, "k": k})
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as error:
            last_error = error
            await asyncio.sleep(2 ** attempt)  # wait 1s, 2s, 4s
    raise KnowledgeUnavailable(str(last_error))
