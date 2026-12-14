"""Create practice meetings and their expected results:  python -m evaluation.make_transcripts 9

For each business Claude role-plays a kickoff meeting AND a follow-up that changes it. It also lists the
keywords the scope must contain and what the follow-up must show as new or changed. So the expected
answers come with the transcript. Files go to transcripts/ and cases are added to test_cases.json.

These are practice transcripts made by AI. The brief still asks you to role-play at least 3 real meetings
with a friend. Add those to transcripts/ and test_cases.json by hand.
"""
import asyncio
import json
import sys
from pathlib import Path

from pydantic import BaseModel, Field

from app import config, llm

ROOT = Path(__file__).parent.parent
CASES = Path(__file__).with_name("test_cases.json")


class PracticeMeeting(BaseModel):
    business: str = Field(description="Kind of client business, for example 'dental clinic directory'")
    kickoff: str = Field(description="Kickoff transcript, 20 to 30 lines, 'Consultant:' and the client's first name")
    followup: str = Field(description="Follow-up transcript, 15 to 25 lines. Some things change, one thing is new, one is dropped")
    kickoff_items: list[str] = Field(description="3 to 5 single lowercase words that must appear in the kickoff scope")
    kickoff_out_of_scope: list[str] = Field(description="1 or 2 lowercase words for something deferred or excluded in the kickoff")
    followup_new: list[str] = Field(description="1 or 2 lowercase words for work that is new in the follow-up")
    followup_changed: list[str] = Field(description="1 or 2 lowercase words for work whose details changed in the follow-up")


SYSTEM = """You write realistic practice client meetings for a software consultancy.
Clients speak loosely and sometimes vague ('make it faster'). Include one wish that is deferred ('maybe later').
The follow-up must clearly CHANGE something agreed in the kickoff, ADD one new request and DROP one.
Keywords must be words a scope of work would naturally contain."""


async def main(count: int) -> None:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    used = [c["project"] for c in cases]
    start = sum(p.startswith("gen") for p in dict.fromkeys(used)) + 1
    for n in range(start, start + count):
        meeting = await llm.ask(f"Business types already used: {used}. Pick a different one.", PracticeMeeting,
                                system=SYSTEM, model=config.SMART_MODEL, max_tokens=6000)
        project = f"gen{n}"
        for part, text in (("kickoff", meeting.kickoff), ("followup", meeting.followup)):
            (ROOT / "transcripts" / f"{project}_{part}.txt").write_text(text, encoding="utf-8")
        cases.append({"name": f"{project}_kickoff", "project": project, "transcript": f"transcripts/{project}_kickoff.txt",
                      "expect_items": meeting.kickoff_items, "expect_out_of_scope": meeting.kickoff_out_of_scope,
                      "expect_new": [], "expect_changed": []})
        cases.append({"name": f"{project}_followup", "project": project, "transcript": f"transcripts/{project}_followup.txt",
                      "expect_items": meeting.followup_new, "expect_out_of_scope": [],
                      "expect_new": meeting.followup_new, "expect_changed": meeting.followup_changed})
        used.append(project)
        print(f"Created {project}: {meeting.business}")
    CASES.write_text(json.dumps(cases, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 9))
