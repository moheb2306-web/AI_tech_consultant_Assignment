"""Learns from human edits. After a few edits, Claude writes down rules about tone and wording.

Rules are stored in versions. Each draft remembers which version wrote it, so we can
measure if a version helped (see GET /stats) and roll it back if it did not.
"""
from pydantic import BaseModel, Field

from src import config, db, llm

PROMPT_VERSION = "learn_v1"

SYSTEM = """You improve the reply-writing rules of a support team.
You see pairs of OUR DRAFT and what the HUMAN actually sent. Find patterns in what the human changed.
Output the complete updated list of rules: keep the current rules that still make sense, add new ones, merge duplicates.
Rules are only about tone, structure, length and wording. Never write product facts, prices or policies as rules.
Maximum 8 short rules."""


class Rules(BaseModel):
    rules: list[str] = Field(max_length=8)


async def maybe_learn(category: str) -> int | None:
    """Learn once enough new edits have piled up. Returns the new version number, or None."""
    edits = db.unlearned_edits(category)
    if len(edits) < config.LEARN_EVERY:
        return None
    _, current = db.active_lesson(category)
    pairs = "\n\n".join(f"OUR DRAFT:\n{e['body']}\nHUMAN SENT:\n{e['final_text']}" for e in edits)
    prompt = "Current rules:\n" + ("\n".join(f"- {r}" for r in current) or "(none)") + f"\n\n{pairs}"
    result = await llm.ask(prompt, Rules, system=SYSTEM, model=config.SMART_MODEL)
    version = db.save_lesson(category, result.rules)
    db.mark_learned([e["id"] for e in edits])
    return version
