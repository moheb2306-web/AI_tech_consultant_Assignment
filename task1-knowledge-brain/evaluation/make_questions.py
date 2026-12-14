"""Write test questions from the real memory:  python -m evaluation.make_questions 20

Claude reads a random passage (some of them screenshot notes) and writes a customer question that the
passage answers, plus words a correct answer must contain. We keep only words that really appear in the
passage, so the expected answer comes from the help center and not from Claude's imagination.
New questions are added to questions.json. Existing ones are kept.
"""
import asyncio
import json
import random
import sys
from pathlib import Path

from pydantic import BaseModel, Field

from app import config, db, llm

PATH = Path(__file__).with_name("questions.json")


class GeneratedQuestion(BaseModel):
    question: str = Field(description="What a customer would type. Do not mention 'the article' or 'the passage'")
    must_include: list[str] = Field(description="1 to 3 exact words or short phrases copied from the passage that a correct answer needs")


async def main(count: int) -> None:
    db.init()
    rows = [r for r in db.all_chunks() if len(r["text"]) > 250 and r["kind"] in ("text", "image")]
    if not rows:
        print("Memory is empty. Let the first crawl finish first.")
        return
    images = [r for r in rows if r["kind"] == "image"]
    texts = [r for r in rows if r["kind"] == "text"]
    picked = random.sample(images, min(len(images), max(1, count // 5))) + random.sample(texts, min(len(texts), count))
    existing = json.loads(PATH.read_text(encoding="utf-8"))
    known = {q["question"].lower() for q in existing}
    added = 0
    for row in picked[:count]:
        made = await llm.ask(f"Passage from the help center:\n{row['text']}", GeneratedQuestion,
                             system="Write one realistic customer question that this passage answers.",
                             model=config.SMART_MODEL, max_tokens=400)
        words = [w for w in made.must_include if w.lower() in row["text"].lower()]  # keep only real words
        if not words or made.question.lower() in known:
            continue
        existing.append({"question": made.question, "should_answer": True, "must_include": words,
                         "source_url": row["url"], "from_image": row["kind"] == "image"})
        known.add(made.question.lower())
        added += 1
    PATH.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Added {added} questions. Total now {len(existing)}.")


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 20))
