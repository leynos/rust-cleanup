"""Shared helpers and isolation fixtures for the rust_cleanup test suite.

Keeping the telemetry recorder and the injected-run builders in one module
avoids copy-pasting the same test scaffolding into every test module in this
package.
"""

import contextlib
import json
import logging
import os
import typing as typ
from unittest import mock

import pytest
from lease_support import granted_leases

from rust_cleanup import CACHEDIR_TAG, CleanupOutcome, CleanupRun, cli
from rust_cleanup.active_build import BuildStatus
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.observability import EVENT_PREFIX, EventEmitter
from rust_cleanup.pressure import FilesystemIdentity

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.active_build import ActiveBuildDetector
    from rust_cleanup.artefact_inventory import MountLookup
    from rust_cleanup.cargo_locks import LockProbe
    from rust_cleanup.config import CleanupConfig
    from rust_cleanup.discovery import FallbackChecker
    from rust_cleanup.filesystem import DirectoryDeleter
    from rust_cleanup.provenance_store import ProvenanceStore
    from rust_cleanup.receipts import ReceiptPort
    from rust_cleanup.reclaim import (
        ActivityGetter,
        EvidenceChecker,
        FileIdentityGetter,
        LeaseGuard,
        ScopeResolver,
    )
    from rust_cleanup.state import StateStore
    from rust_cleanup.timing import Monotonic

_LOGGER_NAME = "rust_cleanup"


# The scan-root, XDG, metrics, and refusal arrangements live in support modules
# so no suite can fork them, and are registered here because pytest only
# discovers fixtures declared in ``conftest.py`` or a plugin. ``isolation_support``
# gives every test a private XDG state and runtime directory as an autouse
# fixture, so a test never inherits the host's lease registry.
pytest_plugins = [
    "cli_support",
    "cmd_mox.pytest_plugin",
    "custody_support",
    "isolation_support",
    "metrics_support",
    "hypothesis_support",
    "refusal_support",
    "scan_root_support",
    "xdg_support",
]

# What a scripted advisory lock yields: this run holds the lock, so the sweep
# below it proceeds. Named rather than passed as a bare literal so the intent
# is visible at the call site.
_UNCONTENDED_LOCK = True


@pytest.fixture(autouse=True)
def _restore_package_logging() -> cabc.Iterator[None]:
    """Restore rust_cleanup logging state so command-line tests stay isolated.

    ``configure_logging`` intentionally rewires the package logger for a real
    invocation. Tests must not inherit a handler bound to a capture stream that
    the harness has already closed.

    Yields
    ------
    None
        Control to the test; handlers, level, and propagation are restored
        afterwards.
    """
    logger = logging.getLogger(_LOGGER_NAME)
    handlers = logger.handlers[:]
    level = logger.level
    propagate = logger.propagate
    yield
    logger.handlers[:] = handlers
    logger.setLevel(level)
    logger.propagate = propagate


class RecordingSink:
    """Capture emitted telemetry records for boundary assertions.

    Attributes
    ----------
    records : list[dict[str, object]]
        Every captured telemetry mapping, in emission order.
    """

    def __init__(self) -> None:
        """Start with no captured records."""
        self.records: list[dict[str, object]] = []

    def emit(self, record: cabc.Mapping[str, object]) -> None:
        """Capture one bounded telemetry mapping.

        Parameters
        ----------
        record : collections.abc.Mapping[str, object]
            Telemetry mapping copied into ``records``.
        """
        self.records.append(dict(record))

    def boundaries(self) -> set[tuple[str, str]]:
        """Return the observed ``(operation, lifecycle)`` pairs.

        Returns
        -------
        set[tuple[str, str]]
            Every captured operation paired with its lifecycle stage.
        """
        return {
            (str(record["operation"]), str(record["lifecycle"]))
            for record in self.records
        }

    def for_operation(self, operation: str) -> list[dict[str, object]]:
        """Return every captured record for one operation.

        Parameters
        ----------
        operation : str
            Operation name whose captured records are returned.

        Returns
        -------
        list[dict[str, object]]
            Captured records for ``operation`` in emission order.
        """
        return [record for record in self.records if record["operation"] == operation]

    def serialized(self) -> str:
        """Return the serialized records used to prove values never leak.

        Returns
        -------
        str
            The JSON form of every captured record.
        """
        return json.dumps(self.records)


class InactiveBuilds:
    """A deterministic detector that protects nothing."""

    def detect(  # ruff: ignore[unused-self] - implements the ActiveBuildDetector protocol.
        self, target_path: Path
    ) -> BuildStatus:
        """Return ``FREE`` for every target path.

        Parameters
        ----------
        target_path : Path
            Target path the caller asks about; this detector ignores it.

        Returns
        -------
        BuildStatus
            Always ``FREE``.
        """
        return BuildStatus.FREE


class RunOptions(typ.TypedDict, total=False):
    """Typed optional arguments supplied to :class:`CleanupRun` in tests.

    Attributes
    ----------
    config : CleanupConfig
        Retention policies the sweep applies.
    dry_run : bool
        Whether the run reports its plan without deleting or writing state.
    state_store : StateStore
        Store holding persisted hysteresis modes between sweeps.
    active_build_detector : ActiveBuildDetector
        Detector protecting targets owned by running builds.
    detector_factory : collections.abc.Callable[[], ActiveBuildDetector]
        Factory consulted afresh before each deletion.
    lock_probe : LockProbe
        Cargo-lock probe shared by planning and reclamation.
    lease_guard : LeaseGuard
        Managed tree-lease port shared by planning and reclamation.
    file_identity : FileIdentityGetter
        Live device and inode reader used to detect a replaced candidate.
    receipts : ReceiptPort
        Local decision-receipt sink.
    evidence : EvidenceChecker
        Discovery-evidence port for the pre-deletion re-check.
    fallback : FallbackChecker
        Independent-evidence fallback for base-declined candidates.
    provenance : ProvenanceStore
        Store of verified output records.
    scope_resolver : ScopeResolver
        Live-scope port for the pre-deletion re-check.
    usage_getter : collections.abc.Callable[[Path], float]
        Reads a filesystem's used-capacity percentage.
    identity_getter : collections.abc.Callable[[Path], FilesystemIdentity]
        Resolves the mounted filesystem that backs a path.
    activity_getter : ActivityGetter
        Re-reads a target's newest artefact mtime.
    delete_directory : DirectoryDeleter
        Removes one planned target directory.
    now : float
        Clock reading shared by every decision in one sweep.
    monotonic : Monotonic
        Clock the telemetry durations are measured with.
    events : EventEmitter
        Telemetry emitter receiving the run's boundary records.
    correlation : str
        Token stamped on every telemetry record of one run.
    """

    config: CleanupConfig
    dry_run: bool
    state_store: StateStore
    active_build_detector: ActiveBuildDetector
    detector_factory: cabc.Callable[[], ActiveBuildDetector]
    lock_probe: LockProbe
    lease_guard: LeaseGuard
    file_identity: FileIdentityGetter
    receipts: ReceiptPort
    evidence: EvidenceChecker
    fallback: FallbackChecker
    provenance: ProvenanceStore
    scope_resolver: ScopeResolver
    usage_getter: cabc.Callable[[Path], float]
    identity_getter: cabc.Callable[[Path], FilesystemIdentity]
    activity_getter: ActivityGetter
    delete_directory: DirectoryDeleter
    now: float
    monotonic: Monotonic
    events: EventEmitter
    correlation: str
    mounts: MountLookup


def without_correlation(record: cabc.Mapping[str, object]) -> dict[str, object]:
    """Return a telemetry record without its per-run correlation token.

    Tests that assert the fixed shape of a record drop the token here and
    prove separately that every record of one run shares it.

    Parameters
    ----------
    record : collections.abc.Mapping[str, object]
        Telemetry record whose ``correlation`` field is dropped.

    Returns
    -------
    dict[str, object]
        The record's remaining fields.
    """
    return {name: value for name, value in record.items() if name != "correlation"}


def build_run(**kwargs: typ.Unpack[RunOptions]) -> CleanupRun:
    """Construct one injected cleanup run for a focused contract test.

    A granted lease guard is injected unless the case supplies its own, so a
    unit test never touches the host's shared lease registry.

    Returns
    -------
    CleanupRun
        The injected run with only the supplied overrides applied.
    """
    kwargs.setdefault("lease_guard", granted_leases())
    return CleanupRun(**kwargs)


def build_sink_run(sink: RecordingSink, **kwargs: typ.Unpack[RunOptions]) -> CleanupRun:
    """Construct a run whose telemetry reaches ``sink``.

    Parameters
    ----------
    sink : RecordingSink
        Recording sink that receives every emitted event.

    Returns
    -------
    CleanupRun
        The injected run wired to the recording telemetry sink.
    """
    options: RunOptions = {**kwargs, "events": EventEmitter(sink=sink)}
    return build_run(**options)


def main_with_outcome(root: Path, outcome: CleanupOutcome, *flags: str) -> int:
    """Run the command line against a scripted sweep outcome.

    The configuration, the advisory lock, and the sweep itself are all
    replaced, so the invocation exercises exactly the command-line behaviour
    under test and nothing below it.

    Parameters
    ----------
    root : Path
        Directory passed to the command line as its cleanup root.
    outcome : CleanupOutcome
        Scripted sweep result returned in place of a real cleanup.

    Returns
    -------
    int
        The exit status the command line reported.
    """
    with (
        mock.patch.object(cli, "load_config", return_value=DEFAULT_CONFIG),
        mock.patch.object(
            cli,
            "advisory_lock",
            return_value=contextlib.nullcontext(_UNCONTENDED_LOCK),
        ),
        mock.patch.object(cli, "cleanup_selected_roots", return_value=outcome),
    ):
        return cli.main([*flags, str(root)])


def make_target(root: Path, name: str, activity: float) -> Path:
    """Create one cache-marked target with a controlled artefact mtime.

    Parameters
    ----------
    root : Path
        Directory the project directory is created under.
    name : str
        Name of the project directory; also written as the artefact text.
    activity : float
        Modification time applied to the target's artefact.

    Returns
    -------
    Path
        The created target directory.
    """
    target = root / name / "target"
    target.mkdir(parents=True)
    (target / CACHEDIR_TAG).touch()
    artefact = target / "build.o"
    artefact.write_text(name, encoding="utf-8")
    os.utime(artefact, (activity, activity))
    return target


def synthetic_identity(root: Path, device: int | None = None) -> FilesystemIdentity:
    """Return a stable synthetic filesystem identity for a test root.

    Parameters
    ----------
    root : Path
        Directory whose backing filesystem is identified.
    device : int | None, default=None
        Device number pairing the identity, distinct for simulated mounts.
        ``None`` uses the directory's real device, which target resolution
        requires of an identity sampled for an existing directory.

    Returns
    -------
    FilesystemIdentity
        The canonical root paired with the requested device number.
    """
    resolved = root.resolve()
    actual = resolved.stat().st_dev if device is None else device
    return FilesystemIdentity(resolved, actual)


def recorded_lines(text: str) -> list[dict[str, object]]:
    """Decode every prefixed telemetry line in ``text``.

    Parameters
    ----------
    text : str
        Captured output text holding ``EVENT_PREFIX`` telemetry lines.

    Returns
    -------
    list[dict[str, object]]
        Decoded records in the order they appeared.
    """
    return [
        json.loads(line.removeprefix(EVENT_PREFIX))
        for line in text.splitlines()
        if line.startswith(EVENT_PREFIX)
    ]
