"""Knowledge tests. Run from the task folder:  python -m evaluation.run_evals

Each test in questions.json says:
  - should_answer: true if the help center has the answer, false if the Brain must say "I don't know"
  - must_include:  words that a correct answer has to contain
  - source_url:    (optional) the article the question was written from. Reported as "source_correct".

Need more questions? Run:  python -m evaluation.make_questions 20
Results are saved to evaluation/results.json (python make_docs.py reads them).
"""
import asyncio
import json
import time
from pathlib import Path

from app import chat, config, db, llm

HERE = Path(__file__).parent


def save(result: dict) -> None:
    (HERE / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


async def main() -> None:
    db.init()
    models = {"fast": config.FAST_MODEL, "smart": config.SMART_MODEL}
    if db.page_counts()["chunks"] == 0:
        reason = "Memory is empty. Start the server and let the first crawl finish, then run this again."
        save({"task": "task1", "models": models, "skipped": reason})
        print(reason)
        return

    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    details, source_checked, source_correct = [], 0, 0
    for test in questions:
        before = llm.usage["cost_usd"]
        start = time.perf_counter()
        response = await chat.answer_question(test["question"], create_task=False)
        seconds = time.perf_counter() - start

        passed = response.answered == test["should_answer"]
        if test["should_answer"] and passed:
            text = response.answer.lower()
            passed = bool(response.sources) and all(word.lower() in text for word in test["must_include"])
        if test.get("source_url"):
            source_checked += 1
            source_correct += any(s.url == test["source_url"] for s in response.sources)
        details.append({"question": test["question"], "passed": passed, "seconds": round(seconds, 2),
                        "cost_usd": round(llm.usage["cost_usd"] - before, 5)})
        print(("PASS" if passed else "FAIL"), f"{seconds:5.1f}s", test["question"])

    total = len(details)
    result = {
        "task": "task1", "models": models, "items": "questions", "total": total,
        "passed": sum(d["passed"] for d in details),
        "avg_seconds": round(sum(d["seconds"] for d in details) / total, 2),
        "cost_per_item": round(llm.usage["cost_usd"] / total, 5),
        "failures": [d["question"] for d in details if not d["passed"]],
        "extra": {"source_correct": f"{source_correct}/{source_checked}" if source_checked else "n/a"},
    }
    save({**result, "details": details})
    print(f"\n{result['passed']}/{total} passed, {result['avg_seconds']}s average, ${result['cost_per_item']} per answer")


if __name__ == "__main__":
    asyncio.run(main())
