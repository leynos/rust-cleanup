"""What the profile guard answers, and that only ``acquired`` holds anything."""

import contextlib
import errno
import fcntl
import operator
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - a child of this interpreter holds a lock.
import sys
import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from fault_support import open_descriptors
from profile_guard_support import (
    CONDITIONAL,
    DEBUG,
    EVERY_LOCK,
    REQUIRED,
    before_call,
    make_profile,
    mounted_as,
    states,
    tree,
)
from test_combined_contracts import CASES

from rust_cleanup import anchored, atime_mounts
from rust_cleanup.artefact_vocabulary import CERTIFIED_LOCKS
from rust_cleanup.artefact_vocabulary import GuardResult as Result
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.profile_guard import ACCEPTED_TYPES, GuardOutcome, profile_guard

if typ.TYPE_CHECKING:
    import collections.abc as cabc

ACQUIRED = (Result.ACQUIRED, None)
UNKNOWN = (Result.UNKNOWN, Reason.GUARD_UNKNOWN)
MISSING = (Result.UNSUPPORTED, Reason.GUARD_LOCK_MISSING)
BUSY = (Result.BUSY, Reason.GUARD_BUSY)
NO_FILESYSTEM = (Result.UNSUPPORTED, Reason.GUARD_FILESYSTEM_UNSUPPORTED)
_HOLDER = (
    "import fcntl, sys\n"
    "file = open(sys.argv[1], 'rb')\n"
    "fcntl.flock(file, int(sys.argv[2]))\n"
    "print(flush=True)\n"
    "sys.stdin.read()\n"
)


@pytest.fixture
def made(tmp_path: Path) -> Path:
    """Make ``target/debug`` with every lock.

    Returns
    -------
    Path
        The profile directory.
    """
    return make_profile(tmp_path / "target")


def _ask(target: Path) -> GuardOutcome:
    """Ask for the guard and let it go, checking that no entry changed.

    Returns
    -------
    GuardOutcome
        What was yielded.
    """
    before = tree(target.parent)
    opened = open_descriptors()
    with profile_guard(target, DEBUG) as outcome:
        if outcome.held is None:
            assert open_descriptors() == opened, "a refusal holds a descriptor"
    assert open_descriptors() == opened, "a descriptor is left open"
    assert tree(target.parent) == before, "the guard changed the tree"
    return outcome


def _answer(target: Path) -> tuple[Result, Reason | None]:
    """Ask for the guard, and give the result with its reason.

    Returns
    -------
    tuple[Result, Reason | None]
        Both, checked to agree with the held profile.
    """
    outcome = _ask(target)
    assert (outcome.held is None) == (outcome.result is not Result.ACQUIRED), (
        "a held profile goes with acquired, and only with it"
    )
    return outcome.result, outcome.reason


@contextlib.contextmanager
def _child_holding(lock: Path, mode: int) -> cabc.Generator[None]:
    """Lend a child process that holds one lock.

    Yields
    ------
    None
        While the child holds it.
    """
    child = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - this interpreter, a fixed script.
        [sys.executable, "-c", _HOLDER, str(lock), str(mode)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    with child:
        assert child.stdout is not None, "the child has a pipe"
        assert child.stdout.readline() == b"\n", "the child did not take the lock"
        yield


@pytest.mark.parametrize("locks", [REQUIRED, EVERY_LOCK], ids=["two", "three"])
def test_every_lock_present_is_held_exclusively(
    tmp_path: Path, locks: tuple[str, ...]
) -> None:
    """The whole set is held for the block, and nothing after it."""
    profile = make_profile(tmp_path / "target", locks)

    with profile_guard(tmp_path / "target", DEBUG) as outcome:
        assert outcome.held is not None, outcome.reason
        inside = states(profile)
        current = outcome.held.current()

    assert inside == dict.fromkeys(locks, "exclusive"), "not the whole set"
    assert current, "an untouched profile is current"
    assert states(profile) == dict.fromkeys(locks, "free"), "a lock was kept"
    assert not outcome.held.current(), "a closed guard is never current"


def test_the_accepted_file_systems_are_the_ten_of_the_design() -> None:
    """A type added without a decision fails here."""
    ten = b"bcachefs btrfs ext2 ext3 ext4 f2fs overlay tmpfs xfs zfs".split()

    assert frozenset(ten) == ACCEPTED_TYPES, "the accepted types moved"


@pytest.mark.usefixtures("made")
def test_the_locks_are_taken_in_cargos_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The build lock first, the conditional lock last."""
    taken: list[str] = []
    before_call(
        monkeypatch,
        (fcntl, "flock"),
        lambda args: taken.append(str(Path(f"/proc/self/fd/{args[0]}").readlink())),
    )

    with profile_guard(tmp_path / "target", DEBUG):
        pass

    assert [name.rpartition("/")[2] for name in taken] == list(EVERY_LOCK), taken
    assert set(REQUIRED) == CERTIFIED_LOCKS.required, "the certified set moved"
    assert {CONDITIONAL} == CERTIFIED_LOCKS.conditional, "the certified set moved"


@pytest.mark.parametrize("case", CASES["lock_cases"], ids=operator.itemgetter("name"))
def test_the_contract_lock_cases(tmp_path: Path, case: dict) -> None:
    """The guard answers each case of the combined design as it says."""
    make_profile(tmp_path / "target", case["present"])
    expected = case["expected"]

    assert frozenset(case["required"]) == CERTIFIED_LOCKS.required, "another set"
    result = ACQUIRED if expected is None else (Result.UNSUPPORTED, expected)
    assert _answer(tmp_path / "target") == result, case["name"]


@pytest.mark.parametrize("name", EVERY_LOCK)
def test_a_lock_gone_before_opening_is_not_made_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """It was listed: a required one is missing, the other is passed over."""
    profile = make_profile(tmp_path / "target")

    def unlink(args: tuple[object, ...]) -> None:
        """Remove the lock just before it is opened."""
        if args[0] == name:
            (profile / name).unlink()

    before_call(monkeypatch, (os, "open"), unlink)

    with profile_guard(tmp_path / "target", DEBUG) as outcome:
        if name == CONDITIONAL:
            assert outcome.held is not None, outcome.reason
            assert set(outcome.held.locks) == set(REQUIRED), "not the two left"
        else:
            assert (outcome.result, outcome.reason) == MISSING, "not missing"
    assert not (profile / name).exists(), "the guard made a lock file"


@pytest.mark.parametrize("mode", [fcntl.LOCK_SH, fcntl.LOCK_EX], ids=["sh", "ex"])
@pytest.mark.parametrize("name", EVERY_LOCK)
def test_a_lock_held_by_another_process_is_busy_and_frees_the_rest(
    tmp_path: Path, name: str, mode: int
) -> None:
    """Shared or exclusive; the locks taken before it are free in the block."""
    profile = make_profile(tmp_path / "target")

    with _child_holding(profile / name, mode):
        with profile_guard(tmp_path / "target", DEBUG) as outcome:
            others = states(profile)
        answer = (outcome.result, outcome.reason)

    others.pop(name)
    assert answer == BUSY, "not busy"
    assert set(others.values()) == {"free"}, f"still held: {others}"


@pytest.mark.usefixtures("made")
@pytest.mark.parametrize(
    ("number", "answer"),
    [
        (errno.ENOTSUP, NO_FILESYSTEM),
        (errno.EOPNOTSUPP, NO_FILESYSTEM),
        (errno.ENOSYS, NO_FILESYSTEM),
        (errno.ENOLCK, UNKNOWN),
        (errno.EACCES, UNKNOWN),
        (errno.EIO, UNKNOWN),
    ],
    ids=errno.errorcode.get,
)
def test_a_failing_flock_never_passes_for_free(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    number: int,
    answer: tuple[Result, Reason],
) -> None:
    """Unsupported locking is unsupported, and any other error unknown."""
    failing = mock.Mock(side_effect=OSError(number, os.strerror(number)))
    monkeypatch.setattr(fcntl, "flock", failing)

    assert _answer(tmp_path / "target") == answer, errno.errorcode[number]


@pytest.mark.parametrize("name", EVERY_LOCK)
@pytest.mark.parametrize("kind", ["link", "fifo", "directory", "unwritable"])
def test_a_lock_that_cannot_be_opened_as_a_file_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, kind: str
) -> None:
    """A link is not followed, and a FIFO is not waited on."""
    profile = make_profile(tmp_path / "target")
    lock = profile / name
    if kind == "unwritable":
        lock.chmod(0o400)
    else:
        lock.unlink()
        (tmp_path / "elsewhere").write_bytes(b"x")
        {
            "link": lambda: lock.symlink_to(tmp_path / "elsewhere"),
            "fifo": lambda: os.mkfifo(lock),
            "directory": lock.mkdir,
        }[kind]()

    touched: list[str] = []
    before_call(
        monkeypatch,
        (fcntl, "flock"),
        lambda args: touched.append(str(Path(f"/proc/self/fd/{args[0]}").readlink())),
    )

    assert _answer(tmp_path / "target") == UNKNOWN, kind
    assert str(tmp_path / "elsewhere") not in touched, "the link was followed"


@pytest.mark.parametrize(
    ("answer", "types"),
    [
        (ACQUIRED, "bcachefs btrfs ext2 ext3 ext4 f2fs overlay tmpfs xfs zfs"),
        (NO_FILESYSTEM, "nfs nfs4 fuse.sshfs 9p ext4dev"),
    ],
    ids=["accepted", "refused"],
)
def test_only_the_accepted_file_systems_are_guarded(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    answer: tuple[Result, Reason | None],
    types: str,
) -> None:
    """The ten types of design §11.6, and elsewhere a lock may exclude nobody."""
    profile = make_profile(tmp_path / "target")

    for filesystem_type in types.split():
        mounted_as(monkeypatch, profile, filesystem_type)

        assert _answer(tmp_path / "target") == answer, filesystem_type


@pytest.mark.usefixtures("made")
@pytest.mark.parametrize(
    "table", [None, b"", b"cut short", b"1 1 8:1 / /mnt rw - ext4 /dev/sda1 rw\n"]
)
def test_a_mount_that_cannot_be_established_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, table: bytes | None
) -> None:
    """Unreadable, unparsed, or without our mount."""
    written = tmp_path / "mountinfo"
    if table is not None:
        written.write_bytes(table)
    monkeypatch.setattr(atime_mounts, "MOUNTINFO", written)

    assert _answer(tmp_path / "target") == UNKNOWN, repr(table)


@pytest.mark.usefixtures("made")
def test_an_unreadable_descriptor_record_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The mount of the profile is then not known."""
    monkeypatch.setattr(atime_mounts, "FDINFO", tmp_path / "absent")

    assert _answer(tmp_path / "target") == UNKNOWN, "guarded without a mount"


@pytest.mark.parametrize("swapped", ["target", "profile", "triple", "gone"])
def test_a_link_in_place_of_a_directory_is_not_followed(
    tmp_path: Path, swapped: str
) -> None:
    """The link leads to a profile that would otherwise be acquired."""
    make_profile(tmp_path / "other")
    target = tmp_path / "target"
    profile = DEBUG
    match swapped:
        case "target":
            target.symlink_to(tmp_path / "other")
        case "triple":
            target.mkdir()
            (target / "triple").symlink_to(tmp_path / "other")
            profile = "triple" / DEBUG
        case "profile":
            target.mkdir()
            (target / "debug").symlink_to(tmp_path / "other" / "debug")

    with profile_guard(target, profile) as outcome:
        assert (outcome.result, outcome.reason) == UNKNOWN, swapped
        assert set(states(tmp_path / "other/debug").values()) == {"free"}, swapped


def test_a_profile_on_another_device_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A mount at a component is not descended into."""
    profile = make_profile(tmp_path / "target")
    real = os.fstat

    def moved(descriptor: int) -> os.stat_result:
        """Report the profile as on another device.

        Returns
        -------
        os.stat_result
            The status, changed for the profile only.
        """
        status = real(descriptor)
        if Path(f"/proc/self/fd/{descriptor}").readlink() != profile:
            return status
        fields = list(status)
        fields[2] += 1
        return os.stat_result(fields)

    monkeypatch.setattr(anchored.os, "fstat", moved)

    with profile_guard(tmp_path / "target", DEBUG) as outcome:
        assert (outcome.result, outcome.reason) == UNKNOWN, "a mount was entered"


@pytest.mark.usefixtures("made")
@pytest.mark.parametrize("profile", ["", "..", "debug/../..", "/etc"])
def test_a_profile_outside_the_target_is_refused(tmp_path: Path, profile: str) -> None:
    """It is the caller's mistake, not a state of the file system."""
    guard = profile_guard(tmp_path / "target", DEBUG.__class__(profile))

    with pytest.raises(ValueError, match="below"):
        guard.__enter__()


def test_removing_the_whole_profile_ends_currency(tmp_path: Path) -> None:
    """As ``cargo clean`` does, without taking a lock."""
    profile = make_profile(tmp_path / "target")

    with profile_guard(tmp_path / "target", DEBUG) as outcome:
        assert outcome.held is not None, outcome.reason
        shutil.rmtree(profile)

        assert not outcome.held.current(), "current without its locks"
