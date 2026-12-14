"""The whole team together: two meetings, human approval, and the client gate. Claude is faked."""
import asyncio

from fastapi.testclient import TestClient

from agents import product_checker
from app import config, llm
from app.main import app
from app.models import Estimate, Extraction, ProposalText, Requirement, ScopeItem, ScopeOfWork, TaskEstimate
from fakes import FakeLLM


def item(id, title, description="D"):
    return ScopeItem(id=id, title=title, description=description, acceptance="A")


def tasks(*pairs):
    return Estimate(tasks=[TaskEstimate(item_id=i, task=f"do {i}", hours_low=lo, hours_high=hi, reason="r") for i, lo, hi in pairs])


def test_two_meetings_end_to_end_with_approval_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))

    async def fake_search(query, k=3):
        return []

    monkeypatch.setattr(product_checker, "search", fake_search)
    req = Requirement(text="Pay by card", quote="q", vague=False, status="wanted")
    fake = FakeLLM({
        "Extraction": Extraction(requirements=[req], open_questions=["Budget?"]),
        "ScopeOfWork": lambda: ScopeOfWork(summary="s", items=[item("S1", "Payments", "Monthly and yearly"), item("S2", "Search")], out_of_scope=[], assumptions=[]),
        "Estimate": tasks(("S1", 5, 8), ("S2", 3, 5)),
        "ProposalText": ProposalText(markdown="## Summary\nHi"),
    })
    monkeypatch.setattr(llm, "ask", fake)

    with TestClient(app) as client:
        project = client.post("/projects", json={"name": "Priya"}).json()["id"]
        first = client.post(f"/projects/{project}/meetings", json={"title": "Kickoff", "transcript": "x" * 50}).json()["version_id"]

        # Meeting 1: nothing to compare with, and the client may not see it yet.
        version = client.get(f"/versions/{first}").json()
        assert version["status"] == "pending_approval" and version["diff"] is None
        assert client.get(f"/client/{first}/proposal").status_code == 403

        client.post(f"/versions/{first}/approve")
        assert "Investment" in client.get(f"/client/{first}/proposal").json()["proposal"]

        # Meeting 2: payments changed, search stayed, SMS is new.
        fake.answers["ScopeOfWork"] = lambda: ScopeOfWork(
            summary="s", out_of_scope=[], assumptions=[],
            items=[item("S1", "Payments", "Monthly only"), item("S2", "Search"), item("S3", "SMS alerts")])
        fake.answers["Estimate"] = tasks(("S1", 5, 8), ("S2", 3, 5), ("S3", 2, 4))
        second = client.post(f"/projects/{project}/meetings", json={"title": "Follow-up", "transcript": "y" * 50}).json()["version_id"]
        diff = client.get(f"/versions/{second}").json()["diff"]
        assert [c["id"] for c in diff["changed"]] == ["S1"]
        assert diff["unchanged"] == ["S2"]
        assert [i["id"] for i in diff["new"]] == ["S3"]
        assert diff["extra_quote_ids"] == ["S3"]
        assert (diff["extra_hours_low"], diff["extra_hours_high"]) == (2, 4)
        assert client.get(f"/client/{second}/proposal").status_code == 403  # waits for approval again

    models = {c["schema"]: c["model"] for c in fake.calls}
    assert models["Extraction"] == config.FAST_MODEL and models["ScopeOfWork"] == config.SMART_MODEL


def test_unknown_project_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    with TestClient(app) as client:
        assert client.post("/projects/99/meetings", json={"title": "x", "transcript": "x" * 30}).status_code == 404
