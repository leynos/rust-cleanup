"""What the inventory walk hands its collector, and who is walked at all.

``INV-collect`` and ``INV-adapter``. A call with no status means that something
could not be read and the entries are not the complete set; an error from the
collector itself is never taken for one of those.
"""

import builtins
import io
import os
import stat
import typing as typ

import pytest
from activity_trees import vanish
from conftest import make_target
from sweep_support import inert_sweep, synthetic_identity

from rust_cleanup.activity import inventory_getter, inventory_target
from rust_cleanup.artefact_vocabulary import PreservationReason
from rust_cleanup.holding import marker_text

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


def test_a_collecting_walk_opens_only_holding_markers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No path of the build output is opened, so no such read renews its access time.

    An output hard-linked to a holding marker shares its inode, so reading the
    marker may still renew that one.
    """
    target = tmp_path / "target"
    held = target / ".rust-cleanup-removing-000000000000000a"
    half = target / ".rust-cleanup-removing-000000000000000b"
    for directory in (held, half, target / "debug/deps"):
        directory.mkdir(parents=True)
    (held / ".rust-cleanup-holding").write_bytes(marker_text(held))
    (held / "libheld.rlib").write_bytes(b"held")
    (half / ".rust-cleanup-holding").write_bytes(marker_text(half)[:5])
    for name in ("CACHEDIR.TAG", "debug/.cargo-lock", "debug/deps/libdemo.rlib"):
        (target / name).write_bytes(b"cargo")
    opened: list[str] = []

    def noting(real: cabc.Callable[..., object]) -> cabc.Callable[..., object]:
        """Wrap an opener so that it notes what it is given.

        Returns
        -------
        collections.abc.Callable[..., object]
            The wrapped opener.
        """

        def note(path: str | Path, *args: object, **kwargs: object) -> object:
            """Note one path and open it.

            Returns
            -------
            object
                What the opener gives.
            """
            opened.append(os.path.relpath(path, target))
            return real(path, *args, **kwargs)

        return note

    with monkeypatch.context() as patch:
        for module, name in ((builtins, "open"), (io, "open"), (os, "open")):
            patch.setattr(module, name, noting(getattr(module, name)))
        inventory_target(target, lambda _path, _status: None)

    assert sorted(opened) == [
        ".rust-cleanup-removing-000000000000000a/.rust-cleanup-holding",
        ".rust-cleanup-removing-000000000000000b/.rust-cleanup-holding",
    ], opened


def test_a_falsey_source_is_still_the_source(
    tmp_path: Path,
) -> None:
    """Only ``None`` selects the default, as ``CleanupRun`` documents."""
    asked: list[Path] = []

    class Falsey:
        """A source that reads as false."""

        def __bool__(self) -> bool:
            """Read as absent.

            Returns
            -------
            bool
                Always false.
            """
            return False

        def __call__(self, path: Path) -> float:
            """Call every target new.

            Returns
            -------
            float
                The time of the sweep.
            """
            asked.append(path)
            return float(10**7)

    target = make_target(tmp_path / "root", "project", _STAMP)
    outcome = inert_sweep(
        tmp_path / "root", tmp_path, activity_getter=Falsey(), now=10**7
    )

    assert asked == [target], "planning asked the adapter"
    assert target.exists(), f"new by the adapter, so kept: {outcome}"


@pytest.mark.parametrize("port", ["usage_getter", "identity_getter"])
def test_a_falsey_filesystem_port_is_still_the_port(port: str, tmp_path: Path) -> None:
    """Only ``None`` selects the default for the other two getters too."""
    asked: list[Path] = []
    answers = {"usage_getter": 1.0, "identity_getter": synthetic_identity(tmp_path)}

    class Falsey:
        """A port that reads as false."""

        def __bool__(self) -> bool:
            """Read as absent.

            Returns
            -------
            bool
                Always false.
            """
            return False

        def __call__(self, path: Path) -> object:
            """Record the question and answer it.

            Returns
            -------
            object
                The scripted answer for ``port``.
            """
            asked.append(path)
            return answers[port]

    make_target(tmp_path / "root", "project", _STAMP)
    overrides: dict[str, typ.Any] = {port: Falsey()}
    inert_sweep(tmp_path / "root", tmp_path, **overrides)

    assert asked, f"the injected {port} was never asked"


def test_a_source_whose_truth_changes_serves_both_passes(tmp_path: Path) -> None:
    """The source is chosen once, so planning and deletion cannot differ."""
    asked: list[Path] = []

    class Fickle:
        """A source that says it is there only the first time."""

        truths = iter((True,))

        def __bool__(self) -> bool:
            """Answer true once.

            Returns
            -------
            bool
                Whether this is the first time of asking.
            """
            return next(self.truths, False)

        def __call__(self, path: Path) -> float:
            """Call every target ancient.

            Returns
            -------
            float
                The epoch.
            """
            asked.append(path)
            return 0.0

    target = make_target(tmp_path / "root", "project", float(10**7))
    outcome = inert_sweep(
        tmp_path / "root", tmp_path, activity_getter=Fickle(), now=10**7
    )

    assert asked[:2] == [target, target], "asked to plan, and again to delete"
    assert not target.exists(), f"stale by the source, so removed: {outcome}"


@pytest.mark.parametrize("kind", ["file", "directory", "outside"])
def test_a_link_is_offered_with_its_own_status(tmp_path: Path, kind: str) -> None:
    """The collector learns what the entry is, never what it points to."""
    target = tmp_path / "target"
    places = {
        "file": target / "debug/deps/libdemo.rlib",
        "directory": target / "debug/deps",
        "outside": tmp_path / "elsewhere",
    }
    places["file"].parent.mkdir(parents=True)
    places["file"].write_bytes(b"cargo")
    places["outside"].write_bytes(b"another file")
    link = target / "link"
    link.symlink_to(places[kind])
    given: dict[Path, os.stat_result | None] = {}

    inventory_target(target, given.__setitem__)

    status = given[link]
    assert status is not None, "the link is offered"
    assert stat.S_ISLNK(status.st_mode), "as a link, not as its target"
    assert status.st_ino != places[kind].stat().st_ino, "with its own identity"


@pytest.mark.parametrize("ahead", [None, 10**8], ids=["past", "future"])
def test_a_marker_linked_to_an_output_never_dates_it_before_the_read(
    tmp_path: Path, ahead: int | None
) -> None:
    """Reading a marker leaves the shared access time alone or sets it to now."""
    target = tmp_path / "target"
    half = target / ".rust-cleanup-removing-000000000000000a"
    output = target / "debug/deps/libdemo.rlib"
    half.mkdir(parents=True)
    output.parent.mkdir(parents=True)
    output.write_bytes(b"cargo")
    begun = int(output.stat().st_mtime)
    stamp = _STAMP if ahead is None else begun + ahead
    os.utime(output, (stamp, stamp))
    (half / ".rust-cleanup-holding").hardlink_to(output)
    given: dict[Path, os.stat_result | None] = {}

    inventory_target(target, given.__setitem__)

    status = given[output]
    assert status is not None, "the output is offered"
    assert status.st_atime >= min(stamp, begun), "as it was, or the present"
    assert status.st_mtime == stamp, "a read does not count as activity"
