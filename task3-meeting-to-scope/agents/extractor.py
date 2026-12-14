"""Agent 1 - Extractor. One job: read the transcript and list what the client really asked for.

Long transcripts are cut into pieces. Each piece is read on its own (cheap model, in parallel),
then the lists are joined. The Scoper removes duplicates.
"""
import asyncio

from app import config, llm
from app.models import Extraction

PROMPT_VERSION = "extract_v1"

SYSTEM = """You are a senior software consultant reading part of a client meeting transcript.
List everything the client wants built, changed or fixed.
- Write each requirement as one exact sentence. Do not invent details the client did not say.
- If a wish is loose (for example "make search better"), set vague=true and add a question you would ask.
- status: "wanted" for things to do now, "deferred" for "later / maybe / not now", "dropped" if the client no longer wants it.
- Add the short quote that proves each requirement.
- Also write open_questions: what is missing (budget, deadline, who uses it, existing tools, who decides)."""


def chunk_transcript(text: str, max_chars: int = config.CHUNK_CHARS, overlap_lines: int = config.OVERLAP_LINES) -> list[str]:
    """Cut at line breaks (speaker turns). Each piece repeats a few lines of the previous piece."""
    lines = text.splitlines()
    chunks: list[list[str]] = []
    current: list[str] = []
    size = 0
    for line in lines:
        if current and size + len(line) > max_chars:
            chunks.append(current)
            current = current[-overlap_lines:] if overlap_lines else []
            size = sum(len(x) for x in current)
        current.append(line)
        size += len(line)
    if current:
        chunks.append(current)
    return ["\n".join(c) for c in chunks]


async def extract_one(piece: str) -> Extraction:
    return await llm.ask(f"Transcript:\n{piece}", Extraction, system=SYSTEM, model=config.FAST_MODEL)


async def extract(transcript: str) -> Extraction:
    pieces = chunk_transcript(transcript)
    results = await asyncio.gather(*[extract_one(p) for p in pieces])
    return Extraction(
        requirements=[r for e in results for r in e.requirements],
        open_questions=list(dict.fromkeys(q for e in results for q in e.open_questions)),  # no repeats
    )
