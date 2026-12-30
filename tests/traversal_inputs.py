"""Bind the fixed source schedule to owned inputs and directed faults.

These are fixture adapters, not product ports. For example, Inputs.run keeps
the real guards and remover while binding process and mount evidence to the
declared fixture. Captured call sites are restored by its patch context.
"""

import dataclasses
import errno
import os
import typing as typ

import artefact_trees
import pytest
from matrix_attempts import adapt
from matrix_contract import require
from sweep_support import inert_sweep
from test_combined_sequence_support import held_guards
from test_fallback_noatime import _open_refusing
from test_mixed_policy import NOW

from rust_cleanup import (
    CACHEDIR_TAG,
    active_build,
    activity,
    artefact_preview,
    deletion_checks,
    discovery,
    fallback_survey,
    group_batch,
    group_execution,
    provenance,
    provenance_store,
    sweep,
    sweep_discovery,
    sweep_enrolment,
)
from rust_cleanup.artefact_contracts import ArtefactPolicy
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.provenance_identity import DirectoryIdentity

if typ.TYPE_CHECKING:
    from pathlib import Path

    from traversal_fixtures import Trees
    from traversal_observer import TraversalObserver

    from rust_cleanup import CleanupOutcome, CleanupRun


def captured_sites() -> tuple[object, ...]:
    """Capture identities before any sweep constructor or observation adapter.

    Returns
    -------
    tuple
        Exact callables, including selectors that must never be replaced.
    """
    return (
        active_build.ProcActiveBuildDetector.snapshot,
        activity.inventory_target,
        artefact_preview.inventory_target,
        deletion_checks.DeletionChecks.protection,
        discovery.scan_target_dirs,
        fallback_survey.survey,
        fallback_survey.structural_veto,
        group_batch.attempt_group,
        group_execution.AttemptPorts,
        sweep_discovery.scan_roots,
        sweep_enrolment.Enrolment.enrol_targets,
        sweep_enrolment.Enrolment._enrol_one,
        sweep_enrolment.Enrolment._still_verified,
        sweep_enrolment.directory_identity,
        provenance_store.directory_identity,
        provenance.directory_identity,
        activity.newest_mtime,
        sweep._CleanupSweep._adopt_state_siblings,
        group_execution.freeze_groups,
    )


@dataclasses.dataclass(slots=True)
class Inputs:
    """One bounded fixture's captured source inputs, never a reusable runner API."""

    trees: Trees
    observer: TraversalObserver
    mode: str
    failure: BaseException | None = None

    answers: list[tuple[Path, DirectoryIdentity | None]] = dataclasses.field(
        default_factory=list
    )
    observation: str = dataclasses.field(init=False)
    operation: str = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        """Parse the fixed observation and policy fields once per owned row."""
        self.observation, self.operation, *_ = self.mode.split(":")

    def fixture_identity(self, path: Path) -> DirectoryIdentity | None:
        """Keep real device/inode with declared source-fixture generation input.

        Returns
        -------
        DirectoryIdentity | None
            No native generation qualification is implied by this adapter.
        """
        if "unavailable" in self.mode.split(":"):
            return None
        found = path.lstat()
        return DirectoryIdentity(found.st_dev, found.st_ino, 1, 1)

    def enrol_identity(self, path: Path) -> DirectoryIdentity | None:
        """Observe the response at the enrolment site only.

        Returns
        -------
        DirectoryIdentity | None
            The unmodified fixture answer, including unavailable evidence.
        """
        answer = self.fixture_identity(path)
        self.answers.append((path, answer))
        return answer

    def install(self, patch: pytest.MonkeyPatch) -> None:
        """Bind inputs before constructing the real cleanup run."""
        adopt = sweep._CleanupSweep._adopt_state_siblings

        def capture_reads(owner: sweep._CleanupSweep, run: CleanupRun) -> None:
            """Retain the actual notice list without substituting its sink."""
            adopt(owner, run)
            self.observer.normal_read_targets = owner.normal_reads

        patch.setattr(sweep._CleanupSweep, "_adopt_state_siblings", capture_reads)
        patch.setattr(sweep_enrolment, "directory_identity", self.enrol_identity)
        for owner in (provenance_store, provenance):
            patch.setattr(owner, "directory_identity", self.fixture_identity)
        if self.observation == "marker":
            self.install_marker(patch)
        if self.observation == "normal-read":
            record = (
                self.trees.retained
                / "debug/.fingerprint/demo-1111111111111111/lib-demo.json"
            )
            patch.setattr(
                os,
                "open",
                _open_refusing(
                    errno.EPERM, self.observer.refused_atime_paths, suffix=str(record)
                ),
            )
        if self.observation == "extra":
            self.install_extra(patch)
        patch.setattr(
            group_execution,
            "AttemptPorts",
            adapt(group_execution.AttemptPorts, self.bind),
        )

    def install_marker(self, patch: pytest.MonkeyPatch) -> None:
        """Change only the fixture's admission route after the real freeze."""
        freeze = group_execution.freeze_groups

        def mark(*args: typ.Any, **kwargs: typ.Any) -> typ.Any:  # ruff: ignore[any-type] - forwards the existing fixed-selection boundary.
            """Return the exact selection after adding the declared root marker.

            Returns
            -------
            object
                The original fixed selection and execution pair.
            """
            answer = freeze(*args, **kwargs)
            (self.trees.retained / CACHEDIR_TAG).touch()
            return answer

        patch.setattr(group_execution, "freeze_groups", mark)

    def install_extra(self, patch: pytest.MonkeyPatch) -> None:
        """Plant one extra counted traversal without duplicating collector entries."""
        counted = activity.inventory_target
        repeated = False

        def inventory(target: Path, *args: typ.Any, **kwargs: typ.Any) -> typ.Any:  # ruff: ignore[any-type] - exact existing inventory signature forwarded.
            """Keep the first result and perform the directed extra counted walk.

            Returns
            -------
            object
                The exact original inventory object and original collector.
            """
            nonlocal repeated
            answer = counted(target, *args, **kwargs)
            if target == self.trees.retained and not repeated:
                repeated = True
                counted(target)
            return answer

        for owner in (activity, artefact_preview):
            patch.setattr(owner, "inventory_target", inventory)

    def interrupt(self, *_: object, **__: object) -> typ.NoReturn:
        """Prove real guards are held before raising the declared original error."""
        held_guards(self.trees.root.parent, self.trees.retained, conditional=True)
        self.observer.note("held-interruption")
        require(self.failure is not None, "missing directed interruption")
        failure = typ.cast("BaseException", self.failure)
        raise failure

    def bind(
        self, actual: group_execution.AttemptPorts
    ) -> group_execution.AttemptPorts:
        """Bind fixture evidence while keeping real outer/inner guards and remover.

        Returns
        -------
        AttemptPorts
            Only the explicitly directed revalidation interruption changes work.
        """
        if self.failure is not None:
            actual = dataclasses.replace(actual, revalidate=self.interrupt)
        return self.observer.ports(actual)

    def run(self) -> CleanupOutcome:
        """Construct and run the actual sweep after all import sites are adapted.

        Returns
        -------
        CleanupOutcome
            The unchanged result with the declared source inputs.

        Raises
        ------
        OSError
            For the directed unexpected-error control only.
        """
        if self.observation == "unexpected":
            message = "owned unexpected traversal fault"
            raise OSError(message)
        with pytest.MonkeyPatch.context() as patch, self.observer.watch(patch):
            self.install(patch)
            config = dataclasses.replace(
                DEFAULT_CONFIG,
                artefacts=ArtefactPolicy(enabled=self.operation != "off"),
            )
            return inert_sweep(
                self.trees.root,
                self.trees.root.parent,
                now=float(NOW),
                monotonic=lambda: 0.0,
                dry_run=self.operation == "preview",
                config=config,
                activity_getter=(lambda _: 1.0)
                if self.observation == "constant"
                else None,
                active_build_detector=None,
                detector_factory=None,
                lease_guard=LeaseRegistry(self.trees.root.parent / "leases"),
                mounts=artefact_trees.mounts(self.observer.mount_evidence),
                prune_groups=self.operation == "mutate",
            )
