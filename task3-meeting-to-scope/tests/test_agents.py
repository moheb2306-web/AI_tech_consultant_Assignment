import asyncio

from agents import product_checker
from agents.estimator import _clean
from agents.extractor import chunk_transcript
from agents.proposal_writer import price_table
from agents.scoper import _fix_ids
from app import config
from app.models import Estimate, ScopeItem, ScopeOfWork, SettingCheck, TaskEstimate


def scope(*ids):
    items = [ScopeItem(id=i, title=f"Item {i}", description="d", acceptance="a") for i in ids]
    return ScopeOfWork(summary="s", items=items, out_of_scope=[], assumptions=[])


def test_long_transcript_is_split_without_losing_lines():
    lines = [f"Speaker: line number {i} " + "x" * 50 for i in range(400)]
    pieces = chunk_transcript("\n".join(lines), max_chars=2000, overlap_lines=3)
    assert len(pieces) > 3
    joined = "\n".join(pieces)
    assert all(line in joined for line in lines)       # nothing lost
    assert pieces[0].splitlines()[-3:] == pieces[1].splitlines()[:3]  # overlap


def test_duplicate_ids_are_fixed():
    fixed = _fix_ids(scope("S1", "S1", "S2"))
    assert len({i.id for i in fixed.items}) == 3


def test_estimator_swaps_bad_range_and_fills_missing_items():
    result = Estimate(tasks=[TaskEstimate(item_id="S1", task="t", hours_low=9, hours_high=3, reason="")])
    cleaned = _clean(result, scope("S1", "S2"))
    assert (cleaned.tasks[0].hours_low, cleaned.tasks[0].hours_high) == (3, 9)
    assert any(t.item_id == "S2" and t.hours_high == 0 for t in cleaned.tasks)  # flagged for a human


def test_price_table_uses_plain_math():
    estimate = Estimate(tasks=[
        TaskEstimate(item_id="S1", task="a", hours_low=2, hours_high=4, reason=""),
        TaskEstimate(item_id="S1", task="b", hours_low=1, hours_high=1, reason=""),
    ])
    table = price_table(scope("S1"), estimate)
    assert "3 - 5" in table
    assert f"{config.CURRENCY} {3 * config.HOURLY_RATE:,.0f}" in table


def test_setting_without_real_source_is_not_trusted(monkeypatch):
    async def fake_search(query, k=3):
        return [{"url": "https://help/real", "title": "T", "text": "x"}]

    async def fake_ask(prompt, schema, **kwargs):
        return SettingCheck(solution="setting", setting_source="https://made-up", note="n")

    monkeypatch.setattr(product_checker, "search", fake_search)
    monkeypatch.setattr(product_checker.llm, "ask", fake_ask)
    item = ScopeItem(id="S1", title="t", description="d", acceptance="a")
    asyncio.run(product_checker.check_item(item))
    assert item.solution == "custom_code"
