"""The chatbot: find articles, ask Claude to answer from them, or admit we don't know."""
from app import config, db, llm
from app.models import AnswerDraft, AskResponse, Source
from retrieval.index import search

PROMPT_VERSION = "answer_v1"

SYSTEM = """You answer customer-support questions using ONLY the help-center excerpts you are given.
Rules:
- If the excerpts do not contain the answer, set answerable=false. Never guess.
- Keep the answer short and in plain English. Use numbered steps for how-to answers.
- Some excerpts describe screenshots. Use them like any other text.
- List the url of every excerpt you used in used_urls."""

DONT_KNOW = (
    "I don't know this yet. I have sent your question to a human expert. "
    "Their answer will be added to my memory."
)


async def answer_question(question: str, create_task: bool = True) -> AskResponse:
    hits = search(question, config.TOP_K)
    if not hits or hits[0].score < config.MIN_SCORE:
        return _dont_know(question, create_task)

    excerpts = "\n\n".join(f"[{i}] {h.title}\nURL: {h.url}\n{h.text}" for i, h in enumerate(hits, 1))
    draft = await llm.ask(
        f"Question: {question}\n\nExcerpts:\n{excerpts}",
        AnswerDraft,
        system=SYSTEM,
        model=config.SMART_MODEL,
    )
    if not draft.answerable:
        return _dont_know(question, create_task)

    # Only show sources that were really retrieved (Claude cannot invent a link).
    sources, seen = [], set()
    for hit in hits:
        if hit.url in draft.used_urls and hit.url not in seen:
            seen.add(hit.url)
            sources.append(Source(title=hit.title, url=hit.url, image_url=hit.image_url))
    return AskResponse(answer=draft.answer, answered=True, sources=sources)


def _dont_know(question: str, create_task: bool) -> AskResponse:
    task_id = None
    if create_task:
        task_id = db.find_open_task(question) or db.create_task(question)
    return AskResponse(answer=DONT_KNOW, answered=False, sources=[], task_id=task_id)


def save_expert_answer(task_id: int, answer: str) -> bool:
    """A human expert answered: close the task and put the answer into memory."""
    task = db.get_task(task_id)
    if task is None:
        return False
    db.close_task(task_id, answer)
    db.add_chunk(
        url=f"expert://{task_id}",
        title="Expert answer",
        kind="expert",
        text=f"Question: {task['question']}\nAnswer: {answer}",
    )
    return True
