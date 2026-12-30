"""Run an owned source-level scheduling witness in a bounded pytest child.

The parent test_phase_observer launches this explicit test file with owned root,
layout and mode environment inputs. phase_observer adapts synthetic process
input and records independent audit intent; this module drives real guarded
removal, checks physical controls and releases, then emits one PHASE_REPORT.
Permanent audit hooks terminate with the child. No native Cargo claim follows.
"""

import dataclasses
import json
import os
import sys
import typing as typ
from pathlib import Path

import artefact_trees
import pytest
from attempt_support import ORDER
from conftest import make_target
from matrix_attempts import adapt
from matrix_contract import require
from phase_claims import stable_targets
from phase_observer import Observer, group_key, origins
from proc_support import ProcessSpec, write_proc_process
from relisting_support import write_unit
from sweep_support import inert_sweep
from test_combined_sequence_support import released_guards
from test_group_survival_properties import _everything
from test_mixed_policy import DAY, NOW

from rust_cleanup import (
    active_build,
    activity,
    artefact_preview,
    group_batch,
    group_execution,
)
from rust_cleanup.artefact_contracts import ArtefactPolicy
from rust_cleanup.artefact_vocabulary import GroupLayout, GroupState
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.lease_registry import LeaseRegistry

if typ.TYPE_CHECKING:
    from rust_cleanup.artefact_contracts import GroupDisposition


def _plant(root: Path, name: str, layout: GroupLayout, age: int) -> Path:
    """Keep the whole target recent while dating its eligible group.

    Returns
    -------
    Path
        The fixture's marked Cargo output.
    """
    target = make_target(root, name, NOW - 30)
    write_unit(target, layout)
    for path in (target / "debug").rglob("*"):
        os.utime(path, (NOW - age * DAY, NOW - age * DAY))
    return target


def _counts(observer: Observer, kind: str) -> int:
    """Total an observed operation, retaining the independent audit separately.

    Returns
    -------
    int
        The sum across phases and complete keys.
    """
    return sum(n for (*_, name), n in observer.calls.items() if name == kind)


@dataclasses.dataclass(slots=True)
class Case:
    """One owned scheduling row, with separate observation and physical oracles."""

    home: Path
    layout: GroupLayout
    mode: str
    root: Path = dataclasses.field(init=False)
    processes: Path = dataclasses.field(init=False)
    first: Path = dataclasses.field(init=False)
    last: Path = dataclasses.field(init=False)
    before: dict = dataclasses.field(init=False)
    original_first: dict = dataclasses.field(init=False)
    observer: Observer = dataclasses.field(init=False)
    registry: LeaseRegistry = dataclasses.field(init=False)
    interruption: KeyboardInterrupt = dataclasses.field(
        default_factory=lambda: KeyboardInterrupt("owned phase cancellation")
    )
    records: list[GroupDisposition] = dataclasses.field(default_factory=list)
    injected: bool = False
    cancelled: bool = False
    released: list[str] = dataclasses.field(default_factory=list)

    def __post_init__(self) -> None:
        """Prepare only named private roots before observation begins."""
        require(
            self.mode
            in {
                "observe",
                "root-error",
                "entry-error",
                "quiet",
                "extra-walk",
                "cached",
                "drop",
                "drop-audit",
                "no-process",
                "cancel-observer",
                "cancel-attempt",
            },
            "unknown phase probe mode",
        )
        self.home.mkdir(mode=0o700)
        self.root = self.home / "roots"
        self.processes = self.home / "processes"
        self.processes.mkdir()
        self.first = _plant(self.root, "first", self.layout, 5)
        self.last = _plant(self.root, "last", self.layout, 5)
        self.before = _everything(self.last)
        self.original_first = _everything(self.first)
        self.observer = Observer(self.root, self.processes, self.mode)
        self.registry = LeaseRegistry(self.home / "leases")
        if self.mode == "cancel-observer":
            self.observer.error = self.interruption

    def inject(self, result: GroupDisposition) -> None:
        """Make a process visible only after confirmed first-group removal."""
        if (
            result.group.target != self.first
            or result.state is not GroupState.COMPLETED
        ):
            return
        require(bool(result.completed_members), "no actual positive removal")
        for member in ORDER[self.layout]:
            require(not os.path.lexists(self.first / member), "positive member remains")
        if self.mode == "no-process":
            return
        require(not self.injected, "the scheduling barrier ran twice")
        write_proc_process(
            self.processes,
            self.last.parent,
            ProcessSpec("cargo", ("build", "--target-dir", str(self.last))),
        )
        self.injected = True
        if self.mode == "root-error":
            self.processes.rename(self.home / "unavailable")

    def interrupt(self, *args: object) -> typ.Never:
        """Raise the original owned exception under the real profile guard."""
        del args
        raise self.interruption

    def bind(
        self, actual: group_execution.AttemptPorts
    ) -> group_execution.AttemptPorts:
        """Retain the production ports and their delivery result.

        Returns
        -------
        AttemptPorts
            One post-delivery scheduling barrier, with optional cancellation.
        """

        def record(result: GroupDisposition) -> object:
            """Deliver before advancing the owned process schedule.

            Returns
            -------
            object
                The original sink result.
            """
            delivered = actual.record(result)
            self.records.append(result)
            self.inject(result)
            return delivered

        observed = dataclasses.replace(actual, record=record)
        if self.mode == "cancel-attempt":
            observed = dataclasses.replace(observed, remove=self.interrupt)
        return observed

    @staticmethod
    def adapters() -> tuple[object, ...]:
        """Snapshot adapter identities without reading any target.

        Returns
        -------
        tuple[object, ...]
            The exact callables that must be restored.
        """
        return (
            active_build.ProcActiveBuildDetector.snapshot,
            activity.inventory_target,
            artefact_preview.inventory_target,
            group_batch.attempt_group,
            group_execution.AttemptPorts,
        )

    def sweep(self) -> None:
        """Use the default selector with explicitly owned detector inputs."""
        with pytest.MonkeyPatch.context() as patch, self.observer.watch(patch):
            patch.setattr(
                group_execution,
                "AttemptPorts",
                adapt(group_execution.AttemptPorts, self.bind),
            )
            config = dataclasses.replace(
                DEFAULT_CONFIG, artefacts=ArtefactPolicy(enabled=True)
            )
            outcome = inert_sweep(
                self.root,
                self.home,
                now=float(NOW),
                monotonic=lambda: 0.0,
                activity_getter=None,
                active_build_detector=None,
                detector_factory=None,
                lease_guard=self.registry,
                mounts=artefact_trees.WORKING,
                config=config,
                prune_groups=True,
            )
            require(
                list(outcome.group_records) == self.records, "delivery stream changed"
            )

    def run(self) -> None:
        """Check interruption identity, restoration and independent guard release."""
        installed = self.adapters()
        expected_targets = (self.first, self.last)
        sys.addaudithook(self.observer.hook)
        try:
            if self.mode in {"cancel-observer", "cancel-attempt"}:
                with pytest.raises(KeyboardInterrupt) as caught:
                    self.sweep()
                require(
                    caught.value is self.interruption, "cancellation object replaced"
                )
                self.cancelled = True
            else:
                self.sweep()
            if len(self.records) == len(expected_targets):
                require(
                    len({r.group.last_used for r in self.records}) == 1,
                    "planned fixture ages differ",
                )
        finally:
            require(installed == self.adapters(), "an observer adapter leaked")
            for claims in self.observer.claims.values():
                claims.check("free")
            for target in expected_targets:
                released_guards(self.home, target)
                self.released.append(target.relative_to(self.root).as_posix())

    def named_key(self, key: tuple[str, ...]) -> list[str]:
        """Normalize only the owned target component, retaining the full identity.

        Returns
        -------
        list[str]
            Relative target, profile, certified grammar and hash.
        """
        return [Path(key[0]).relative_to(self.root).as_posix(), *key[1:]]

    def group_observations(self) -> list[dict]:
        """Bind actual grouped counts to their full identity, not list position.

        Returns
        -------
        list[dict]
            Every attempted key and its distinct factory/scan/audit/read counts.
        """
        return [
            {
                "key": self.named_key(key),
                "held": self.observer.calls["group", key, "held"],
                "factory": self.observer.calls["group", key, "factory"],
                "snapshot_attempts": self.observer.calls[
                    "group", key, "snapshot-attempt"
                ],
                "entry_attempts": self.observer.calls["group", key, "entry-attempt"],
                "uncertain": self.observer.calls["group", key, "uncertain"],
                "snapshots": self.observer.calls["group", key, "snapshot"],
                "entry_reads": self.observer.calls["group", key, "entry"],
                "process_listings": self.observer.placed["group", key, "processes"],
            }
            for key in self.observer.groups
        ]

    def report(self) -> dict:
        """Read physical survivors after the independently audited sweep ends.

        Returns
        -------
        dict
            Bounded source observations, never native or freed-byte evidence.
        """
        return self.attribution() | {
            "layout": self.layout.value,
            "outcomes": [
                {
                    "key": self.named_key(group_key(record.group)),
                    "state": record.state.value,
                    "last_used": record.group.last_used,
                }
                for record in self.records
            ],
            "states": [record.state.value for record in self.records],
            "reasons": [
                record.reason.value if record.reason else None
                for record in self.records
            ],
            "first_removed": all(
                not os.path.lexists(self.first / name) for name in ORDER[self.layout]
            ),
            "last_unchanged": _everything(self.last) == self.before,
            "last_removed": all(
                not os.path.lexists(self.last / name) for name in ORDER[self.layout]
            ),
            "released_targets": self.released,
            "cancelled": self.cancelled,
            "first_unchanged": _everything(self.first) == self.original_first,
            "uncertain": _counts(self.observer, "uncertain"),
            "unplaced": self.observer.unplaced,
        }

    def attribution(self) -> dict:
        """Project call counters separately from physical survivor evidence.

        Returns
        -------
        dict
            The observer's bounded phase series and independent listing counts.
        """
        return {
            "inventories": {
                Path(key[0]).relative_to(self.root).as_posix(): count
                for (phase, key, name), count in self.observer.calls.items()
                if phase == "inventory" and name == "inventory"
            },
            "opening": {
                name: self.observer.calls["planning", (), name]
                for name in (
                    "factory",
                    "snapshot-attempt",
                    "snapshot",
                    "entry-attempt",
                    "entry",
                    "uncertain",
                )
            },
            "factories": _counts(self.observer, "factory"),
            "groups": self.group_observations(),
            "snapshots": _counts(self.observer, "snapshot"),
            "process_listings": self.observer.listings["processes", ""],
            "placement": self.observer.placement(),
            "target_listings": {
                path: count
                for (kind, path), count in self.observer.listings.items()
                if kind == "target"
            },
            "group_snapshots": [
                self.observer.calls["group", key, "snapshot"]
                for key in self.observer.groups
            ],
            "group_entry_reads": [
                self.observer.calls["group", key, "entry"]
                for key in self.observer.groups
            ],
        }


def test_owned_schedule(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Run only when explicitly collected by the bounded parent probe."""
    case = Case(
        Path(os.environ["RUST_CLEANUP_PHASE_ROOT"]),
        GroupLayout(os.environ["RUST_CLEANUP_PHASE_LAYOUT"]),
        os.environ["RUST_CLEANUP_PHASE_MODE"],
    )
    with stable_targets(case.root) as samples:
        case.run()
    report = case.report() | {
        "origins": origins(),
        "samples": samples,
        "harness": {
            "basetemp": str(tmp_path_factory.getbasetemp()),
            "inherited_addopts": os.environ.get("PYTEST_ADDOPTS"),
            "inherited_worker": os.environ.get("PYTEST_XDIST_WORKER"),
        },
    }
    sys.stdout.write("PHASE_REPORT " + json.dumps(report) + "\n")
