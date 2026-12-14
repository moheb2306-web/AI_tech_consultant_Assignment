"""The team, in order. Each agent hands one clean object to the next.

transcript -> Extractor -> Scoper -> Product checker -> Estimator -> Proposal writer -> HUMAN APPROVES
"""
from app import db
from agents import estimator, extractor, product_checker, proposal_writer, scoper
from scope_diff.diff import add_extra_hours, compare


async def run_meeting(project_id: int, title: str, transcript: str) -> int:
    """Process one meeting. Saves a new version that waits for human approval. Returns its id."""
    extraction = await extractor.extract(transcript)

    agreed = db.latest_approved_scope(project_id)
    scope = await scoper.build_scope(extraction, previous=agreed)
    scope = await product_checker.check_items(scope)
    estimate = await estimator.estimate(scope)
    proposal = await proposal_writer.write_proposal(scope, estimate, extraction.open_questions)

    diff = None
    if agreed:
        diff = add_extra_hours(compare(agreed, scope), estimate)

    return db.add_version(
        project_id=project_id,
        meeting_title=title,
        scope=scope.model_dump_json(),
        estimate=estimate.model_dump_json(),
        diff=diff.model_dump_json() if diff else None,
        questions=extraction.open_questions,
        proposal=proposal,
    )
