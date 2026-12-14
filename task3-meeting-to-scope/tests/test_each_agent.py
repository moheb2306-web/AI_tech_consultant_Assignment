"""One group of tests per agent in Task 3. Claude is faked, so these run offline.

Agents: extractor, scoper, product_checker, estimator, proposal_writer
"""
import asyncio

from agents import estimator, extractor, product_checker, proposal_writer, scoper
from app import config, llm
from app.knowledge_client import KnowledgeUnavailable
from app.models import (Estimate, Extraction, ProposalText, Requirement, ScopeItem, ScopeOfWork,
                        SettingCheck, TaskEstimate)
from fakes import FakeLLM


def item(id, title="T", in_scope=True, **extra):
    return ScopeItem(id=id, title=title, description="D", acceptance="A", in_scope=in_scope, **extra)


def scope(*items, out_of_scope=()):
    return ScopeOfWork(summary="Summary", items=list(items), out_of_scope=list(out_of_scope), assumptions=["Assume X"])


def requirement(text="Pay by card", status="wanted"):
    return Requirement(text=text, quote="we need card payments", vague=False, status=status)


# ---------- extractor ----------
def test_extractor_reads_every_piece_with_cheap_model_and_merges(monkeypatch):
    fake = FakeLLM({"Extraction": lambda: Extraction(requirements=[requirement()], open_questions=["What is the budget?"])})
    monkeypatch.setattr(llm, "ask", fake)
    transcript = "\n".join(f"Client: line {i} " + "x" * 80 for i in range(600))  # about 50,000 characters
    result = asyncio.run(extractor.extract(transcript))
    pieces = fake.count("Extraction")
    assert pieces >= 4
    assert len(result.requirements) == pieces                      # one list per piece, all joined
    assert result.open_questions == ["What is the budget?"]        # repeated question appears once
    assert {c["model"] for c in fake.calls} == {config.FAST_MODEL}


def test_extractor_prompt_asks_for_vague_and_deferred_handling():
    assert "vague=true" in extractor.SYSTEM and "deferred" in extractor.SYSTEM and "dropped" in extractor.SYSTEM


# ---------- scoper ----------
def test_scoper_first_meeting_has_no_previous_scope(monkeypatch):
    fake = FakeLLM({"ScopeOfWork": scope(item("S1"))})
    monkeypatch.setattr(llm, "ask", fake)
    asyncio.run(scoper.build_scope(Extraction(requirements=[requirement()], open_questions=[]), previous=None))
    assert "PREVIOUS SCOPE" not in fake.calls[0]["prompt"]
    assert fake.calls[0]["model"] == config.SMART_MODEL


def test_scoper_followup_sends_previous_scope_and_keeps_ids_unique(monkeypatch):
    fake = FakeLLM({"ScopeOfWork": scope(item("S1"), item("S1"), item("S2"))})  # Claude repeated an id
    monkeypatch.setattr(llm, "ask", fake)
    extraction = Extraction(requirements=[requirement(), requirement("Mobile app", "deferred")], open_questions=[])
    result = asyncio.run(scoper.build_scope(extraction, previous=scope(item("S1", "Payments"))))
    prompt = fake.calls[0]["prompt"]
    assert "PREVIOUS SCOPE" in prompt and "Payments" in prompt and "[deferred] Mobile app" in prompt
    assert len({i.id for i in result.items}) == 3
    assert "WORD FOR WORD" in fake.calls[0]["system"]


# ---------- product checker ----------
def patch_search(monkeypatch, hits=None, down=False):
    async def fake_search(query, k=3):
        if down:
            raise KnowledgeUnavailable("down")
        return hits or []
    monkeypatch.setattr(product_checker, "search", fake_search)


def test_checker_accepts_setting_only_with_a_real_source(monkeypatch):
    patch_search(monkeypatch, [{"url": "https://help/plans", "title": "Plans", "text": "x"}])
    fake = FakeLLM({"SettingCheck": SettingCheck(solution="setting", setting_source="https://help/plans", note="Use Plans")})
    monkeypatch.setattr(llm, "ask", fake)
    target = item("S1")
    asyncio.run(product_checker.check_item(target))
    assert target.solution == "setting" and target.setting_source == "https://help/plans"
    assert fake.calls[0]["model"] == config.FAST_MODEL


def test_checker_does_not_trust_an_invented_source(monkeypatch):
    patch_search(monkeypatch, [{"url": "https://help/real", "title": "T", "text": "x"}])
    monkeypatch.setattr(llm, "ask", FakeLLM({"SettingCheck": SettingCheck(solution="setting", setting_source="https://invented", note="n")}))
    target = item("S1")
    asyncio.run(product_checker.check_item(target))
    assert target.solution == "custom_code" and target.setting_source is None


def test_checker_no_articles_means_custom_code_without_calling_claude(monkeypatch):
    patch_search(monkeypatch, [])
    fake = FakeLLM({})
    monkeypatch.setattr(llm, "ask", fake)
    target = item("S1")
    asyncio.run(product_checker.check_item(target))
    assert target.solution == "custom_code" and fake.calls == []


def test_checker_marks_unknown_when_knowledge_brain_is_down(monkeypatch):
    patch_search(monkeypatch, down=True)
    target = item("S1")
    asyncio.run(product_checker.check_item(target))
    assert target.solution == "unknown" and "by hand" in target.solution_note


def test_checker_skips_items_that_are_out_of_scope(monkeypatch):
    patch_search(monkeypatch, [])
    items = [item("S1"), item("S2", in_scope=False)]
    result = asyncio.run(product_checker.check_items(scope(*items)))
    assert result.items[0].solution == "custom_code" and result.items[1].solution == "unknown"


# ---------- estimator ----------
def test_estimator_tells_claude_which_items_use_settings_and_cleans_the_answer(monkeypatch):
    messy = Estimate(tasks=[TaskEstimate(item_id="S1", task="Configure", hours_low=2, hours_high=0.5, reason="r")])
    fake = FakeLLM({"Estimate": messy})
    monkeypatch.setattr(llm, "ask", fake)
    plans = scope(item("S1", "Plans", solution="setting", solution_note="Use Plans"), item("S2", "SMS"), item("S3", "Old", in_scope=False))
    result = asyncio.run(estimator.estimate(plans))
    prompt = fake.calls[0]["prompt"]
    assert "[solution: setting" in prompt and "S3" not in prompt
    assert fake.calls[0]["model"] == config.SMART_MODEL
    assert (result.tasks[0].hours_low, result.tasks[0].hours_high) == (0.5, 2)   # range fixed
    assert any(t.item_id == "S2" and t.hours_high == 0 for t in result.tasks)    # missing item flagged


# ---------- proposal writer ----------
def test_proposal_writer_adds_price_table_with_code_not_claude(monkeypatch):
    fake = FakeLLM({"ProposalText": ProposalText(markdown="## Summary\nHello")})
    monkeypatch.setattr(llm, "ask", fake)
    plans = scope(item("S1", "Plans"), item("S2", "Dropped item", in_scope=False), out_of_scope=["Mobile app"])
    estimate = Estimate(tasks=[TaskEstimate(item_id="S1", task="t", hours_low=2, hours_high=4, reason="r")])
    text = asyncio.run(proposal_writer.write_proposal(plans, estimate, ["What is the budget?"]))
    prompt = fake.calls[0]["prompt"]
    assert "Plans" in prompt and "Dropped item" not in prompt and "Mobile app" in prompt and "What is the budget?" in prompt
    assert "Do NOT write prices" in fake.calls[0]["system"]
    assert text.startswith("## Summary") and "## Investment" in text
    assert f"{config.CURRENCY} {2 * config.HOURLY_RATE:,.0f} - {config.CURRENCY} {4 * config.HOURLY_RATE:,.0f}" in text
