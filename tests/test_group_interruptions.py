"""Interrupt real group attempts and observe the guards at warning delivery."""

import dataclasses
import os
import typing as typ

import pytest
from conftest import InactiveBuilds, RecordingSink, synthetic_identity
from profile_guard_support import REQUIRED, states
from test_artefact_preview import OLD, _sweep, _target, make_group
from test_combined_reclamation import _intact
from test_group_events import BrokenFinish

from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.observability import EventEmitter
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.lease_handle import Lease

pytestmark = pytest.mark.usefixtures("isolate_xdg")


@dataclasses.dataclass(slots=True)
class WarningProbe:
    """Observe actual lock availability even if warning failures are suppressed."""

    registry: LeaseRegistry
    target: Path
    messages: list[str] = dataclasses.field(default_factory=list)
    released: list[bool] = dataclasses.field(default_factory=list)

    def warn(self, message: str) -> None:
        """Try the managed writer lease and inspect every required profile lock."""
        self.messages.append(message)
        status, lease = self.registry.acquire_shared(self.target, wait=False)
        if lease is not None:
            lease.release()
        locks = states(self.target / "debug")
        self.released.append(
            status is LeaseStatus.ACQUIRED
            and lease is not None
            and locks == dict.fromkeys(REQUIRED, "free")
        )

    def check(self, groups: str, paths: int) -> None:
        """Require one bounded warning with the exact observed prefix."""
        assert self.released == [True], self.released
        assert self.messages == [
            (
                "Warning: artefact cleanup interrupted on this filesystem. "
                f"Recorded groups: {groups}. Member paths removed: {paths}."
            )
        ], self.messages


def _two_units(tmp_path: Path) -> tuple[Path, Path, str, str]:
    """Give each unit its own retained target and old group.

    Returns
    -------
    tuple
        The two targets and their distinct group hashes in age order.
    """
    first = _target(tmp_path, "first")
    second = _target(tmp_path, "second")
    return first, second, make_group(first, "a"), make_group(second, "b", OLD + 1)


@pytest.mark.parametrize("sink", ["working", "broken"])
def test_only_the_interrupted_filesystem_reports_progress(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sink: str
) -> None:
    """A partial unlink on the second logical mount excludes earlier successes."""
    telemetry = RecordingSink()
    first, last, done, current = _two_units(tmp_path)
    make_group(last, "c", OLD + 10)
    probe = WarningProbe(LeaseRegistry(tmp_path / "leases"), last)
    cancelled = KeyboardInterrupt()
    unlink = os.unlink

    def interrupt(name: str, *, dir_fd: int | None = None) -> None:
        """Stop immediately after the second filesystem loses its output."""
        unlink(name, dir_fd=dir_fd)
        if dir_fd is not None and name == f"libp-{current}.rlib":
            raise cancelled

    def warn(message: str) -> None:
        """Deliver progress, optionally failing during the original unwinding.

        Raises
        ------
        RuntimeError
            For the broken sink case.
        """
        probe.warn(message)
        if sink == "broken":
            msg = "warning failed"
            raise RuntimeError(msg)

    with monkeypatch.context() as fault:
        fault.setattr(os, "unlink", interrupt)
        with pytest.raises(KeyboardInterrupt) as raised:
            _sweep(
                tmp_path,
                dry_run=False,
                prune_groups=True,
                warn=warn,
                events=EventEmitter(sink=telemetry),
                identity_getter=lambda path: synthetic_identity(path.parent),
                lease_guard=probe.registry,
                monotonic=lambda: 0.0,
            )
    assert raised.value is cancelled, "secondary error replaced cancellation"
    assert not (first / f"debug/.fingerprint/p-{done}").exists(), first
    assert not (last / f"debug/deps/libp-{current}.rlib").exists(), last
    for name in ("lib-p", "lib-p.json"):
        assert (last / f"debug/.fingerprint/p-{current}" / name).is_file(), name
    _intact(last, "c")
    probe.check("0 completed, 1 failed, 0 preserved", 1)
    _check_interrupted_events(telemetry)


def _check_interrupted_events(telemetry: RecordingSink) -> None:
    """Finish each filesystem with only its own reported prefix."""
    success, interrupted = [
        r
        for r in telemetry.records
        if r["operation"] == "artefact_deletion" and r["lifecycle"] == "finish"
    ]
    assert success["outcome"] == "completed", success
    assert success["groups_completed"] == 1, success
    assert interrupted["outcome"] == "failed", interrupted
    assert interrupted["groups_completed"] == interrupted["groups_preserved"] == 0, (
        interrupted
    )
    assert interrupted["groups_failed"] == interrupted["completed_member_paths"] == 1, (
        interrupted
    )


def test_guard_inspection_cancelled_before_any_unlink(tmp_path: Path) -> None:
    """The cancelled position alone is known, even with a pending follower."""
    target = _target(tmp_path, "one")
    make_group(target, "a")
    make_group(target, "b", OLD + 10)
    probe = WarningProbe(LeaseRegistry(tmp_path / "leases"), target)

    def cancel() -> InactiveBuilds:
        """Interrupt the fresh build inspection under both real guards.

        Returns
        -------
        InactiveBuilds
            A free detector for the initial planning inspection.

        Raises
        ------
        KeyboardInterrupt
            On reaching the guarded inspection.
        """
        locks = states(target / "debug")
        if locks == dict.fromkeys(REQUIRED, "free"):
            return InactiveBuilds()
        assert locks == dict.fromkeys(REQUIRED, "exclusive"), locks
        status, lease = probe.registry.acquire_shared(target, wait=False)
        if lease is not None:
            lease.release()
        assert status is LeaseStatus.BUSY, status
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        _sweep(
            tmp_path,
            dry_run=False,
            prune_groups=True,
            warn=probe.warn,
            lease_guard=probe.registry,
            detector_factory=cancel,
            monotonic=lambda: 0.0,
        )
    _intact(target, "a")
    _intact(target, "b")
    probe.check("0 completed, 0 failed, 1 preserved", 0)


def interrupt_release(
    probe: WarningProbe, monkeypatch: pytest.MonkeyPatch, failure: BaseException
) -> None:
    """Make the real registry release the lease before the scripted failure."""
    acquire = probe.registry.try_exclusive

    def arm(path: Path) -> tuple[LeaseStatus, Lease | None]:
        """Attach the fault to the real first exclusive handle.

        Returns
        -------
        tuple
            The actual registry result.
        """
        assert path == probe.target, path
        status, lease = acquire(path)
        assert lease is not None, status
        release = lease.on_release
        assert release is not None, "registry release callback missing"

        def fail() -> None:
            """Invalidate the real lock table before delivering the fault."""
            release()
            raise failure

        lease.on_release = fail
        return status, lease

    monkeypatch.setattr(probe.registry, "try_exclusive", arm)


def test_release_failure_between_batches_keeps_the_completed_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Count the three files and the owned directory before the second batch."""
    first, pending, unit, _ = _two_units(tmp_path)
    probe = WarningProbe(LeaseRegistry(tmp_path / "leases"), first)
    failure = RuntimeError("outer release failed")
    interrupt_release(probe, monkeypatch, failure)
    with pytest.raises(RuntimeError, match="outer release failed") as raised:
        _sweep(
            tmp_path,
            dry_run=False,
            prune_groups=True,
            warn=probe.warn,
            lease_guard=probe.registry,
            monotonic=lambda: 0.0,
        )
    assert raised.value is failure, "lost the release error"
    assert not (first / f"debug/.fingerprint/p-{unit}").exists(), first
    assert not (first / f"debug/deps/libp-{unit}.rlib").exists(), first
    _intact(pending, "b")
    probe.check("1 completed, 0 failed, 0 preserved", 4)


def test_finish_cancellation_reports_confirmed_progress(tmp_path: Path) -> None:
    """A sink can fail after all deletions, before CLI summary delivery."""
    target = _target(tmp_path, "completed")
    unit = make_group(target)
    probe = WarningProbe(LeaseRegistry(tmp_path / "leases"), target)
    cancelled = KeyboardInterrupt()

    sink = BrokenFinish("artefact_deletion", cancelled)
    with pytest.raises(KeyboardInterrupt) as raised:
        _sweep(
            tmp_path,
            dry_run=False,
            prune_groups=True,
            warn=probe.warn,
            events=EventEmitter(sink=sink),
            lease_guard=probe.registry,
        )
    assert raised.value is cancelled, "finish lost the original exception"
    assert not (target / f"debug/.fingerprint/p-{unit}").exists(), target
    probe.check("1 completed, 0 failed, 0 preserved", 4)
    finishes = [
        r
        for r in sink.records
        if r["operation"] == "artefact_deletion" and r["lifecycle"] == "finish"
    ]
    assert len(finishes) == 1, finishes
