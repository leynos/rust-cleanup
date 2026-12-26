"""What the inventory walk hands its collector, and who is walked at all.

``INV-collect`` and ``INV-adapter``. A call with no status means that something
could not be read and the entries are not the complete set; an error from the
collector itself is never taken for one of those.
"""

import os
import typing as typ

import pytest
from activity_trees import vanish
from conftest import make_target

from rust_cleanup.activity import inventory_getter, inventory_target
from rust_cleanup.artefact_vocabulary import PreservationReason

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import contextlib
    from pathlib import Path

_STAMP = 5000.0


def _tree(root: Path) -> Path:
    """Create a target with a subdirectory and a dangling link.

    Returns
    -------
    Path
        The target.
    """
    target = make_target(root, "project", _STAMP)
    (target / "debug").mkdir()
    (target / "gone").symlink_to(root / "absent")
    return target


def _collect(target: Path) -> tuple[float | None, list[tuple[str, bool]]]:
    """Walk ``target`` with a collector.

    Returns
    -------
    tuple[float | None, list[tuple[str, bool]]]
        The activity, and each call as a relative path and whether it had a
        status.
    """
    calls: list[tuple[str, bool]] = []

    def keep(path: Path, status: os.stat_result | None) -> None:
        """Note one call."""
        calls.append((path.relative_to(target).as_posix(), status is not None))

    return inventory_target(target, keep).newest_mtime, calls


@pytest.mark.parametrize("fails_at", [".", "debug", "build.o", "a notice"])
def test_an_error_from_the_collector_propagates(tmp_path: Path, fails_at: str) -> None:
    """A collector's ``OSError`` is not read as unknown activity."""
    target = _tree(tmp_path)
    if fails_at != "a notice":
        # The walk stops at an unreadable file, perhaps before the chosen call.
        (target / "gone").unlink()

    def fail(path: Path, status: os.stat_result | None) -> None:
        """Fail at the chosen call.

        Raises
        ------
        OSError
            At that call.
        """
        here = "a notice" if status is None else path.relative_to(target).as_posix()
        if here == fails_at:
            raise OSError(here)

    with pytest.raises(OSError, match=fails_at):
        inventory_target(target, fail)


def test_an_unreadable_file_leaves_a_partial_set(tmp_path: Path) -> None:
    """Activity is unknown, and the collector is told the set is partial."""
    activity, calls = _collect(_tree(tmp_path))

    assert activity is None, "a dangling link makes activity unknown"
    assert ("gone", False) in calls, "the collector is told"
    assert ("gone", True) in calls, "after being given the link itself"


def test_an_unreadable_directory_time_keeps_the_activity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the inventory is partial when the extra read of a directory fails."""
    target = _tree(tmp_path)
    (target / "gone").unlink()
    vanish(monkeypatch, frozenset({str(target / "debug")}))

    activity, calls = _collect(target)

    assert activity == _STAMP, "activity reads no directory times"
    assert ("debug", False) in calls, "the collector is told"


def test_an_unlisted_directory_leaves_a_partial_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A listing failure is reported as well as making activity unknown."""
    target = _tree(tmp_path)
    (target / "gone").unlink()
    real = os.scandir

    def refuse(
        path: str,
    ) -> contextlib.AbstractContextManager[cabc.Iterator[os.DirEntry[str]]]:
        """Refuse to list one directory.

        Returns
        -------
        contextlib.AbstractContextManager[collections.abc.Iterator[os.DirEntry[str]]]
            The listing of any other.

        Raises
        ------
        PermissionError
            For that directory.
        """
        if os.fspath(path) == str(target / "debug"):
            raise PermissionError(13, "refused", os.fspath(path))
        return real(path)

    monkeypatch.setattr(os, "scandir", refuse)

    activity, calls = _collect(target)

    assert activity is None, "the directory may hold anything"
    assert ("debug", False) in calls, "the collector is told"


@pytest.mark.parametrize("answer", [_STAMP, None])
def test_an_injected_source_is_asked_and_nothing_is_walked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: float | None
) -> None:
    """An adapter's answer becomes an inventory without groups."""
    asked: list[Path] = []
    monkeypatch.delattr(os, "scandir")

    def source(path: Path) -> float | None:
        """Answer from memory.

        Returns
        -------
        float | None
            The case's answer.
        """
        asked.append(path)
        return answer

    found = inventory_getter(source)(tmp_path)

    assert asked == [tmp_path], "asked once"
    assert (found.newest_mtime, found.groups) == (answer, ()), "its own answer"
    assert found.unavailable is PreservationReason.INVENTORY_UNAVAILABLE, (
        "no groups, and said why"
    )
