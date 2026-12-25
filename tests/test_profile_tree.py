"""Whether an entry holds profiles is answered yes, no, or not known."""

import typing as typ

import pytest
from removal_support import contents, make_target, record_order

from rust_cleanup import removal
from rust_cleanup.cargo_layout import is_profile_tree

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("debug", True),
        ("x86_64-unknown-linux-gnu", True),
        ("doc", False),
        ("absent", False),
    ],
)
def test_a_readable_entry_has_an_answer(
    tmp_path: Path, name: str, *, expected: bool
) -> None:
    """A profile, a triple, anything else, and nothing at all."""
    assert is_profile_tree(make_target(tmp_path) / name) is expected, name


@pytest.mark.parametrize(
    ("locked", "mode"),
    [("debug", 0o000), (".", 0o600)],
    ids=["cannot-list", "cannot-stat"],
)
def test_an_unreadable_entry_is_not_known_and_nothing_is_written(
    tmp_path: Path, locked: str, mode: int
) -> None:
    """Neither failure is turned into an answer."""
    target = make_target(tmp_path)
    before = contents(target), target.stat().st_mtime_ns
    (target / locked).chmod(mode)
    try:
        answer = is_profile_tree(target / "debug")
    finally:
        (target / locked).chmod(0o755)

    assert answer is None, "not known"
    assert (contents(target), target.stat().st_mtime_ns) == before, "a query"


def test_an_entry_that_is_not_known_goes_last(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The removal decides what an unknown answer means for its order."""
    target = make_target(tmp_path)
    monkeypatch.setattr(
        removal,
        "is_profile_tree",
        lambda path: None if path.name == "doc" else path.name != "release",
    )
    log = record_order(target, monkeypatch)

    removal.delete_directory(target)

    moved = [path.name for step, path in log if step == "move"]
    assert moved == ["release", "debug", "x86_64-unknown-linux-gnu", "doc"], moved
