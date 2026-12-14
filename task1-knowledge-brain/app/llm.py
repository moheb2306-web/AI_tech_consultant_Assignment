"""One small wrapper around Claude. Every call goes through here so we can count cost."""
import base64
from typing import TypeVar

from anthropic import AsyncAnthropic
from pydantic import BaseModel

from app import config

T = TypeVar("T", bound=BaseModel)

# Running totals since the server started. The evals read these.
usage = {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
_client: AsyncAnthropic | None = None


def _get_client() -> AsyncAnthropic:
    global _client
    if _client is None:
        _client = AsyncAnthropic(max_retries=3)  # the SDK retries rate limits and 5xx errors
    return _client


def _track(model: str, response) -> None:
    price_in, price_out = config.PRICES.get(model, (0.0, 0.0))
    usage["input_tokens"] += response.usage.input_tokens
    usage["output_tokens"] += response.usage.output_tokens
    usage["cost_usd"] += (
        response.usage.input_tokens * price_in + response.usage.output_tokens * price_out
    ) / 1_000_000


async def ask(
    prompt: str,
    schema: type[T],
    system: str = "",
    model: str | None = None,
    image: tuple[bytes, str] | None = None,
    max_tokens: int = 1500,
) -> T:
    """Ask Claude and get back a checked object.

    Claude is forced to answer through a tool whose input is `schema`, so the reply
    always matches the schema (structured output).
    `image` is (raw bytes, media type) for screenshots.
    """
    model = model or config.SMART_MODEL
    content: list[dict] = []
    if image:
        data, media_type = image
        content.append({
            "type": "image",
            "source": {"type": "base64", "media_type": media_type, "data": base64.b64encode(data).decode()},
        })
    content.append({"type": "text", "text": prompt})

    kwargs: dict = {}
    if system:
        kwargs["system"] = system
    response = await _get_client().messages.create(
        model=model,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": content}],
        tools=[{
            "name": "reply",
            "description": "Send your reply in exactly this format.",
            "input_schema": schema.model_json_schema(),
        }],
        tool_choice={"type": "tool", "name": "reply"},
        **kwargs,
    )
    _track(model, response)
    block = next(b for b in response.content if b.type == "tool_use")
    return schema.model_validate(block.input)
