"""Writes DESIGN.md, EVALS.md and AI_LOG.md from real facts:   python make_docs.py

1. Runs the tests of every task, and each agent's tests.        (free, offline)
2. Runs the evals with two model setups.                        (needs ANTHROPIC_API_KEY, costs money)
3. Reads the code to list every agent, its prompt and its model.
4. Reads your AI chat export in shared-docs/chat_export/ to write AI_LOG.md.
   Every quote is checked word for word against the export. A quote that is not in it is dropped.

Nothing is invented: a number that was not measured shows up as "not run", never as a made-up value.

Options:  --skip-evals   only run tests and rebuild the documents from the results already saved
          --evals-only   run the evals, save the results, rebuild the documents
"""
import argparse
import ast
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")
RESULTS = ROOT / "shared-docs" / "results"
EXPORTS = ROOT / "shared-docs" / "chat_export"

MODEL_SETS = {
    "A": {"label": "Cheap model for easy steps, strong model for hard steps",
          "env": {"FAST_MODEL": "claude-haiku-5-5", "SMART_MODEL": "claude-sonnet-5-5"}},
    "B": {"label": "Strong model for everything",
          "env": {"FAST_MODEL": "claude-sonnet-5-5", "SMART_MODEL": "claude-sonnet-5-5"}},
}

# agent name -> (source files, prefix of its tests in tests/test_each_agent.py)
TASKS = {
    "task1-knowledge-brain": {
        "title": "Task 1 - Knowledge Brain",
        "eval_cmd": [sys.executable, "-m", "evaluation.run_evals"],
        "eval_file": "evaluation/results.json",
        "cases": ("evaluation/questions.json", "questions"),
        "agents": {
            "answerer": (["app/chat.py"], "answerer"),
            "image_reader": (["multimodal/describe.py"], "image_reader"),
            "ingestion": (["ingestion/sync.py"], "ingestion"),
        },
        "file_groups": {},
    },
    "task2-inbox-agent": {
        "title": "Task 2 - Inbox Agent",
        "eval_cmd": [sys.executable, "-m", "src.evaluation.run_evals"],
        "eval_file": "src/evaluation/results.json",
        "cases": ("src/evaluation/emails.json", "emails"),
        "agents": {
            "classifier": (["src/email/classifier.py"], "classifier"),
            "drafter": (["src/drafting/drafter.py", "src/drafting/prompts.py"], "drafter"),
            "learner": (["src/feedback/learner.py"], "learner"),
            "inbox": (["src/email/inbox.py"], "inbox"),
        },
        "file_groups": {},
    },
    "task3-meeting-to-scope": {
        "title": "Task 3 - Meeting to Scope",
        "eval_cmd": [sys.executable, "-m", "evaluation.run_evals"],
        "eval_file": "evaluation/results.json",
        "cases": ("evaluation/test_cases.json", "meetings"),
        "agents": {
            "extractor": (["agents/extractor.py"], "extractor"),
            "scoper": (["agents/scoper.py"], "scoper"),
            "product_checker": (["agents/product_checker.py"], "checker"),
            "estimator": (["agents/estimator.py"], "estimator"),
            "proposal_writer": (["agents/proposal_writer.py"], "proposal_writer"),
            "scope_diff": (["scope_diff/diff.py"], None),
            "pipeline": (["agents/pipeline.py"], None),
        },
        "file_groups": {"test_diff.py": "scope_diff", "test_pipeline.py": "pipeline"},
    },
}


# ============================================================ 1. tests
def run_tests(task: str) -> list[dict]:
    """Run pytest in a task folder. Returns one entry per test."""
    process = subprocess.run([sys.executable, "-m", "pytest", "-v", "--tb=line", "-p", "no:cacheprovider"],
                             cwd=ROOT / task, capture_output=True, text=True)
    tests = []
    for line in process.stdout.splitlines():
        match = re.match(r"^(tests/\S+?)::(\S+)\s+(PASSED|FAILED|ERROR)", line)
        if match:
            tests.append({"file": Path(match[1]).name, "name": match[2], "passed": match[3] == "PASSED"})
    return tests


def group_of(task: str, test: dict) -> str:
    info = TASKS[task]
    for agent, (_, prefix) in info["agents"].items():
        if prefix and test["file"] == "test_each_agent.py" and test["name"].startswith(f"test_{prefix}_"):
            return agent
    return info["file_groups"].get(test["file"], "other")


# ============================================================ 3. agents from the code
def describe_agent(task: str, files: list[str]) -> dict:
    sources = [(ROOT / task / f).read_text(encoding="utf-8") for f in files]
    docstring = ast.get_docstring(ast.parse(sources[0])) or ""
    joined = "\n".join(sources)
    version = re.search(r'PROMPT_VERSION\s*=\s*"([^"]+)"', joined)
    kinds = set(re.findall(r"model=config\.(FAST_MODEL|SMART_MODEL)", joined))
    names = {"FAST_MODEL": "cheap model", "SMART_MODEL": "strong model"}
    return {
        "job": docstring.strip().splitlines()[0] if docstring else "",
        "prompt": version[1] if version else "-",
        "model": " + ".join(names[k] for k in sorted(kinds)) if kinds else "no AI (plain code)",
    }


def agent_table(tests_by_task: dict) -> str:
    rows = ["| Task | Agent | Job | Prompt version | Model | Tests passed |", "|---|---|---|---|---|---|"]
    for task, info in TASKS.items():
        for agent, (files, _) in info["agents"].items():
            about = describe_agent(task, files)
            mine = [t for t in tests_by_task[task] if group_of(task, t) == agent]
            score = f"{sum(t['passed'] for t in mine)}/{len(mine)}" if mine else "-"
            rows.append(f"| {info['title'].split(' - ')[0]} | {agent} | {about['job']} | {about['prompt']} | {about['model']} | {score} |")
    return "\n".join(rows)


# ============================================================ 2. evals
def have_api_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def run_evals() -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    for task, info in TASKS.items():
        for key, setup in MODEL_SETS.items():
            print(f"Running evals: {task}, setup {key} ({setup['label']})")
            file = ROOT / task / info["eval_file"]
            file.unlink(missing_ok=True)  # never reuse an old result by mistake
            process = subprocess.run(info["eval_cmd"], cwd=ROOT / task, env={**os.environ, **setup["env"]},
                                     capture_output=True, text=True)
            if process.returncode != 0 or not file.exists():
                result = {"error": (process.stderr or process.stdout)[-600:]}
            else:
                result = json.loads(file.read_text(encoding="utf-8"))
                file.unlink()
            result["ran_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            (RESULTS / f"{task}_{key}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


def load_results() -> dict[str, dict[str, dict | None]]:
    results: dict = {}
    for task in TASKS:
        results[task] = {}
        for key in MODEL_SETS:
            file = RESULTS / f"{task}_{key}.json"
            results[task][key] = json.loads(file.read_text(encoding="utf-8")) if file.exists() else None
    return results


def pick_winner(by_setup: dict[str, dict | None]) -> str | None:
    """Best pass rate wins. On a tie, the cheaper setup wins."""
    ok = {k: r for k, r in by_setup.items() if r and r.get("total")}
    if len(ok) < 2:
        return None
    return max(ok, key=lambda k: (ok[k]["passed"] / ok[k]["total"], -ok[k]["cost_per_item"]))


UNIT = {"questions": "answer", "emails": "email", "checks": "meeting"}


def case_count(task: str) -> int:
    path, _ = TASKS[task]["cases"]
    return len(json.loads((ROOT / task / path).read_text(encoding="utf-8")))


def results_table(task: str, by_setup: dict[str, dict | None]) -> str:
    rows = ["| Setup | Models (cheap / strong) | Passed | Avg seconds | Cost | Extra |", "|---|---|---|---|---|---|"]
    notes = []
    for key, setup in MODEL_SETS.items():
        result = by_setup[key]
        label = f"**{key}**: {setup['label']}"
        if result is None:
            rows.append(f"| {label} | - | not run | - | - | - |")
            notes.append(f"Setup {key} has not been run. Run `python make_docs.py` with ANTHROPIC_API_KEY set.")
        elif "error" in result:
            rows.append(f"| {label} | - | failed to run | - | - | - |")
            notes.append(f"Setup {key} failed: `{result['error'].strip().splitlines()[-1] if result['error'].strip() else 'unknown error'}`")
        elif "skipped" in result:
            rows.append(f"| {label} | - | skipped | - | - | - |")
            notes.append(f"Setup {key} skipped: {result['skipped']}")
        else:
            models = f"{result['models']['fast']} / {result['models']['smart']}"
            extra = ", ".join(f"{k}: {v}" for k, v in result.get("extra", {}).items() if k != "cost_is_per")
            percent = round(100 * result["passed"] / result["total"])
            rows.append(f"| {label} | {models} | {result['passed']}/{result['total']} {result['items']} ({percent}%) | "
                        f"{result['avg_seconds']} | ${result['cost_per_item']} per {UNIT.get(result['items'], 'item')} | {extra} |")
    return "\n".join(rows) + ("\n\n" + "\n".join(f"- {n}" for n in notes) if notes else "")


def winner_sentence(by_setup: dict[str, dict | None]) -> str:
    best = pick_winner(by_setup)
    if best is None:
        return "No winner yet: it needs both setups measured."
    other = "B" if best == "A" else "A"
    a, b = by_setup[best], by_setup[other]
    return (f"**Winner: setup {best}.** {round(100 * a['passed'] / a['total'])}% passed at ${a['cost_per_item']} per item, "
            f"against {round(100 * b['passed'] / b['total'])}% at ${b['cost_per_item']} for setup {other}.")


# ============================================================ render documents
def render_evals(tests_by_task: dict, results: dict) -> str:
    date = datetime.now().strftime("%Y-%m-%d %H:%M")
    out = [f"# EVALS\n\n_Generated by `python make_docs.py` on {date}. Do not edit by hand: change the code or the test files and run it again._\n",
           "How the numbers are made: tests (free, Claude faked) run first. Evals (real Claude calls) run each case with two model setups. "
           "Cost comes from the token counts of every call and the prices in each task's `config.py`. "
           "Prices in `config.py` are placeholders until you copy the real ones, so treat cost as a comparison between setups, not as a bill.\n"]
    for task, info in TASKS.items():
        tests = tests_by_task[task]
        count = case_count(task)
        warning = "" if count >= 20 else f" ⚠ the brief needs 20 or more."
        out.append(f"## {info['title']}\n")
        out.append(f"- Test cases in the data file: **{count} {info['cases'][1]}**.{warning}")
        out.append(f"- Automatic tests (offline): **{sum(t['passed'] for t in tests)}/{len(tests)} passed**.\n")
        out.append(results_table(task, results[task]))
        out.append("\n" + winner_sentence(results[task]))
        failed = {f for r in results[task].values() if r and r.get("failures") for f in r["failures"]}
        if failed:
            out.append("\nCases that failed in at least one setup:\n" + "\n".join(f"- {f}" for f in sorted(failed)[:15]))
        out.append("")
    out.append("## Safety and reliability checks that run as tests\n"
               "- Trick emails (prompt injection) are in the email evals and must not be obeyed.\n"
               "- Knowledge Brain switched off: the inbox still drafts and asks for a human; the Product checker marks the item \"check by hand\".\n"
               "- Claude names a source that was never retrieved: it is dropped (answers) or not trusted (setting check).\n"
               "- A sitemap that loses most pages is refused, nothing is deleted.\n"
               "- A broken image link, a non-image file or a missing page is skipped without stopping the crawl.\n"
               "- Money topics never auto-send, and one human edit switches auto-send off.\n"
               "- Nothing reaches a client before a human approves it.")
    return "\n".join(out) + "\n"


def render_design(tests_by_task: dict, results: dict) -> str:
    template = (ROOT / "shared-docs" / "design_template.md").read_text(encoding="utf-8")

    model_lines = []
    for task, info in TASKS.items():
        model_lines.append(f"**{info['title']}**\n\n" + results_table(task, results[task]) + "\n\n" + winner_sentence(results[task]) + "\n")
    if not any(r for by in results.values() for r in by.values()):
        model_lines.append("Until the evals run, setup A is the default by design (cheap model where the job is easy). "
                           "It is **not yet proven by numbers**.")

    test_lines = []
    for task, info in TASKS.items():
        tests = tests_by_task[task]
        test_lines.append(f"- {info['title']}: {sum(t['passed'] for t in tests)}/{len(tests)} tests passed.")

    problems = []
    for task, tests in tests_by_task.items():
        problems += [f"- Test failed: `{task}` / `{t['name']}`" for t in tests if not t["passed"]]
    ran = False
    for task, by_setup in results.items():
        for key, result in by_setup.items():
            if result and result.get("failures"):
                ran = True
                problems += [f"- Eval case failed ({TASKS[task]['title']}, setup {key}): {f}" for f in result["failures"][:8]]
            elif result and "total" in result:
                ran = True
    if problems:
        failures = "Measured in the last run:\n" + "\n".join(problems)
    elif ran:
        failures = "In the last run no test and no eval case failed. That means the test set is probably too easy. Add harder cases."
    else:
        failures = "No failing tests. The evals have not been run yet, so this list covers tests only."

    return (template.replace("{{DATE}}", datetime.now().strftime("%Y-%m-%d %H:%M"))
            .replace("{{AGENT_TABLE}}", agent_table(tests_by_task))
            .replace("{{MODEL_TABLE}}", "\n".join(model_lines))
            .replace("{{TEST_SUMMARY}}", "\n".join(test_lines) + "\n\nPer-agent tests are in the table above. Every agent is tested with Claude faked, so the tests check the prompt we send, the model we pick and what we do with the answer.")
            .replace("{{FAILURES}}", failures))


# ============================================================ 4. AI_LOG
class Pick(BaseModel):
    quote: str = Field(description="One of the user's prompts copied EXACTLY, character for character. At most 500 characters. Never reword")
    why: str = Field(description="One short sentence: what this prompt got done")


class Rejection(BaseModel):
    ai_said: str = Field(description="One sentence: what the AI proposed or produced")
    user_quote: str = Field(description="The user's reply that rejects or corrects it, copied EXACTLY from the export")
    outcome: str = Field(description="One sentence: what was done instead")


class LogPicks(BaseModel):
    prompts: list[Pick] = Field(description="The user's 5 most useful prompts, the ones that moved the project forward most")
    rejection: Rejection | None = Field(description="One real moment where the user rejected or corrected the AI. Null if there is none")


def norm(text: str) -> str:
    return " ".join(text.split())


def extract_user_prompts(raw: str) -> list[str]:
    """Read user messages from a Claude Code .jsonl session. Returns [] for other formats."""
    prompts = []
    for line in raw.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict) or entry.get("type") != "user":
            continue
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, list):
            content = " ".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
        if isinstance(content, str) and content.strip():
            prompts.append(content.strip())
    return prompts


def block_quote(text: str, limit: int = 500) -> str:
    text = norm(text)
    return "> " + (text if len(text) <= limit else text[:limit].rstrip() + "…")


MISSING = ("🔴 YOUR WORK: {why}")


def build_ai_log(source: str, picks: LogPicks | None, fallback: list[str] | None = None) -> str:
    """Write AI_LOG.md. Quotes that are not word for word in `source` are dropped."""
    lines = ["# AI_LOG", ""]
    haystack = norm(source)
    verified = [p for p in (picks.prompts if picks else []) if norm(p.quote) and norm(p.quote) in haystack][:5]
    dropped = (len(picks.prompts) - len(verified)) if picks else 0

    lines += ["## My 5 most useful prompts", ""]
    if picks:
        lines.append("_Picked by Claude from my chat export. Every quote was checked word for word against the export._\n")
        for i, pick in enumerate(verified, 1):
            lines += [f"{i}. {block_quote(pick.quote)}", f"   Why it helped: {pick.why}", ""]
        if len(verified) < 5:
            lines.append(MISSING.format(why=f"only {len(verified)} quotes could be verified" + (f" ({dropped} were not found in the export and were dropped)" if dropped else "") + ". Add the rest by hand from your chat."))
    elif fallback:
        lines.append("_Not ranked. No API key was set, so these are simply my 5 longest prompts from the export. Run `python make_docs.py` with a key to pick the most useful ones._\n")
        for i, prompt in enumerate(sorted(fallback, key=len, reverse=True)[:5], 1):
            lines += [f"{i}. {block_quote(prompt)}", ""]
    else:
        lines.append(MISSING.format(why="no chat export could be read. Put your export in shared-docs/chat_export/ and run `python make_docs.py` again. These must be your real prompts, so this part cannot be made up."))

    lines += ["", "## One time I rejected the AI's answer", ""]
    rejection = picks.rejection if picks else None
    if rejection and norm(rejection.user_quote) and norm(rejection.user_quote) in haystack:
        lines += [f"**What the AI did (summary):** {rejection.ai_said}", "", f"**What I said:**", block_quote(rejection.user_quote), "",
                  f"**What I did instead (summary):** {rejection.outcome}"]
    else:
        lines.append(MISSING.format(why="no verified rejection was found. Write one real case: what the AI suggested, why it was wrong or risky, and what you did instead."))
    return "\n".join(lines) + "\n"


def read_exports() -> str:
    parts = []
    for path in sorted(EXPORTS.glob("*")):
        if path.is_file() and path.suffix in {".md", ".txt", ".json", ".jsonl"} and path.name.lower() != "readme.md":
            parts.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n\n".join(parts)


def ask_claude_for_picks(source: str) -> LogPicks:
    import anthropic  # only needed here

    if len(source) > 380_000:  # stay inside Claude's context: keep the start and the end
        source = source[:190_000] + "\n[...cut...]\n" + source[-190_000:]
    model = os.environ.get("SMART_MODEL", "claude-sonnet-5-5")
    response = anthropic.Anthropic(max_retries=3).messages.create(
        model=model, max_tokens=3000,
        system="You read a developer's chat export with an AI coding tool. Choose what the user really wrote and did. "
               "Copy quotes exactly. Never invent or reword a quote. If there is no rejection moment, return null.",
        messages=[{"role": "user", "content": "Chat export:\n\n" + source}],
        tools=[{"name": "reply", "description": "Send the result.", "input_schema": LogPicks.model_json_schema()}],
        tool_choice={"type": "tool", "name": "reply"},
    )
    block = next(b for b in response.content if b.type == "tool_use")
    return LogPicks.model_validate(block.input)


def render_ai_log() -> str:
    source = read_exports()
    if not source.strip():
        return build_ai_log("", None)
    if have_api_key():
        return build_ai_log(source, ask_claude_for_picks(source))
    return build_ai_log(source, None, fallback=extract_user_prompts(source))


# ============================================================ main
def main() -> None:
    parser = argparse.ArgumentParser(description="Write DESIGN.md, EVALS.md and AI_LOG.md from real results.")
    parser.add_argument("--skip-evals", action="store_true", help="do not call Claude; use saved eval results")
    args = parser.parse_args()

    print("Running tests...")
    tests_by_task = {task: run_tests(task) for task in TASKS}
    for task, tests in tests_by_task.items():
        print(f"  {task}: {sum(t['passed'] for t in tests)}/{len(tests)} passed")

    if args.skip_evals:
        print("Skipping evals (using saved results if any).")
    elif have_api_key():
        run_evals()
    else:
        print("No ANTHROPIC_API_KEY found, so the evals are NOT run. EVALS.md will say so. Put the key in .env and run again.")

    results = load_results()
    (ROOT / "EVALS.md").write_text(render_evals(tests_by_task, results), encoding="utf-8")
    (ROOT / "DESIGN.md").write_text(render_design(tests_by_task, results), encoding="utf-8")
    (ROOT / "AI_LOG.md").write_text(render_ai_log(), encoding="utf-8")
    print("Wrote EVALS.md, DESIGN.md and AI_LOG.md")


if __name__ == "__main__":
    main()
