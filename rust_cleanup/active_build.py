"""Linux active-build protection for cache reclamation.

The detector snapshots process ownership once per sweep. Anything it cannot
inspect safely is reported as uncertain, which protects the candidate rather
than risking a deletion under a live build.

Process ownership alone is not enough to see every build. A build may name its
output through ``CARGO_TARGET_DIR``, ``CARGO_BUILD_TARGET_DIR``, or
``--target-dir``, and it may already have been running when the snapshot was
taken. The detector therefore also reads both Cargo mechanisms that name an
output, so a build that redirects its output is matched against the location it
actually writes.

The detector answers one question: does a process in this snapshot own the
target? Cargo's advisory lock answers a different one, and is probed separately
by the planner and the reclaimer, which ask the detector first and then the
lock, recording a protection reason for whichever answered.

Reading the process table itself lives in :mod:`rust_cleanup.proc_inspection`;
this module holds the snapshot and turns it into a protection decision.
"""

import functools
import time
import typing as typ
from pathlib import Path

from rust_cleanup.exit_retry import Retried, Settlement, caught_exiting, settle
from rust_cleanup.path_resolution import shared_resolver
from rust_cleanup.proc_exit import Presence, look_up_entry
from rust_cleanup.proc_inspection import (
    ProcessLocation,
    ProcInspectionError,
    is_build_process,
    read_process_command,
    read_process_location,
)
from rust_cleanup.proc_reader import KERNEL
from rust_cleanup.reclaim import ActiveBuildDetector, BuildStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.proc_reader import ProcReader
    from rust_cleanup.run import CleanupRun
    from rust_cleanup.sweep_telemetry import SweepTrace

__all__ = [
    "ActiveBuildDetector",
    "BuildStatus",
    "ProcActiveBuildDetector",
    "ProcInspectionError",
    "active_build_factory",
    "inspect_active_builds",
]

# ``Path.resolve`` reports a symlink loop as ``RuntimeError`` on CPython 3.12 and
# an unreadable filesystem as ``OSError``. Both leave a target uninspectable,
# and both must become conservative uncertainty rather than an escaping
# exception.
_RESOLUTION_FAILURES = (OSError, RuntimeError)


def _worktree_for(target_path: Path) -> Path:
    """Return the nearest Lody worktree root, or the target's parent.

    Returns
    -------
    Path
        The worktree containing the target when its path has the Lody shape.
    """
    for ancestor in target_path.resolve().parents:
        if ancestor.parent.name == "worktrees":
            return ancestor
    return target_path.parent.resolve()


class ProcActiveBuildDetector:
    """Snapshot Linux build process ownership once for an entire sweep.

    The snapshot reads ``comm``, ``cwd``, ``cmdline``, and ``environ`` entries
    below ``proc_root`` to locate live build processes and the output
    directories they name. A process that cannot be inspected safely leaves the
    snapshot uncertain rather than raising, so protection stays conservative.

    The snapshot covers only what a process names. A target with no owning
    process is not thereby free to delete: the callers probe Cargo's advisory
    lock as well, and only a definite "free" from that probe lets a candidate
    proceed.

    Constructing the detector reads nothing; :meth:`snapshot` captures the
    process table explicitly, so fallible I/O is not hidden in a constructor.
    """

    def __init__(self) -> None:
        """Initialize an empty snapshot; call :meth:`snapshot` to read ``/proc``."""
        self._uncertain = False
        self._retried = Retried()
        self._locations: list[ProcessLocation] = []

    @classmethod
    def snapshot(
        cls,
        proc_root: Path = Path("/proc"),
        *,
        sleep: cabc.Callable[[float], object] = time.sleep,
        reader: ProcReader = KERNEL,
    ) -> ProcActiveBuildDetector:
        """Read ``proc_root`` once and return a detector holding that snapshot.

        Parameters
        ----------
        proc_root : Path
            Process table root read for the entries of live build processes,
            defaulting to ``/proc``.
        sleep : collections.abc.Callable[[float], object]
            Waits between looks at a build caught in the middle of exiting.
        reader : ProcReader
            Reads of each process's entry.

        Returns
        -------
        ProcActiveBuildDetector
            A detector over the captured snapshot.
        """
        detector = cls()
        detector._scan(proc_root, sleep, reader)
        return detector

    @property
    def uncertain(self) -> bool:
        """Whether inspection was incomplete and protection is conservative."""
        return self._uncertain

    @property
    def retried(self) -> Retried:
        """What the retries of processes caught exiting did."""
        return self._retried

    def _scan(
        self,
        proc_root: Path,
        sleep: cabc.Callable[[float], object],
        reader: ProcReader = KERNEL,
    ) -> None:
        """Collect work directories and absolute command paths for build processes."""
        try:
            processes = tuple(proc_root.iterdir())
        except OSError:
            self._uncertain = True
            return

        def new_look() -> cabc.Callable[[Path], bool]:
            """Start one pass over processes.

            Builds name the same paths over and over. Each is resolved once for
            the pass, and never remembered across a pause or a snapshot.

            Returns
            -------
            collections.abc.Callable[[pathlib.Path], bool]
                Records one process, answering whether it is to be looked at
                again.
            """
            record = functools.partial(
                self._record_process, resolve=shared_resolver(), reader=reader
            )
            return lambda process: (
                not record(process) and self._is_to_be_looked_at_again(process, reader)
            )

        look = new_look()
        pending = [process for process in processes if look(process)]
        # Nothing a later look finds can undo an uncertainty already recorded,
        # by the first pass or by a retry.
        self._retried = settle(pending, new_look, sleep, lambda: self._uncertain)
        if self._retried.outcome is Settlement.GAVE_UP:
            self._uncertain = True

    def _record_process(
        self,
        process: Path,
        resolve: cabc.Callable[[str], Path],
        reader: ProcReader,
    ) -> bool:
        """Append the locations of ``process`` if it is a build.

        Returns
        -------
        bool
            Whether it could be inspected. If not, nothing was recorded.
        """
        if not process.name.isdecimal():
            return True
        try:
            command = read_process_command(process, reader)
            if command is None or not is_build_process(command):
                return True
            location = read_process_location(process, resolve, reader)
        except ProcInspectionError:
            return False
        if location is not None:
            self._locations.append(location)
        return True

    def _is_to_be_looked_at_again(self, process: Path, reader: ProcReader) -> bool:
        """Decide what a failed inspection of ``process`` means for the snapshot.

        A read that failed because the process has gone leaves nothing unknown
        about it. The failure cannot say which it was, so the entry is looked
        up again.

        Returns
        -------
        bool
            Whether it was caught exiting. One neither gone nor exiting makes
            the snapshot uncertain, and is not looked at again.
        """
        if look_up_entry(process, reader) is Presence.GONE:
            return False
        if caught_exiting(process, reader):
            return True
        self._uncertain = True
        return False

    def detect(self, target_path: Path) -> BuildStatus:
        """Report whether a snapshot process owns this target.

        An uninspectable snapshot or an unresolvable target is uncertain,
        because neither can rule a build out.

        Parameters
        ----------
        target_path : Path
            Target directory matched against the snapshot's build locations.

        Returns
        -------
        BuildStatus
            ``UNCERTAIN`` when ownership cannot be ruled out, otherwise the
            observed active or free state.
        """
        if self._uncertain:
            return BuildStatus.UNCERTAIN
        try:
            resolved = target_path.resolve()
            roots = (resolved, _worktree_for(target_path))
        except _RESOLUTION_FAILURES:
            return BuildStatus.UNCERTAIN
        if any(location.owns(resolved, roots) for location in self._locations):
            return BuildStatus.ACTIVE
        return BuildStatus.FREE


def active_build_factory(run: CleanupRun) -> cabc.Callable[[], ActiveBuildDetector]:
    """Return the factory a sweep consults before each build check.

    A factory is consulted per check, which is what lets the deletion pass take
    a fresh reading rather than trusting the sweep's opening snapshot. An
    injected detector is returned as itself, so a scripted answer stays
    scripted instead of being replaced by a fresh inspection of the host; only
    the default path captures a fresh :class:`ProcActiveBuildDetector`
    snapshot each time.

    Parameters
    ----------
    run : CleanupRun
        Sweep supplying the injected detector or its factory.

    Returns
    -------
    collections.abc.Callable[[], ActiveBuildDetector]
        A factory returning the detector for one check.
    """
    if run.detector_factory is not None:
        return run.detector_factory
    fixed = run.active_build_detector
    if fixed is not None:
        return lambda: fixed
    return ProcActiveBuildDetector.snapshot


def inspect_active_builds(run: CleanupRun, trace: SweepTrace) -> ActiveBuildDetector:
    """Snapshot build ownership, recording bounded uncertainty.

    Parameters
    ----------
    run : CleanupRun
        Sweep whose injected detector is preferred over the default one.
    trace : SweepTrace
        Telemetry ports the inspection is recorded through.

    Returns
    -------
    ActiveBuildDetector
        The detector used for every candidate decision in this sweep.
    """
    operation = "active_build_inspection"
    span = trace.span()
    trace.events.emit(operation, "start", correlation=trace.correlation)
    detector = active_build_factory(run)()
    uncertain, retried = False, Retried()
    if isinstance(detector, ProcActiveBuildDetector):
        uncertain, retried = detector.uncertain, detector.retried
    counts: dict[str, int] = {}
    if retried.outcome is not Settlement.NOTHING_PENDING:
        counts = {
            "retried_processes": retried.processes,
            "retry_rounds": retried.rounds,
            "unsettled_processes": retried.unsettled,
        }
    trace.events.emit(
        operation,
        "finish",
        outcome="uncertain" if uncertain else "clean",
        duration_ms=span.close(),
        correlation=trace.correlation,
        **counts,
    )
    return detector
