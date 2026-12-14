"""Tests for make_docs.py. Run:  python -m pytest test_make_docs.py"""
import json

import make_docs as m


def picks(*quotes, rejection=None):
    return m.LogPicks(prompts=[m.Pick(quote=q, why="it worked") for q in quotes], rejection=rejection)


def test_quotes_not_in_the_export_are_dropped():
    source = "User: please build the inbox agent\nAI: ok\nUser: no, keep it simple"
    log = m.build_ai_log(source, picks("please build the inbox agent", "I never said this"))
    assert "please build the inbox agent" in log
    assert "I never said this" not in log
    assert "only 1 quotes could be verified" in log and "1 were not found" in log


def test_quote_check_ignores_line_breaks_and_spacing():
    source = "User: build   the\nagent now"
    assert "build the agent now" in m.build_ai_log(source, picks("build the agent now"))


def test_rejection_is_only_kept_when_the_quote_is_real():
    source = "AI: here is a huge class\nUser: no, too complex, use plain functions"
    good = m.Rejection(ai_said="Wrote a big class", user_quote="no, too complex, use plain functions", outcome="Used functions")
    fake = m.Rejection(ai_said="x", user_quote="this was never said", outcome="y")
    assert "too complex" in m.build_ai_log(source, picks("a", rejection=good))
    assert "never said" not in m.build_ai_log(source, picks("a", rejection=fake))


def test_without_an_export_nothing_is_made_up():
    log = m.build_ai_log("", None)
    assert log.count("🔴") == 2


def test_extract_user_prompts_from_claude_code_jsonl():
    lines = [
        {"type": "user", "message": {"content": "first prompt"}},
        {"type": "assistant", "message": {"content": "reply"}},
        {"type": "user", "message": {"content": [{"type": "text", "text": "second prompt"}]}},
    ]
    assert m.extract_user_prompts("\n".join(json.dumps(x) for x in lines)) == ["first prompt", "second prompt"]
    assert m.extract_user_prompts("# just markdown") == []


def test_winner_is_best_pass_rate_then_cheapest():
    a = {"total": 20, "passed": 18, "cost_per_item": 0.01}
    b = {"total": 20, "passed": 18, "cost_per_item": 0.03}
    assert m.pick_winner({"A": a, "B": b}) == "A"
    assert m.pick_winner({"A": a, "B": {"total": 20, "passed": 19, "cost_per_item": 0.5}}) == "B"
    assert m.pick_winner({"A": a, "B": None}) is None


def test_missing_results_are_shown_as_not_run_and_never_invented():
    table = m.results_table("task1-knowledge-brain", {"A": None, "B": None})
    assert table.count("not run") == 2 and "$" not in table.replace("`", "")
