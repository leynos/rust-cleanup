"""Every state a profile's locks can be in, taken and let go."""

import contextlib
import fcntl
import os
import tempfile
import typing as typ
from pathlib import Path

import profile_guard_support as guarded
from fault_support import open_descriptors
from hypothesis import example, given, settings
from hypothesis import strategies as st

from rust_cleanup.artefact_vocabulary import GuardResult
from rust_cleanup.profile_guard import HeldProfile, profile_guard

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_STATES = ("absent", "free", "shared", "exclusive", "unopenable")
_OTHER_HOLDS = {"shared": fcntl.LOCK_SH, "exclusive": fcntl.LOCK_EX}
_UNLISTED = ".cargo-new-lock"

_STATE_OF_EACH = st.tuples(*(st.sampled_from(_STATES) for _ in guarded.EVERY_LOCK))
_CHANGES = st.lists(
    st.tuples(
        st.sampled_from(("replace", "remove", "add")),
        st.sampled_from(guarded.EVERY_LOCK),
    ),
    max_size=4,
)


@contextlib.contextmanager
def _profile_in(states: tuple[str, ...]) -> cabc.Generator[Path]:
    """Make a target whose lock names are in the states, holders and all.

    Yields
    ------
    pathlib.Path
        The target.
    """
    with tempfile.TemporaryDirectory() as directory:
        profile = guarded.make_profile(Path(directory) / "target", ())
        holders: list[int] = []
        try:
            for name, state in zip(guarded.EVERY_LOCK, states, strict=True):
                if state == "unopenable":
                    (profile / name).mkdir()
                elif state != "absent":
                    (profile / name).write_bytes(b"x")
                if state in _OTHER_HOLDS:
                    holders.append(os.open(profile / name, os.O_RDWR))
                    fcntl.flock(holders[-1], _OTHER_HOLDS[state])
            yield profile.parent
        finally:
            for holder in holders:
                os.close(holder)


def _changed(held: HeldProfile, op: str, name: str) -> bool:
    """Change the lock names, never back to what is held.

    Returns
    -------
    bool
        Whether anything was changed.
    """
    profile = held.target / held.profile
    match op:
        case "add":
            (profile / _UNLISTED).touch()
        case "replace":
            (profile / "new").write_bytes(b"x")
            (profile / "new").replace(profile / name)
        case "remove" if name in held.locks and (profile / name).exists():
            (profile / name).unlink()
        case _:
            return False
    return True


@settings(max_examples=150)
@given(states=_STATE_OF_EACH, changes=_CHANGES)
@example(states=("free", "free", "free"), changes=[("replace", ".cargo-lock")])
@example(states=("free", "free", "absent"), changes=[("replace", guarded.CONDITIONAL)])
@example(states=("free", "free", "shared"), changes=[])
@example(states=("free", "unopenable", "free"), changes=[])
@example(states=("absent", "free", "free"), changes=[])
def test_a_guard_is_had_only_whole_and_leaves_nothing(
    states: tuple[str, ...], changes: list[tuple[str, str]]
) -> None:
    """Acquired only if no lock is busy or unknown; let go, nothing stays."""
    *required, conditional = states
    free = required == ["free", "free"] and conditional in {"absent", "free"}

    with _profile_in(states) as target:
        opened = open_descriptors()
        with profile_guard(target, guarded.DEBUG) as outcome:
            assert (outcome.result is GuardResult.ACQUIRED) == free, outcome.reason
            if outcome.held is None:
                assert open_descriptors() == opened, "kept after a refusal"
            else:
                assert outcome.held.current(), "not current as taken"
                made = [_changed(outcome.held, *change) for change in changes]
                assert outcome.held.current() != any(made), made

        assert open_descriptors() == opened, "left open"
        held_by_others = {
            name: state
            for name, state in zip(guarded.EVERY_LOCK, states, strict=True)
            if state in _OTHER_HOLDS
        }
        now = guarded.states(target / "debug")
        assert {name: found for name, found in now.items() if found != "free"} == (
            held_by_others
        ), "a lock of ours was kept"
