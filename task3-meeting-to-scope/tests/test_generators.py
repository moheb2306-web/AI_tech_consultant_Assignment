import asyncio
import json

from app import llm
from evaluation import make_transcripts
from evaluation.make_transcripts import PracticeMeeting
from fakes import FakeLLM


def test_generated_meetings_write_files_and_cases_with_expected_results(tmp_path, monkeypatch):
    (tmp_path / "transcripts").mkdir()
    cases = tmp_path / "test_cases.json"
    cases.write_text(json.dumps([{"name": "kickoff", "project": "priya"}]), encoding="utf-8")
    monkeypatch.setattr(make_transcripts, "ROOT", tmp_path)
    monkeypatch.setattr(make_transcripts, "CASES", cases)
    meeting = PracticeMeeting(business="dental directory", kickoff="Consultant: hi\nAnna: we need booking", followup="Anna: add sms",
                              kickoff_items=["booking"], kickoff_out_of_scope=["app"], followup_new=["sms"], followup_changed=["booking"])
    monkeypatch.setattr(llm, "ask", FakeLLM({"PracticeMeeting": meeting}))
    asyncio.run(make_transcripts.main(1))

    saved = json.loads(cases.read_text(encoding="utf-8"))
    assert [c["name"] for c in saved] == ["kickoff", "gen1_kickoff", "gen1_followup"]
    assert saved[2]["expect_new"] == ["sms"] and saved[2]["project"] == "gen1"      # follow-up joins the same project
    assert (tmp_path / "transcripts" / "gen1_followup.txt").read_text(encoding="utf-8") == "Anna: add sms"
