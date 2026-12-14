"""One small wrapper around Claude. Every call goes through here so we can count cost."""
from typing import TypeVar

from anthropic import AsyncAnthropic
from pydantic import BaseModel

from src import config

T = TypeVar("T", bound=BaseModel)

usage = {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
_client: AsyncAnthropic | None = None


def _get_client() -> AsyncAnthropic:
    global _client
    if _client is None:
        _client = AsyncAnthropic(max_retries=3)
    return _client


async def ask(prompt: str, schema: type[T], system: str = "", model: str | None = None,
              max_tokens: int = 1500) -> T:
    """Ask Claude and get back a checked object (Claude must answer through a tool using `schema`)."""
    model = model or config.SMART_MODEL
    kwargs: dict = {"system": system} if system else {}
    response = await _get_client().messages.create(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": prompt}],
        tools=[{
            "name": "reply",
            "description": "Send your reply in exactly this format.",
            "input_schema": schema.model_json_schema(),
        }],
        tool_choice={"type": "tool", "name": "reply"},
        **kwargs,
    )
    price_in, price_out = config.PRICES.get(model, (0.0, 0.0))
    usage["input_tokens"] += response.usage.input_tokens
    usage["output_tokens"] += response.usage.output_tokens
    usage["cost_usd"] += (response.usage.input_tokens * price_in + response.usage.output_tokens * price_out) / 1_000_000
    block = next(b for b in response.content if b.type == "tool_use")
    return schema.model_validate(block.input)
