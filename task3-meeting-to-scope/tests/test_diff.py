from app.models import Estimate, ScopeItem, ScopeOfWork, TaskEstimate
from scope_diff.diff import add_extra_hours, compare


def item(id, title="T", description="D", in_scope=True):
    return ScopeItem(id=id, title=title, description=description, acceptance="A", in_scope=in_scope)


def scope(*items):
    return ScopeOfWork(summary="s", items=list(items), out_of_scope=[], assumptions=[])


def test_changed_new_removed_unchanged():
    agreed = scope(item("S1", "Payments", "Monthly and yearly"), item("S2", "Search"), item("S3", "Email alerts"))
    new = scope(
        item("S1", "Payments", "Monthly only"),      # changed
        item("S2", "Search"),                         # same
        item("S3", "Email alerts", in_scope=False),   # dropped
        item("S4", "SMS alerts"),                     # new
    )
    diff = compare(agreed, new)
    assert [c.id for c in diff.changed] == ["S1"]
    assert diff.changed[0].changes["description"] == ("Monthly and yearly", "Monthly only")
    assert diff.unchanged == ["S2"]
    assert [i.id for i in diff.removed] == ["S3"]
    assert [i.id for i in diff.new] == ["S4"]
    assert diff.extra_quote_ids == ["S4"]


def test_item_that_silently_disappears_is_removed():
    diff = compare(scope(item("S1"), item("S2")), scope(item("S1")))
    assert [i.id for i in diff.removed] == ["S2"]


def test_extra_hours_only_count_new_items():
    agreed = scope(item("S1"))
    new = scope(item("S1"), item("S2"))
    estimate = Estimate(tasks=[
        TaskEstimate(item_id="S1", task="a", hours_low=5, hours_high=8, reason=""),
        TaskEstimate(item_id="S2", task="b", hours_low=2, hours_high=4, reason=""),
        TaskEstimate(item_id="S2", task="c", hours_low=1, hours_high=2, reason=""),
    ])
    diff = add_extra_hours(compare(agreed, new), estimate)
    assert (diff.extra_hours_low, diff.extra_hours_high) == (3, 6)
