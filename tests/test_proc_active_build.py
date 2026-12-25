"""Contracts for the ``/proc`` process snapshot behind active-build protection.

The detector decides whether a target is protected by a running build, so these
tests pin the cases that decide safety: an uninspectable process
table protects rather than aborts the sweep, recognition is limited to build
executables, and protection is scoped to the worktree a build actually holds.

What a recognized process names as its output is a contract of its own;
:mod:`test_proc_named_outputs` holds it.
"""

import typing as typ

import pytest
from conftest import make_target
from proc_support import PROCESS_ID, ProcessSpec, write_proc_process

from rust_cleanup.active_build import (
    BuildStatus,
    ProcActiveBuildDetector,
    ProcInspectionError,
)
from rust_cleanup.errors import CleanupError

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_proc_inspection_error_is_a_cleanup_error() -> None:
    """Callers can catch inspection failures as ordinary cleanup failures."""
    assert issubclass(ProcInspectionError, CleanupError), "error hierarchy changed"


def _assert_uncertain(tmp_path: Path, proc_root: Path, fact: str) -> None:
    """Assert that ``proc_root`` protects a target because it is uncertain.

    Parameters
    ----------
    tmp_path : Path
        Directory the protected target is created under.
    proc_root : Path
        Synthetic process table the detector snapshots.
    fact : str
        Human-readable fact the uncertainty is attributed to.
    """
    target = make_target(tmp_path, "stale", 1)
    detector = ProcActiveBuildDetector.snapshot(proc_root)

    assert detector.uncertain, f"{fact} was reported as certain"
    assert detector.detect(target) is BuildStatus.UNCERTAIN, f"{fact} allowed deletion"


def test_unreadable_proc_root_protects_every_target(tmp_path: Path) -> None:
    """An unreadable process table is uncertain and therefore protective."""
    _assert_uncertain(tmp_path, tmp_path / "missing-proc", "unreadable process table")


def test_unreadable_process_entry_is_treated_as_uncertain(tmp_path: Path) -> None:
    """A process that cannot be inspected protects rather than crashes."""
    proc_root = tmp_path / "proc"
    (proc_root / "123" / "comm").mkdir(parents=True)

    _assert_uncertain(tmp_path, proc_root, "uninspectable process")


@pytest.mark.parametrize(
    ("name", "status"),
    [
        pytest.param(b"x" * 14 + b"\xc3", BuildStatus.FREE, id="other"),
        pytest.param(b"cargo-abcdefgh\xc3", BuildStatus.ACTIVE, id="build"),
        pytest.param(b"rustc\xff", BuildStatus.FREE, id="not-the-name"),
    ],
)
def test_a_name_cut_inside_a_character_is_read(
    tmp_path: Path, name: bytes, status: BuildStatus
) -> None:
    """``comm`` is cut at 15 bytes, which can leave a name that is not UTF-8.

    Build names are ASCII, so bytes that do not decode are never part of one,
    and such a name is judged by the rest of it instead of leaving every target
    uncertain for as long as its process lives.
    """
    target = make_target(tmp_path, "crate", 1)
    write_proc_process(tmp_path / "proc", target.parent, ProcessSpec("cargo"))
    (tmp_path / "proc" / PROCESS_ID / "comm").write_bytes(name + b"\n")

    detector = ProcActiveBuildDetector.snapshot(tmp_path / "proc")

    assert detector.detect(target) is status, f"{name!r} was misjudged"


def test_a_live_process_with_a_deleted_cwd_is_uncertain(tmp_path: Path) -> None:
    """A live build whose working directory is gone still protects its output.

    ``cmdline`` is read before ``cwd``, so a process that is still running is
    not mistaken for one that exited. The named output cannot be resolved, so
    the detector reports uncertainty and the candidate is preserved.
    """
    proc_root = tmp_path / "proc"
    process = proc_root / "123"
    process.mkdir(parents=True)
    (process / "comm").write_text("cargo\n", encoding="utf-8")
    (process / "cmdline").write_bytes(b"cargo\x00build\x00")
    (process / "environ").write_bytes(b"CARGO_TARGET_DIR=/gone/output\x00")
    (process / "cwd").symlink_to(tmp_path / "gone", target_is_directory=True)

    _assert_uncertain(
        tmp_path, proc_root, "a live process with a deleted working directory"
    )


def _assert_protection(tmp_path: Path, command: str, *, protects: bool) -> None:
    """Assert whether ``command`` protects the target it is working in.

    Parameters
    ----------
    tmp_path : Path
        Isolated temporary directory provided by pytest.
    command : str
        Executable name written into the synthetic process table.
    protects : bool
        Whether the executable must protect its target.
    """
    target = make_target(tmp_path, "crate", 1)
    write_proc_process(tmp_path / "proc", target.parent, ProcessSpec(command))
    detector = ProcActiveBuildDetector.snapshot(tmp_path / "proc")

    expected = BuildStatus.ACTIVE if protects else BuildStatus.FREE
    assert detector.detect(target) is expected, (
        f"{command} protection was not {protects}"
    )


@pytest.mark.parametrize(
    "command",
    [
        "cargo",
        "Cargo",
        "cargo-nextest",
        "rustc",
        "rustc-1.79",
        "rustdoc",
        "rust-lld",
        "ld.lld",
        "cc",
        "g++",
        "kani-0.1",
        "verus",
    ],
)
def test_proc_detector_recognizes_build_processes(tmp_path: Path, command: str) -> None:
    """Every build executable shape protects a target it is working in."""
    _assert_protection(tmp_path, command, protects=True)


@pytest.mark.parametrize(
    "command", ["python3", "node", "ls", "ldconfig", "rust-analyzer"]
)
def test_proc_detector_ignores_unrelated_processes(
    tmp_path: Path, command: str
) -> None:
    """An unrelated process working in a target does not protect it forever."""
    _assert_protection(tmp_path, command, protects=False)


def test_proc_detector_only_protects_the_process_worktree(tmp_path: Path) -> None:
    """A build in one worktree never protects a sibling worktree's target."""
    worktrees = tmp_path / "repos" / "example" / "worktrees"
    busy = make_target(worktrees / "busy", "crate", 1)
    idle = make_target(worktrees / "idle", "crate", 1)
    write_proc_process(tmp_path / "proc", busy.parent, ProcessSpec("cargo"))
    detector = ProcActiveBuildDetector.snapshot(tmp_path / "proc")

    assert detector.detect(busy) is BuildStatus.ACTIVE, (
        "busy worktree target was unprotected"
    )
    assert detector.detect(idle) is BuildStatus.FREE, (
        "sibling worktree target was protected"
    )


@pytest.mark.parametrize(
    "protects", [True, False], ids=["in-worktree", "outside-worktree"]
)
def test_proc_detector_scopes_an_absolute_command_path(
    tmp_path: Path, *, protects: bool
) -> None:
    """A build whose command path lies outside a worktree protects it no longer."""
    worktree = tmp_path / "repos" / "example" / "worktrees" / "busy"
    target = make_target(worktree, "crate", 1)
    unrelated = make_target(tmp_path / "unrelated", "crate", 1)
    recorded = target if protects else unrelated
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    write_proc_process(
        tmp_path / "proc",
        elsewhere,
        ProcessSpec("cargo", arguments=(str(recorded / "build.o"),)),
    )
    detector = ProcActiveBuildDetector.snapshot(tmp_path / "proc")

    expected = BuildStatus.ACTIVE if protects else BuildStatus.FREE
    assert detector.detect(target) is expected, (
        f"an absolute command path under {recorded} gave the wrong protection"
    )
