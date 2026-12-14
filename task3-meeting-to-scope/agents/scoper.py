"""Agent 2 - Scoper. One job: turn requirements into a clean scope of work.

For a follow-up meeting it starts from the scope the client already approved and keeps the same ids,
so the diff can show exactly what changed.
"""
from app import config, llm
from app.models import Extraction, ScopeOfWork

PROMPT_VERSION = "scope_v1"

SYSTEM = """You write the scope of work for a software project.
- One item per deliverable. Merge duplicates. Titles are short. Descriptions say exactly what will be built.
- acceptance says how the client can check that the item is done.
- "deferred" requirements go to out_of_scope, not to items.
- Never invent work the client did not ask for. If something is unclear, put it in assumptions.
- ids are S1, S2, S3 ...

If a PREVIOUS SCOPE is given, this is a follow-up meeting:
- Start from the previous scope. Keep the same id for every item that is still the same or only changed.
- Copy the title, description and acceptance of unchanged items WORD FOR WORD.
- New work gets new ids that continue the numbering.
- If the client dropped an item, keep it in the list with in_scope=false."""


async def build_scope(extraction: Extraction, previous: ScopeOfWork | None) -> ScopeOfWork:
    lines = [f"- [{r.status}] {r.text} (quote: \"{r.quote}\")" for r in extraction.requirements]
    prompt = "REQUIREMENTS FROM THE MEETING:\n" + "\n".join(lines)
    if previous:
        prompt += "\n\nPREVIOUS SCOPE:\n" + previous.model_dump_json(indent=1)
    scope = await llm.ask(prompt, ScopeOfWork, system=SYSTEM, model=config.SMART_MODEL, max_tokens=4000)
    return _fix_ids(scope)


def _fix_ids(scope: ScopeOfWork) -> ScopeOfWork:
    """Claude must not reuse an id. If it did, give the later item a fresh one."""
    seen: set[str] = set()
    for item in scope.items:
        if item.id in seen:
            number = len(scope.items) + 1
            while f"S{number}" in seen:
                number += 1
            item.id = f"S{number}"
        seen.add(item.id)
    return scope
