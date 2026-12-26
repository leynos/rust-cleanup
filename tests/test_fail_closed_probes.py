"""An entry that cannot be inspected is uncertain, never absent or idle.

Each probe here decides whether a tree may be deleted, so a failure part-way
through an inspection has to read as "cannot tell" and close what it opened.
"""

import errno
import os
import pwd
import stat
import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from fault_support import fail_io, open_descriptors

from rust_cleanup.activity import ActivityInspection, inspect_activity
from rust_cleanup.bounded_reads import read_prefix, scan_entries, unheeded
from rust_cleanup.cargo_locks import FileLockProbe
from rust_cleanup.errors import CleanupError
from rust_cleanup.xdg import user_home

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@pytest.fixture
def locked_tree(tmp_path: Path) -> Path:
    """Return a target directory holding one Cargo lock file.

    Returns
    -------
    pathlib.Path
        The target directory.
    """
    profile = tmp_path / "target" / "debug"
    profile.mkdir(parents=True)
    (profile / ".cargo-lock").write_text("", encoding="utf-8")
    return tmp_path / "target"


def _lock_open_that(failure: OSError) -> cabc.Callable[..., int]:
    """Return an ``os.open`` that raises ``failure`` for a Cargo lock only.

    Returns
    -------
    collections.abc.Callable[..., int]
        The stand-in.
    """
    real_open = os.open

    def open_entry(path: str | Path, flags: int, *rest: int) -> int:
        """Open anything but the lock file.

        Returns
        -------
        int
            The real descriptor.

        """
        if str(path).endswith(".cargo-lock"):
            raise failure
        return real_open(path, flags, *rest)

    return open_entry


def _lock_stat_that_fails() -> cabc.Callable[..., os.stat_result]:
    """Return a ``Path.stat`` that fails for a Cargo lock only.

    Returns
    -------
    collections.abc.Callable[..., os.stat_result]
        The stand-in.
    """
    real_stat = Path.stat

    def stat_entry(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        """Inspect anything but the lock file.

        Returns
        -------
        os.stat_result
            The real status.
        """
        if path.name == ".cargo-lock":
            fail_io()
        return real_stat(path, follow_symlinks=follow_symlinks)

    return stat_entry


def _break_lock_inspection(monkeypatch: pytest.MonkeyPatch, step: str) -> None:
    """Make one step of inspecting a Cargo lock file fail."""
    gone = FileNotFoundError(errno.ENOENT, "gone")
    broken = OSError(errno.EIO, "input/output error")
    replacements: dict[str, tuple[object, str, object]] = {
        "stat": (Path, "stat", _lock_stat_that_fails()),
        "open": (os, "open", _lock_open_that(broken)),
        "vanished": (os, "open", _lock_open_that(gone)),
        "fstat": (os, "fstat", fail_io),
        "profiles": (os, "scandir", fail_io),
    }
    monkeypatch.setattr(*replacements[step])


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ("stat", None),
        ("open", None),
        ("fstat", None),
        ("profiles", None),
        # Gone between the two looks: there is no lock to hold.
        ("vanished", False),
    ],
)
def test_a_lock_that_cannot_be_inspected_is_uncertain(
    locked_tree: Path,
    monkeypatch: pytest.MonkeyPatch,
    step: str,
    *,
    expected: bool | None,
) -> None:
    """No failing step of the probe turns into a free lock."""
    probe = FileLockProbe()
    assert probe.holds_lock(locked_tree) is False, "the fixture's lock is not free"
    before = open_descriptors()
    with monkeypatch.context() as broken:
        _break_lock_inspection(broken, step)
        outcome = probe.holds_lock(locked_tree)

    assert outcome is expected, f"a failing {step} was misread"
    assert open_descriptors() == before, "the probe left a descriptor open"


@pytest.mark.parametrize("call", ["walk", "file"])
def test_activity_that_cannot_be_read_is_uncertain(
    locked_tree: Path, monkeypatch: pytest.MonkeyPatch, call: str
) -> None:
    """A walk or a file that fails yields no age, so the tree is kept."""

    def unreadable_walk(
        _top: Path, onerror: cabc.Callable[[OSError], None]
    ) -> cabc.Iterator[tuple[str, list[str], list[str]]]:
        """Report an error the way ``os.walk`` does and yield nothing.

        Yields
        ------
        tuple[str, list[str], list[str]]
            Nothing.
        """
        onerror(OSError(errno.EACCES, "denied"))
        yield from ()

    with monkeypatch.context() as broken:
        if call == "walk":
            broken.setattr(os, "walk", unreadable_walk)
        else:
            broken.setattr(os, "walk", lambda top, **_: [(top, [], ["missing"])])
        outcome = inspect_activity(locked_tree)

    assert outcome == ActivityInspection(None, uncertain=True), outcome


def test_activity_reports_a_walk_that_fails_outright(
    locked_tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An error raised by the walk itself is uncertainty too."""
    with monkeypatch.context() as broken:
        broken.setattr(os, "walk", fail_io)
        outcome = inspect_activity(locked_tree)

    assert outcome == ActivityInspection(None, uncertain=True), outcome


@pytest.mark.parametrize("fault", ["directory", "fstat", "read"])
def test_a_file_that_cannot_be_read_supplies_no_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """A special or failing file is read as nothing, and is closed again."""
    path = tmp_path / "evidence"
    if fault == "directory":
        path.mkdir()
    else:
        path.write_bytes(b"content")
    before = open_descriptors()

    with monkeypatch.context() as broken:
        if fault != "directory":
            broken.setattr(os, fault, fail_io)
        outcome = read_prefix(path, 16, unheeded)

    assert outcome is None, f"{fault} produced evidence"
    assert open_descriptors() == before, "the file was left open"


def test_a_bounded_listing_stops_at_its_limit(tmp_path: Path) -> None:
    """The bound is on the records returned."""
    for name in ("a", "b", "c"):
        (tmp_path / name).touch()

    assert len(scan_entries(tmp_path, limit=2)) == 2, "the limit was ignored"
    assert stat.S_ISREG((tmp_path / "c").stat().st_mode), "the listing changed files"


@pytest.mark.parametrize("record", ["absent", "relative"])
def test_an_account_without_a_usable_home_is_an_error(
    monkeypatch: pytest.MonkeyPatch, record: str
) -> None:
    """Guessing a home would put state under the working directory."""

    def entry(_uid: int) -> object:
        """Look up the account.

        Returns
        -------
        object
            An entry with a relative home.

        Raises
        ------
        KeyError
            When there is no entry.
        """
        if record == "absent":
            raise KeyError(_uid)
        return mock.Mock(pw_dir="relative/home")

    monkeypatch.setattr(pwd, "getpwuid", entry)

    with pytest.raises(CleanupError, match="absolute home directory"):
        user_home({})
