"""Attempts over built targets, with the production guard and second listing.

The remover is a stand-in that notes what it was given: these cases ask only
whether it is reached.
"""

import fcntl
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs a copy of a system program.
import typing as typ

import pytest
import relisting_support as planning
from attempt_support import Disturbed
from attempt_support import attempt as _attempt

from rust_cleanup.artefact_vocabulary import GroupLayout, GroupState
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.atime_mounts import AtimeClass, MountClass
from rust_cleanup.group_attempt import Stops

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.artefact_contracts import ArtefactGroup

LEGACY = f"debug/deps/libp-{planning.HASH}.rlib"


def _used(target: Path) -> None:
    """Move an output's access time, as a read does."""
    path = target / LEGACY
    found = path.stat()
    os.utime(path, ns=(found.st_atime_ns + 1_000_000_000, found.st_mtime_ns))


def _shared(target: Path) -> None:
    """Give a fingerprint file a second name outside the target."""
    record = target / f"debug/.fingerprint/p-{planning.HASH}/lib-p"
    (target.parent / "another-name").hardlink_to(record)


def _nested(target: Path) -> None:
    """Make a unit's directory, deep down, look like a target of its own."""
    deep = target / f"debug/build/p-{planning.HASH}/out/deep"
    (deep / "CACHEDIR.TAG").touch()


@pytest.fixture
def built(tmp_path: Path) -> ArtefactGroup:
    """Write one legacy unit and plan it.

    Returns
    -------
    ArtefactGroup
        The only group.
    """
    target = tmp_path / "target"
    planning.write_unit(target, GroupLayout.LEGACY)
    (group,) = planning.planned(target, planning.invocation())
    return group


def test_an_untouched_group_reaches_removal(built: ArtefactGroup) -> None:
    """The control for every case below."""
    reached: list[object] = []

    assert _attempt(built, reached) == (None, Stops.NOTHING), "not removed"
    assert len(reached) == 1, "the remover was not given the group"


@pytest.mark.parametrize(
    ("disturb", "reason"),
    [
        pytest.param(_used, Reason.REVALIDATION_CHANGED, id="used-since"),
        pytest.param(_shared, Reason.REVALIDATION_CHANGED, id="shared"),
        pytest.param(_nested, Reason.REVALIDATION_CHANGED, id="new-entry"),
    ],
)
def test_a_group_disturbed_since_planning_is_kept(
    built: ArtefactGroup, disturb: cabc.Callable[[Path], None], reason: Reason
) -> None:
    """Each stops nothing: the trouble is the group's own."""
    disturb(built.target)
    reached: list[object] = []

    assert _attempt(built, reached) == (reason, Stops.NOTHING), "not kept"
    assert not reached, "removal was reached"


def test_a_mount_that_stopped_recording_use_stops_the_target(
    built: ArtefactGroup,
) -> None:
    """Planning's classifier said the mount records use; the new one does not."""
    reached: list[object] = []
    disabled = MountClass(AtimeClass.DISABLED, Reason.ATIME_DISABLED)

    found = _attempt(built, reached, Disturbed(atime=disabled))

    assert found == (Reason.ATIME_DISABLED, Stops.TARGET), "not asked afresh"
    assert not reached, "removal was reached"


def test_a_program_running_from_the_profile_stops_it(built: ArtefactGroup) -> None:
    """The production check of running programs, on a real process."""
    program = built.target / "debug" / "program"
    shutil.copy(shutil.which("sleep") or "/bin/sleep", program)
    program.chmod(0o700)
    reached: list[object] = []

    with subprocess.Popen([program, "60"]) as process:  # ruff: ignore[subprocess-without-shell-equals-true] - a fixed path.
        try:
            found = _attempt(built, reached)
        finally:
            process.kill()

    assert found == (Reason.ACTIVE_BUILD, Stops.PROFILE), "the program was unseen"
    assert not reached, "removal was reached"


def test_a_target_exchanged_before_the_guard_is_kept(built: ArtefactGroup) -> None:
    """A copy with the same names, bytes and times is not what was planned."""
    target, aside = built.target, built.target.with_name("planned")
    reached: list[object] = []

    def exchange() -> None:
        """Put a copy where the planned target was."""
        target.rename(aside)
        shutil.copytree(aside, target)

    found = _attempt(built, reached, Disturbed(before_guard=exchange))

    assert found == (Reason.REVALIDATION_CHANGED, Stops.NOTHING), "not noticed"
    assert not reached, "removal was reached"
    assert (target / LEGACY).is_file(), "the copy lost a file"


# What writing one legacy unit leaves below ``debug``, apart from the locks.
FILES = {
    f".fingerprint/p-{planning.HASH}/lib-p",
    f".fingerprint/p-{planning.HASH}/lib-p.json",
    f"deps/libp-{planning.HASH}.rlib",
    f"build/p-{planning.HASH}/out/deep/generated",
    f"native/p-{planning.HASH}",
    f"p-{planning.HASH}.d",
}
DIRECTORIES = {
    f".fingerprint/p-{planning.HASH}",
    f"build/p-{planning.HASH}",
    f"build/p-{planning.HASH}/out",
    f"build/p-{planning.HASH}/out/deep",
}


def _refused(lock: Path) -> bool:
    """Say whether another holder has a lock file locked.

    Returns
    -------
    bool
        Whether taking it now would have to wait.
    """
    with lock.open("rb+") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


def test_the_production_remover_runs_wholly_under_the_guard(
    built: ArtefactGroup, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cargo's lock is refused to anyone else at every unlink and ``rmdir``."""
    lock = built.target / "debug/.cargo-lock"
    held: list[bool] = []
    for name in ("unlink", "rmdir"):
        real = getattr(os, name)

        def watched(
            path: str,
            *,
            dir_fd: int | None = None,
            real: cabc.Callable[..., None] = real,
        ) -> None:
            """Look at the lock, then remove."""
            if dir_fd is not None:
                held.append(_refused(lock))
            real(path, dir_fd=dir_fd)

        monkeypatch.setattr(os, name, watched)
    reached: list[typ.Any] = []

    found = _attempt(built, reached, Disturbed(remove_for_real=True))

    (record,) = reached
    gone = {f"debug/{path}" for path in FILES | DIRECTORIES}
    assert found == (None, Stops.NOTHING), "not completed"
    assert record.state is GroupState.COMPLETED, "not completed"
    assert {path.as_posix() for path in record.completed_members} == gone, "members"
    assert held == [True] * len(gone), "something went without the guard"
    assert not any((built.target / path).exists() for path in gone), "left behind"
    assert lock.is_file(), "a lock file was removed"


def test_a_target_root_made_above_the_members_keeps_the_group_alone(
    built: ArtefactGroup,
) -> None:
    """A reason of the group's own, found by the second listing."""
    (built.target / "debug/deps/.rustc_info.json").touch()
    reached: list[object] = []

    found = _attempt(built, reached)

    assert found == (Reason.NESTED_TARGET_ROOT, Stops.NOTHING), "stops too much"
    assert not reached, "removal was reached"
