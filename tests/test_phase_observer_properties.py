"""Generate bounded histories for phase_observer's test-only bookkeeping.

Synthetic hook calls establish placement and refusal arithmetic, not native
filesystem evidence. The separate phase_probe children retain real guarded
removal, audit, physical controls and process-detector correspondence.
"""

import collections
import functools
from pathlib import Path

import hypothesis as hyp
import pytest
from hypothesis import strategies as st
from phase_observer import MAX_EVENTS, MAX_PATH, Observer

_HISTORY = st.lists(
    st.tuples(
        st.sampled_from(["inventory", "group", "planning"]),
        st.integers(0, 5),
        st.booleans(),
        st.booleans(),
    ),
    max_size=12,
)


def _nested(
    observer: Observer,
    history: list[tuple],
    calls: collections.Counter,
    placed: collections.Counter,
) -> None:
    """Compare each nested scope with a separately accumulated expected history."""
    if not history:
        return
    phase, identity, process, fails = history[0]
    key = (str(identity), "debug", "legacy", "0" * 16)
    previous = observer.phase
    error = RuntimeError("owned phase interruption")
    seen_error = None
    try:
        with observer.during(phase, key):
            observer.note("factory")
            calls[phase, key, "factory"] += 1
            path = observer.processes if process else observer.root / "target"
            observer.hook("os.listdir", (str(path),))
            placed[phase, key, "processes" if process else "target"] += 1
            _nested(observer, history[1:], calls, placed)
            if fails:
                raise error
    except RuntimeError as caught:
        seen_error = caught
    assert seen_error is (error if fails else None), (
        "nested interruption identity changed"
    )
    assert observer.phase == previous, "nested phase failed to restore"


@hyp.given(_HISTORY)
def test_nested_histories_restore_phase_and_keep_exact_placement(
    history: list[tuple],
) -> None:
    """Every operation belongs to its explicit scope even across raised bodies."""
    observer = Observer(Path("/owned/roots"), Path("/owned/processes"))
    observer.active = True
    calls: collections.Counter = collections.Counter()
    placed: collections.Counter = collections.Counter()
    _nested(observer, history, calls, placed)
    assert observer.calls == calls, "an operation was lost or attributed twice"
    assert observer.placed == placed, "audit intent crossed a full-key phase boundary"
    assert observer.phase == ("planning", ()), "the outer phase leaked"


@hyp.given(st.integers(MAX_EVENTS - 2, MAX_EVENTS), st.lists(st.booleans(), max_size=5))
def test_event_boundary_refuses_before_publishing_a_partial_operation(
    initial: int,
    operations: list[bool],
) -> None:
    """The retained operation counts stop at the declared event budget."""
    observer = Observer(Path("/owned/roots"), Path("/owned/processes"))
    observer.active = True
    observer.events = initial
    accepted = 0
    for process in operations:
        operation = (
            functools.partial(observer.hook, "os.listdir", (str(observer.processes),))
            if process
            else functools.partial(observer.note, "factory")
        )
        if initial + accepted == MAX_EVENTS:
            with pytest.raises(AssertionError, match="phase observation overflow"):
                operation()
            break
        operation()
        accepted += 1
    assert sum(observer.calls.values()) + sum(observer.listings.values()) == accepted, (
        "an overflowing operation published partial attributed state"
    )
    assert sum(observer.placed.values()) == sum(observer.listings.values()), (
        "an overflowing audit intent published partial placement"
    )


@hyp.given(st.integers(MAX_PATH - 1, MAX_PATH + 1))
@hyp.example(MAX_PATH)
def test_path_boundary_retains_one_listing_or_refuses_before_placement(
    length: int,
) -> None:
    """An overlong path cannot create a partial target/audit placement record."""
    observer = Observer(Path("/owned"), Path("/processes"))
    observer.active = True
    path = "/owned/" + "x" * (length - len("/owned/"))
    if length > MAX_PATH:
        with pytest.raises(AssertionError, match="phase observation path overflow"):
            observer.hook("os.listdir", (path,))
        assert not observer.placed, "an overlong path published placement"
        assert not observer.listings, "an overlong path published a listing"
    else:
        observer.hook("os.listdir", (path,))
        assert sum(observer.placed.values()) == 1, "a bounded path lost its placement"
        assert sum(observer.listings.values()) == 1, "a bounded path lost its listing"
