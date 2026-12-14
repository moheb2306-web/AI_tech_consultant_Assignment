"""Agent 4 - Estimator. One job: split each item into developer tasks with hours."""
from app import config, llm
from app.models import Estimate, ScopeOfWork, TaskEstimate

PROMPT_VERSION = "estimate_v1"

# 🔴 YOUR WORK: replace these rules of thumb with numbers from real past projects.
SYSTEM = """You are a senior developer estimating a software project. Give hours as a range (low, high).
- Break each item into concrete tasks a developer can pick up (for example "Create the plans table and API").
- If an item can be done with an existing product setting, the only task is configuring it: 0.5 to 2 hours.
- Include testing and review time inside each task. Do not add a separate "project management" task.
- Every in-scope item must have at least one task. Use the item's id in item_id.
- Be honest about uncertainty: vague items get a wider range, and say why in reason."""


async def estimate(scope: ScopeOfWork) -> Estimate:
    items = [i for i in scope.items if i.in_scope]
    lines = [f"{i.id}: {i.title}. {i.description} [solution: {i.solution}; {i.solution_note}]" for i in items]
    result = await llm.ask("ITEMS:\n" + "\n".join(lines), Estimate, system=SYSTEM, model=config.SMART_MODEL, max_tokens=4000)
    return _clean(result, scope)


def _clean(result: Estimate, scope: ScopeOfWork) -> Estimate:
    """Fix small mistakes so later steps can trust the numbers."""
    for task in result.tasks:
        if task.hours_low > task.hours_high:
            task.hours_low, task.hours_high = task.hours_high, task.hours_low
    covered = {t.item_id for t in result.tasks}
    for item in scope.items:
        if item.in_scope and item.id not in covered:
            result.tasks.append(TaskEstimate(
                item_id=item.id, task=f"{item.title} (no estimate given)", hours_low=0, hours_high=0,
                reason="Claude gave no estimate. A human must fill this in.",
            ))
    return result
