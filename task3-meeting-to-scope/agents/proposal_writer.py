"""Agent 5 - Proposal writer. One job: write the client-ready proposal.

Claude writes the words. The price table is built by plain code, so the numbers can never be wrong.
"""
from app import config, llm
from app.models import Estimate, ProposalText, ScopeOfWork

PROMPT_VERSION = "proposal_v1"

SYSTEM = """You write a short, friendly proposal for a client who is not technical.
Use these sections: Summary, What we will do, What is not included, Assumptions, Questions for you.
- Plain English, short sentences, no jargon.
- Under "What we will do", write one bullet per item and say what the client gets.
- If an item uses an existing product setting, say so: it is faster and cheaper for the client.
- Do NOT write prices or hours. They are added after your text."""


def price_table(scope: ScopeOfWork, estimate: Estimate) -> str:
    titles = {i.id: i.title for i in scope.items}
    rows, low_total, high_total = [], 0.0, 0.0
    for item_id in titles:
        tasks = [t for t in estimate.tasks if t.item_id == item_id]
        if not tasks:
            continue
        low, high = sum(t.hours_low for t in tasks), sum(t.hours_high for t in tasks)
        low_total, high_total = low_total + low, high_total + high
        rows.append(f"| {titles[item_id]} | {low:g} - {high:g} | {_money(low)} - {_money(high)} |")
    header = "| Item | Hours | Price |\n|---|---|---|\n"
    total = f"| **Total** | **{low_total:g} - {high_total:g}** | **{_money(low_total)} - {_money(high_total)}** |"
    return "## Investment\n\n" + header + "\n".join(rows + [total])


def _money(hours: float) -> str:
    return f"{config.CURRENCY} {hours * config.HOURLY_RATE:,.0f}"


async def write_proposal(scope: ScopeOfWork, estimate: Estimate, questions: list[str]) -> str:
    in_scope = [i for i in scope.items if i.in_scope]
    prompt = (
        f"Project summary: {scope.summary}\n\nITEMS:\n"
        + "\n".join(f"- {i.title}: {i.description} (uses existing setting: {i.solution == 'setting'})" for i in in_scope)
        + "\n\nNOT INCLUDED:\n" + "\n".join(f"- {x}" for x in scope.out_of_scope)
        + "\n\nASSUMPTIONS:\n" + "\n".join(f"- {x}" for x in scope.assumptions)
        + "\n\nOPEN QUESTIONS:\n" + "\n".join(f"- {x}" for x in questions)
    )
    text = await llm.ask(prompt, ProposalText, system=SYSTEM, model=config.SMART_MODEL, max_tokens=3000)
    return text.markdown.strip() + "\n\n" + price_table(scope, estimate)
