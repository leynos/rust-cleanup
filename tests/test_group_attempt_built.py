"""Attempts over built targets, with the production guard and second listing.

The remover is a stand-in that notes what it was given: these cases ask only
whether it is reached.
"""

import fcntl
import os
import selectors
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs a copy of a system program.
import time
import typing as typ
from pathlib import Path

import pytest
import relisting_support as planning
from attempt_support import Disturbed, marked
from attempt_support import attempt as _attempt

from rust_cleanup.artefact_vocabulary import GroupLayout, GroupState
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.atime_mounts import AtimeClass, MountClass
from rust_cleanup.group_attempt import Stops

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_contracts import ArtefactGroup

LEGACY = f"debug/deps/libp-{planning.HASH}.rlib"
RECORD = f"debug/.fingerprint/p-{planning.HASH}/lib-p"


def _used(target: Path) -> None:
    """Move the fingerprint record's access time, as a read does."""
    path = target / RECORD
    found = path.stat()
    os.utime(path, ns=(found.st_atime_ns + 1_000_000_000, found.st_mtime_ns))


def _shared(target: Path) -> None:
    """Give a fingerprint file a second name outside the target.

    Only the change time shows a new name to the digest, and it is stamped by
    the tick: stamp it again until it has moved from the planned one.
    """
    record = target / RECORD
    before = record.stat()
    (target.parent / "another-name").hardlink_to(record)
    deadline = time.monotonic() + 5
    while record.stat().st_ctime_ns == before.st_ctime_ns:
        assert time.monotonic() < deadline, "the change time never moved"
        record.chmod(before.st_mode)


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


def _as_planned(group: ArtefactGroup) -> ArtefactGroup:
    """Keep the plan made before the disturbance.

    Returns
    -------
    ArtefactGroup
        The group unchanged.
    """
    return group


@pytest.mark.parametrize(
    ("disturb", "plan", "reason"),
    [
        (_used, _as_planned, Reason.REVALIDATION_CHANGED),
        (_shared, _as_planned, Reason.REVALIDATION_CHANGED),
        (_nested, _as_planned, Reason.REVALIDATION_CHANGED),
        # A target's marker above the members, in a directory they share.
        (
            lambda target: marked(target / "debug/deps"),
            _as_planned,
            Reason.NESTED_TARGET_ROOT,
        ),
        # Listed as it is now: the digest agrees and the second listing's rule
        # decides.
        (_nested, planning.as_listed, Reason.NESTED_TARGET_ROOT),
        (_shared, planning.as_listed, Reason.SHARED_FINGERPRINT),
    ],
    ids=[
        "used-since",
        "shared",
        "new-entry",
        "marker-above",
        "nested-listed",
        "shared-listed",
    ],
)
def test_the_groups_own_trouble_keeps_it_alone(
    built: ArtefactGroup,
    disturb: cabc.Callable[[Path], None],
    plan: cabc.Callable[[ArtefactGroup], ArtefactGroup],
    reason: Reason,
) -> None:
    """Each stops nothing: the other groups are not at fault."""
    disturb(built.target)
    reached: list[object] = []

    found = _attempt(plan(built), reached)

    assert found == (reason, Stops.NOTHING), "not the group's own reason"
    assert not reached, "removal was reached"


@pytest.mark.parametrize(
    ("mount", "reason"),
    [
        (MountClass(AtimeClass.DISABLED, Reason.ATIME_DISABLED), Reason.ATIME_DISABLED),
        (MountClass(AtimeClass.DISABLED), Reason.ATIME_DISABLED),
        (MountClass(AtimeClass.UNAVAILABLE), Reason.ATIME_UNREADABLE),
        (MountClass(AtimeClass.STRICT, Reason.ATIME_OVERLAY), Reason.ATIME_OVERLAY),
    ],
)
def test_a_mount_that_stopped_recording_use_stops_the_target(
    built: ArtefactGroup, mount: MountClass, reason: Reason
) -> None:
    """The fresh classification and any explicit reason can veto the plan."""
    reached: list[object] = []

    found = _attempt(built, reached, Disturbed(atime=mount))

    assert found == (reason, Stops.TARGET), "not asked afresh"
    assert not reached, "removal was reached"


def _while_running(
    program: Path, group: ArtefactGroup, reached: list[object]
) -> tuple[Reason | None, Stops]:
    """Attempt a group while a program runs from the path given.

    Returns
    -------
    tuple[PreservationReason | None, Stops]
        What the attempt gave.
    """
    shutil.copy("/bin/sh", program)
    program.chmod(0o700)
    # Both commands are shell built-ins. The child stays in the copied
    # executable while its private stdin remains open and empty.
    with subprocess.Popen(
        ["/bin/sh", "-c", "printf R; read -r line"],
        executable=program,
        env={},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as process:
        try:
            assert process.stdout is not None, "missing readiness pipe"
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                assert selector.select(5), "program did not signal readiness"
                assert process.stdout.read(1) == b"R", "program did not start"
            link = Path(f"/proc/{process.pid}/exe")
            assert link.samefile(program), "the copy is not running"
            found = _attempt(group, reached)
            assert process.poll() is None, "program exited during inspection"
            assert link.samefile(program), "the program changed during inspection"
            return found
        finally:
            process.kill()


def test_a_program_running_from_the_profile_stops_the_target(
    built: ArtefactGroup,
) -> None:
    """The production check of running programs, on a real process."""
    reached: list[object] = []

    found = _while_running(built.target / "debug/program", built, reached)

    assert found == (Reason.ACTIVE_BUILD, Stops.TARGET), "the program was unseen"
    assert not reached, "removal was reached"


def test_a_cross_builds_script_keeps_the_triples_profile(tmp_path: Path) -> None:
    """A build for a triple runs its build script from the host's profile."""
    target, triple = tmp_path / "target", "riscv64gc-unknown-linux-gnu"
    planning.write_unit(target, GroupLayout.LEGACY, f"{triple}/debug")
    (group,) = planning.planned(target, planning.invocation())
    script = target / f"debug/build/p-{planning.HASH}/build-script-build"
    reached: list[object] = []
    script.parent.mkdir(parents=True)

    found = _while_running(script, group, reached)

    assert group.profile.as_posix() == f"{triple}/debug", "another profile"
    assert found == (Reason.ACTIVE_BUILD, Stops.TARGET), "the script was unseen"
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
