"""Compare two scopes: what changed, what is new, and what is outside the agreed scope.

Plain code, no AI, so the result is the same every time.
"""
from app.models import ChangedItem, Estimate, ScopeDiff, ScopeOfWork

COMPARED_FIELDS = ["title", "description", "acceptance"]


def compare(agreed: ScopeOfWork, new: ScopeOfWork) -> ScopeDiff:
    """`agreed` is the scope the client approved. `new` comes from the follow-up meeting."""
    before = {i.id: i for i in agreed.items}
    diff = ScopeDiff()
    seen: set[str] = set()

    for item in new.items:
        seen.add(item.id)
        old = before.get(item.id)
        if old is None or (not old.in_scope and item.in_scope):
            if item.in_scope:
                diff.new.append(item)
                diff.extra_quote_ids.append(item.id)  # not in the agreed scope: quote it extra
            continue
        if old.in_scope and not item.in_scope:
            diff.removed.append(item)
        elif item.in_scope:
            changes = {f: (getattr(old, f), getattr(item, f)) for f in COMPARED_FIELDS if getattr(old, f) != getattr(item, f)}
            if changes:
                diff.changed.append(ChangedItem(id=item.id, title=item.title, changes=changes))
            else:
                diff.unchanged.append(item.id)

    for old in agreed.items:  # an agreed item that silently disappeared counts as removed
        if old.id not in seen and old.in_scope:
            diff.removed.append(old)
    return diff


def add_extra_hours(diff: ScopeDiff, estimate: Estimate) -> ScopeDiff:
    tasks = [t for t in estimate.tasks if t.item_id in diff.extra_quote_ids]
    diff.extra_hours_low = sum(t.hours_low for t in tasks)
    diff.extra_hours_high = sum(t.hours_high for t in tasks)
    return diff
