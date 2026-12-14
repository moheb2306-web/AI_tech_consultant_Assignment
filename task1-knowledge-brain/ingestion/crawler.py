"""A polite web fetcher: slow, limited, and patient when the server complains."""
import asyncio

import httpx

from app import config


class PoliteFetcher:
    def __init__(self) -> None:
        self.client = httpx.AsyncClient(
            headers={"User-Agent": config.USER_AGENT}, timeout=30, follow_redirects=True
        )
        # Never more than a few requests at the same time.
        self.slots = asyncio.Semaphore(config.CRAWL_CONCURRENCY)

    async def get(self, url: str) -> httpx.Response | None:
        """Fetch one URL. Returns None if every retry failed."""
        async with self.slots:
            for attempt in range(config.MAX_RETRIES):
                await asyncio.sleep(config.CRAWL_DELAY_SECONDS)  # be gentle: pause before every request
                try:
                    response = await self.client.get(url)
                except httpx.HTTPError:
                    await asyncio.sleep(2 ** attempt * 2)  # network trouble: wait 2s, 4s, 8s
                    continue
                if response.status_code == 429 or response.status_code >= 500:
                    await asyncio.sleep(_wait_time(response, attempt))  # server is busy: back off
                    continue
                return response
        return None

    async def close(self) -> None:
        await self.client.aclose()


def _wait_time(response: httpx.Response, attempt: int) -> float:
    try:
        return min(float(response.headers["Retry-After"]), 120)
    except (KeyError, ValueError):
        return 2 ** attempt * 5
