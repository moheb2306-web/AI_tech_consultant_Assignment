"""Agent 3 - Product checker. One job: find out if the product can already do an item with a setting.

A setting costs the client far less than custom code. We ask the Knowledge Brain (Task 1),
and only trust "setting" if Claude points to a page the Brain really returned.
"""
import asyncio

from app import config, llm
from app.knowledge_client import KnowledgeUnavailable, search
from app.models import ScopeItem, ScopeOfWork, SettingCheck

PROMPT_VERSION = "check_v1"

SYSTEM = """You decide if a software product can already do something with its built-in features or settings.
You get a client request and help-center excerpts.
- Answer "setting" ONLY if an excerpt clearly shows the product can do it without custom code,
  and give that excerpt's URL in setting_source.
- Otherwise answer "custom_code". When unsure, answer "custom_code"."""


async def check_item(item: ScopeItem) -> None:
    try:
        hits = await search(f"{item.title}. {item.description}")
    except KnowledgeUnavailable:
        item.solution, item.solution_note = "unknown", "Knowledge Brain was not reachable. Check by hand."
        return
    if not hits:
        item.solution, item.solution_note = "custom_code", "No matching help-center article."
        return

    excerpts = "\n\n".join(f"URL: {h['url']}\n{h['title']}\n{h['text']}" for h in hits)
    prompt = f"Client request: {item.title}. {item.description}\n\nExcerpts:\n{excerpts}"
    result = await llm.ask(prompt, SettingCheck, system=SYSTEM, model=config.FAST_MODEL, max_tokens=500)

    valid_urls = {h["url"] for h in hits}
    if result.solution == "setting" and result.setting_source in valid_urls:
        item.solution, item.setting_source = "setting", result.setting_source
    else:  # Claude said "setting" without a real source: do not trust it
        item.solution = "custom_code"
    item.solution_note = result.note


async def check_items(scope: ScopeOfWork) -> ScopeOfWork:
    await asyncio.gather(*[check_item(i) for i in scope.items if i.in_scope])
    return scope
