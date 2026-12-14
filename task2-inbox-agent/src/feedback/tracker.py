"""Records what the human did with each draft: sent as is, edited, or rewrote it."""
import difflib

from src import config, db
from src.feedback import autosend, learner


def compare(draft: str, final: str) -> tuple[str, float]:
    """Return (outcome, edit_ratio). edit_ratio 0 = identical, 1 = completely different."""
    similarity = difflib.SequenceMatcher(None, " ".join(draft.split()), " ".join(final.split())).ratio()
    if similarity >= config.UNCHANGED_RATIO:
        outcome = "as_is"
    elif similarity >= config.REWRITE_RATIO:
        outcome = "edited"
    else:
        outcome = "rewritten"
    return outcome, round(1 - similarity, 3)


async def record_outcome(draft_id: int, final_text: str) -> dict:
    """Save the human's final text, update auto-send state, and learn if enough edits piled up."""
    draft = db.get_draft(draft_id)
    outcome, ratio = compare(draft["body"], final_text)
    status = "auto_sent" if draft["status"] == "auto_sent" else "sent"
    db.save_outcome(draft_id, final_text, outcome, ratio, status)
    autosend.update_after_outcome(draft["category"], outcome)
    new_lesson = await learner.maybe_learn(draft["category"]) if outcome != "as_is" else None
    return {"outcome": outcome, "edit_ratio": ratio, "new_lesson_version": new_lesson}


def flag_bad(draft_id: int) -> None:
    """A customer complained about an auto-sent email: switch auto-send off for that category."""
    autosend.revoke(db.get_draft(draft_id)["category"])
