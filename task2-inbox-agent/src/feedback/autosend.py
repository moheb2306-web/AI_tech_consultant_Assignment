"""Decides when a kind of email may go out without a human, and when it loses that freedom.

"Same kind" = same category (how_to, follow_up ...). Simple to explain, easy to measure.
"Without changing" = the human's final text is at least 98% similar to our draft.
After 20 unchanged drafts in a row the category may auto-send.
One edit, one rewrite or one complaint sets the streak back to 0 and switches auto-send off.
🔴 YOUR WORK: decide if "same kind" should also include the topic, and defend your choice in DESIGN.md.
"""
import random

from src import config, db


def allowed(category: str, confidence: float, needs_human_reason: str | None) -> bool:
    if category in config.NEVER_AUTO or needs_human_reason:
        return False
    if confidence < config.MIN_CONFIDENCE_TO_AUTO:
        return False
    return bool(db.get_state(category)["auto_enabled"])


def needs_spot_check() -> bool:
    """A few auto-sent emails are reviewed by a human afterwards, so we notice quality dropping."""
    return random.random() < config.SPOT_CHECK_RATE


def update_after_outcome(category: str, outcome: str) -> None:
    state = db.get_state(category)
    if outcome == "as_is":
        streak = state["streak"] + 1
        enabled = streak >= config.AUTO_SEND_AFTER and category not in config.NEVER_AUTO
        db.set_state(category, streak, enabled or bool(state["auto_enabled"]))
    else:
        db.set_state(category, 0, False)  # quality dropped: freedom is gone


def revoke(category: str) -> None:
    db.set_state(category, 0, False)
