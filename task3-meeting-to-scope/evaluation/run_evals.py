"""Measure the agent team. Run from the task folder:  python -m evaluation.run_evals

Cases run in order. Cases with the same "project" belong together: after each one we approve the result
(the way a human would), so the next meeting of that project is compared against it.
A keyword like "mobile app|google" means: any of these words is fine.

Need more cases? Run:  python -m evaluation.make_transcripts 9
Results are saved to evaluation/results.json (python make_docs.py reads them).
"""
import asyncio
import json
import tempfile
import time
from pathlib import Path

from agents.pipeline import run_meeting
from app import config, db, llm

HERE = Path(__file__).parent
ROOT = HERE.parent


def has(blob: str, keyword: str) -> bool:
    return any(option.strip() in blob for option in keyword.lower().split("|"))


async def main() -> None:
    config.DB_PATH = str(Path(tempfile.mkdtemp()) / "eval.db")  # never touch the real database
    db.init()
    cases = json.loads((HERE / "test_cases.json").read_text(encoding="utf-8"))
    project_ids: dict[str, int] = {}
    details = []

    for case in cases:
        key = case.get("project", case["name"])
        if key not in project_ids:
            project_ids[key] = db.create_project(key)
        before = llm.usage["cost_usd"]
        start = time.perf_counter()
        transcript = (ROOT / case["transcript"]).read_text(encoding="utf-8")
        version = db.get_version(await run_meeting(project_ids[key], case["name"], transcript))
        seconds = time.perf_counter() - start

        items = " ".join(f"{i['title']} {i['description']}" for i in version["scope"]["items"] if i["in_scope"]).lower()
        out = " ".join(version["scope"]["out_of_scope"] + [i["title"] for i in version["scope"]["items"] if not i["in_scope"]]).lower()
        diff = version["diff"] or {"new": [], "changed": []}
        new, changed = json.dumps(diff["new"]).lower(), json.dumps(diff["changed"]).lower()
        checks = (
            [("item", k, has(items, k)) for k in case["expect_items"]]
            + [("out of scope", k, has(out, k)) for k in case["expect_out_of_scope"]]
            + [("new", k, has(new, k)) for k in case["expect_new"]]
            + [("changed", k, has(changed, k)) for k in case["expect_changed"]]
            + [("every item has an estimate", "", all(
                any(t["item_id"] == i["id"] for t in version["estimate"]["tasks"]) for i in version["scope"]["items"] if i["in_scope"]))]
        )
        cost = llm.usage["cost_usd"] - before
        for kind, keyword, ok in checks:
            details.append({"question": f"[{case['name']}] {kind} {keyword}".strip(), "passed": ok})
            print(("PASS" if ok else "FAIL"), details[-1]["question"])
        print(f"   {seconds:.0f}s, ${cost:.3f}\n")
        details[-1]["seconds"], details[-1]["cost_usd"] = round(seconds, 2), round(cost, 4)  # per transcript, on its last check
        db.set_status(version["id"], "approved")

    meetings = len(cases)
    timed = [d for d in details if "seconds" in d]
    result = {
        "task": "task3", "models": {"fast": config.FAST_MODEL, "smart": config.SMART_MODEL},
        "items": "checks", "total": len(details), "passed": sum(d["passed"] for d in details),
        "avg_seconds": round(sum(d["seconds"] for d in timed) / meetings, 2),
        "cost_per_item": round(llm.usage["cost_usd"] / meetings, 4),  # per meeting
        "failures": [d["question"] for d in details if not d["passed"]],
        "extra": {"transcripts": meetings, "cost_is_per": "meeting"},
    }
    (HERE / "results.json").write_text(json.dumps({**result, "details": details}, indent=2), encoding="utf-8")
    print(f"{result['passed']}/{result['total']} checks passed over {meetings} meetings. ${result['cost_per_item']} per meeting")


if __name__ == "__main__":
    asyncio.run(main())
