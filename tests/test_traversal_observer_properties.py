"""Bounded context histories test lineage and unwinding, not OS race freedom."""

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from traversal_observer import TraversalObserver


@given(
    st.lists(
        st.sampled_from(("whole", "inventory", "survey", "process", "enrolment")),
        min_size=1,
        max_size=6,
    ),
    st.sampled_from(("return", "error", "cancel")),
)
def test_nested_lineage_and_intervals_survive_every_bounded_unwind(
    labels: list[str], terminal: str
) -> None:
    """The independent event schedule fixes each interval and original exception."""
    root = Path("/owned-source-fixture")
    target = root / "target"
    observer = TraversalObserver(root, root / "processes")
    error = (
        ValueError("owned failure")
        if terminal == "error"
        else KeyboardInterrupt("owned cancellation")
        if terminal == "cancel"
        else None
    )

    def enter(index: int) -> None:
        """Emit one model event on entry and another only after a child returns."""
        if index == len(labels):
            if error is not None:
                raise error
            return
        with observer.during(labels[index], (str(target),)):
            # Deliberately model events directly: the separate child schedules
            # qualify actual OS audit intent and cannot be replaced by this.
            observer.raw.append(("os.scandir", str(target)))
            enter(index + 1)
            observer.raw.append(("os.scandir", str(target)))

    if error is None:
        enter(0)
    else:
        with pytest.raises(type(error)) as caught:
            enter(0)
        assert caught.value is error, "generated unwind replaced the original exception"
    assert observer.phase == ("planning", ()), "generated context leaked"
    assert not observer.stack, "generated context leaked"
    assert len(observer.scopes) == len(labels), "generated scope count changed"
    expected = []
    for index, (label, scope) in enumerate(zip(labels, observer.scopes, strict=True)):
        phase = (
            "whole-inventory"
            if label == "inventory" and "whole" in labels[:index]
            else label
        )
        expected.append((phase, (str(target),)))
        assert scope.lineage == tuple(expected), "generated full lineage changed"
        assert scope.start == index, "generated interval start changed"
        assert scope.end == (len(labels) if error else 2 * len(labels) - index), (
            "generated interval end changed"
        )
        assert scope.returned is (error is None), (
            "generated completion accounting changed"
        )
        assert scope.error is error, "generated completion accounting changed"
