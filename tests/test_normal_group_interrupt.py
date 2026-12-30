"""Observe the real normal group callback across interruptions and release."""

import contextlib
import dataclasses
import os
import typing as typ
from unittest import mock

import pytest
from conftest import synthetic_identity
from profile_guard_support import REQUIRED, states
from test_artefact_preview import _sweep, _target, make_group

from rust_cleanup import sweep
from rust_cleanup.group_execution import GroupPorts
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

    from rust_cleanup.artefact_contracts import GroupDisposition
    from rust_cleanup.group_attempt import AttemptPorts
    from rust_cleanup.lease_handle import Lease
    from rust_cleanup.profile_guard import GuardOutcome

pytestmark = pytest.mark.usefixtures("isolate_xdg")


class Interrupted(typ.NamedTuple):
    """Operation to interrupt, confirmed count and independent disk loss."""

    point: str
    confirmed: int
    absent: int
    fail_release: bool = False


def _observe(
    ports: AttemptPorts,
    records: list[GroupDisposition],
    trial: Interrupted,
    stop: BaseException,
) -> AttemptPorts:
    """Observe actual callback input and interrupt selected guard boundaries.

    Returns
    -------
    AttemptPorts
        Ports retaining the real registry, guard and recording callback.
    """

    def record(result: GroupDisposition) -> None:
        """Capture progress before the measurement can fail."""
        records.append(result)
        ports.record(result)

    @contextlib.contextmanager
    def guard(target: Path, profile: PurePosixPath) -> cabc.Generator[GuardOutcome]:
        """Interrupt the real inner release only after closing the handles.

        Yields
        ------
        GuardOutcome
            The production guard outcome.

        Raises
        ------
        RuntimeError
            After the real guard unwinds an interrupted attempt.
        """
        try:
            with ports.guard(target, profile) as held:
                yield held
        except BaseException as original:
            if trial.fail_release:
                raise RuntimeError from original
            raise
        if trial.point == "release":
            raise stop

    if trial.point == "entry":
        ports = dataclasses.replace(ports, remove=mock.Mock(side_effect=stop))
    return dataclasses.replace(ports, record=record, guard=guard)


def _inject(
    patch: pytest.MonkeyPatch, trial: Interrupted, stop: BaseException, unit: str
) -> None:
    """Stop at the remover boundary or one named real operation."""
    if trial.point == "entry":
        return
    operation = "rmdir" if trial.point == "directory" else "unlink"
    real = getattr(os, operation)
    chosen = {
        "directory": f"p-{unit}",
        "second": "lib-p",
        "before": f"libp-{unit}.rlib",
        "after": f"libp-{unit}.rlib",
    }.get(trial.point)

    def interrupt(name: str, *, dir_fd: int | None = None) -> None:
        """Raise at the specified call, passing through unrelated operations."""
        hit = dir_fd is not None and name == chosen
        if hit and trial.point in {"before", "second"}:
            raise stop
        real(name, dir_fd=dir_fd)
        if hit:
            raise stop

    patch.setattr(os, operation, interrupt)


@pytest.mark.parametrize(
    "trial",
    [
        Interrupted("entry", 0, 0),
        Interrupted("before", 0, 0),
        Interrupted("after", 0, 1),
        Interrupted("second", 1, 1),
        Interrupted("directory", 3, 4),
        Interrupted("release", 3, 4),
    ],
)
@pytest.mark.parametrize(
    "secondary", ["none", "refresh", "outer", "inner", "receipt", "warning"]
)
def test_interrupted_measurement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, trial: Interrupted, secondary: str
) -> None:
    """Neither refresh nor release can replace the original interruption."""
    target = _target(tmp_path, "kept")
    unit = make_group(target)
    stop = KeyboardInterrupt()
    records = []
    registry = LeaseRegistry(tmp_path / "leases")
    readings = mock.Mock(
        side_effect=[10.0, RuntimeError() if secondary == "refresh" else 9.0]
    )

    with monkeypatch.context() as patch:
        bind = GroupPorts.bind
        patch.setattr(
            GroupPorts,
            "bind",
            lambda *args: _observe(
                bind(*args),
                records,
                trial._replace(fail_release=secondary == "inner"),
                stop,
            ),
        )
        _inject(patch, trial, stop, unit)
        receipt = mock.Mock(side_effect=RuntimeError("receipt"))
        if secondary == "receipt":
            patch.setattr(sweep, "record_receipts", receipt)
        if secondary == "warning":
            _unread(patch, target)
        if secondary == "outer":
            _fail_outer(patch, registry)
        with pytest.raises(KeyboardInterrupt) as raised:
            _sweep(
                tmp_path,
                dry_run=False,
                prune_groups=True,
                lease_guard=registry,
                usage_getter=readings,
                warn=mock.Mock(side_effect=RuntimeError("warning")),
                monotonic=lambda: 0.0,
            )
    assert receipt.call_count == int(secondary == "receipt"), "receipt count"
    assert raised.value is stop, "lost primary"
    if secondary == "receipt":
        _check_receipt(tmp_path, receipt, stop)
    assert readings.call_count == 2, "lost or repeated refresh"
    _check_notes(stop, trial, secondary)
    _check(target, registry, records, trial)


def _check_notes(stop: KeyboardInterrupt, trial: Interrupted, secondary: str) -> None:
    """Only failures following the interruption contribute bounded notes."""
    operations = {
        "refresh": "Group recording",
        "outer": "Group lease release",
        "inner": "Profile guard release",
        "receipt": "Receipt recording",
        "warning": "Unread warning",
    }
    expected = []
    if secondary != "none" and (secondary, trial.point) != ("inner", "release"):
        expected.append(f"{operations[secondary]} also failed (RuntimeError)")
    assert getattr(stop, "__notes__", []) == expected, secondary


def _fail_outer(patch: pytest.MonkeyPatch, registry: LeaseRegistry) -> None:
    """Propagate a release failure after the original holder has closed."""
    acquire = registry.try_exclusive

    def arm(path: Path) -> tuple[LeaseStatus, Lease | None]:
        """Attach failure only to the actual exclusive holder.

        Returns
        -------
        tuple
            The real acquisition status and lease.
        """
        status, lease = acquire(path)
        assert lease is not None, status
        release = lease.on_release
        assert release is not None, "missing release"

        def fail() -> None:
            """Close the real handle first.

            Raises
            ------
            RuntimeError
                After the lease is released.
            """
            release()
            raise RuntimeError

        lease.on_release = fail
        return status, lease

    patch.setattr(registry, "try_exclusive", arm)


def _check(
    target: Path,
    registry: LeaseRegistry,
    records: list[GroupDisposition],
    trial: Interrupted,
) -> None:
    """Verify both releases and compare confirmed and actual prefixes separately."""
    assert states(target / "debug") == dict.fromkeys(REQUIRED, "free"), "inner"
    status, shared = registry.acquire_shared(target, wait=False)
    if shared is not None:
        shared.release()
    assert status is LeaseStatus.ACQUIRED, "outer"
    (record,) = records
    assert (record.state, record.reason) == ("failed", "cancelled"), record
    _check_effects(target, record, trial)


def _check_effects(target: Path, record: GroupDisposition, trial: Interrupted) -> None:
    """Compare the independently expected physical and confirmed prefixes."""
    fingerprint = target / "debug/.fingerprint" / ("p-" + "a" * 16)
    output = target / "debug/deps" / ("libp-" + "a" * 16 + ".rlib")
    paths = (output, fingerprint / "lib-p", fingerprint / "lib-p.json", fingerprint)
    assert [p.exists() for p in paths] == [i >= trial.absent for i in range(4)], trial
    assert record.completed_members == tuple(
        p.relative_to(target) for p in paths[: trial.confirmed]
    ), record


def _check_receipt(tmp_path: Path, receipt: mock.Mock, stop: KeyboardInterrupt) -> None:
    """Check the interrupted filesystem and its last observed usage."""
    _, diagnostics = receipt.call_args.args
    assert diagnostics.identity == synthetic_identity(tmp_path), diagnostics
    assert (diagnostics.usage_before, diagnostics.usage_after) == (10.0, 9.0), (
        diagnostics
    )
    assert diagnostics.deleted == diagnostics.failed == 0, diagnostics
    assert stop.__notes__ == ["Receipt recording also failed (RuntimeError)"], stop


def _unread(patch: pytest.MonkeyPatch, target: Path) -> None:
    """Supply one missed discovery record to the actual final warning path."""
    unread = sweep.UnreadEvidence()
    unread(target, target / "unknown")
    patch.setattr(sweep, "UnreadEvidence", lambda: unread)


@pytest.mark.parametrize("combined", [False, True])
@pytest.mark.parametrize("ambient", [False, True])
@pytest.mark.parametrize("boundary", ["receipt", "warning"])
def test_reporting_failure_without_primary(
    tmp_path: Path, boundary: str, *, combined: bool, ambient: bool
) -> None:
    """An error handled by the caller cannot absorb a new reporting failure."""
    target = _target(tmp_path, "kept")
    make_group(target)
    failure = RuntimeError(boundary)
    failing_sink = mock.Mock(side_effect=failure)

    def run() -> None:
        """Require the exact reporting exception to escape the sweep."""
        with pytest.raises(RuntimeError, match=boundary) as caught:
            _sweep(
                tmp_path,
                dry_run=False,
                prune_groups=combined,
                lease_guard=LeaseRegistry(tmp_path / "leases"),
                monotonic=lambda: 0.0,
                warn=failing_sink if boundary == "warning" else None,
            )
        assert caught.value is failure, "lost reporting exception"

    with pytest.MonkeyPatch.context() as patch:
        if boundary == "receipt":
            patch.setattr(sweep, "record_receipts", failing_sink)
        else:
            _unread(patch, target)
        if ambient:
            try:
                (tmp_path / "missing").stat()
            except FileNotFoundError:
                run()
        else:
            run()
    failing_sink.assert_called_once()
