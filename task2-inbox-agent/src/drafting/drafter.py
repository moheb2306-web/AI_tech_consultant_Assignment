"""Step 3: write the reply in the company voice, using facts + what we learned from humans."""
from pydantic import BaseModel, Field

from src import config, db, llm
from src.drafting.prompts import PROMPT_VERSION, SYSTEM
from src.email.schemas import Classification, IncomingEmail


class Draft(BaseModel):
    subject: str
    body: str
    confidence: float = Field(ge=0, le=1)
    sources_used: list[str]
    needs_human_reason: str | None = Field(description="Why a human must check this. Null if nothing worries you")


async def write_draft(email: IncomingEmail, classification: Classification,
                      facts: list[dict], facts_available: bool) -> tuple[Draft, int]:
    """Return the draft and the version of the lessons used to write it."""
    lesson_version, rules = db.active_lesson(classification.category)
    examples = db.recent_edits(classification.category, limit=3)

    parts = [f"Customer email\nFrom: {email.sender}\nSubject: {email.subject}\n\n{email.body[:4000]}"]
    parts.append(f"Category: {classification.category}. Topic: {classification.topic}.")
    if not facts_available:
        parts.append("The knowledge base is DOWN. You have no facts. Do not answer product questions.")
    elif facts:
        parts.append("Facts from the help center:\n" + "\n\n".join(f"- {f['title']} ({f['url']})\n{f['text']}" for f in facts))
    elif classification.needs_knowledge:
        parts.append("The knowledge base returned nothing for this question.")
    if rules:
        parts.append("Rules learned from earlier human edits (follow them):\n" + "\n".join(f"- {r}" for r in rules))
    if examples:
        shown = "\n\n".join(f"OUR DRAFT:\n{e['body']}\nHUMAN SENT:\n{e['final_text']}" for e in examples)
        parts.append("Examples of how humans corrected our drafts before:\n" + shown)

    draft = await llm.ask("\n\n".join(parts), Draft, system=SYSTEM, model=config.SMART_MODEL, max_tokens=1200)
    return draft, lesson_version
