"""Prove the frozen wider-unit veto after late activity with a selectable sibling.

This reuses the shared target/ arrangement in test_combined_reclamation. For
example, a busy frozen whole cannot refill its sibling's eligible old group.
"""

import dataclasses
import os
import sys
import typing as typ

import artefact_trees
import pytest
from conftest import make_target
from matrix_contract import require
from proc_support import ProcessSpec, write_proc_process
from relisting_support import HASH, write_unit
from sweep_support import inert_sweep
from test_combined_sequence_support import released_guards
from test_group_survival_properties import _everything
from test_mixed_policy import DAY, NOW
from traversal_observer import TraversalObserver, group_key

from rust_cleanup import group_execution
from rust_cleanup.artefact_contracts import ArtefactPolicy
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.lease_identity import reclaim_unit
from rust_cleanup.lease_registry import LeaseRegistry

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup import CleanupOutcome
    from rust_cleanup.artefact_preview import ArtefactPreview, FixedSelection
    from rust_cleanup.artefact_vocabulary import GroupLayout
    from rust_cleanup.config import CleanupConfig


@dataclasses.dataclass(slots=True)
class Veto:
    """One shared-unit fixture and its three explicitly directed invocations."""

    home: Path
    layout: GroupLayout
    mode: str
    root: Path = dataclasses.field(init=False)
    processes: Path = dataclasses.field(init=False)
    cold: Path = dataclasses.field(init=False)
    sibling: Path = dataclasses.field(init=False)
    positive: Path = dataclasses.field(init=False)
    registry: LeaseRegistry = dataclasses.field(init=False)
    config: CleanupConfig = dataclasses.field(init=False)
    observations: list[TraversalObserver] = dataclasses.field(default_factory=list)
    frozen: list[FixedSelection] = dataclasses.field(default_factory=list)
    before: dict[Path, dict] = dataclasses.field(default_factory=dict)

    def __post_init__(self) -> None:
        """Plant selectable groups beside an independently stale whole target."""
        self.root, self.processes = self.home / "roots", self.home / "processes"
        self.processes.mkdir()
        shared = self.root / "target"
        self.cold = make_target(shared, "cold", NOW - 30)
        self.sibling = make_target(shared, "sibling", NOW - 30)
        self.positive = make_target(self.root, "positive", NOW - 40 * DAY)
        for target in (self.cold, self.sibling):
            write_unit(target, self.layout)
            for path in (target / "debug").rglob("*"):
                os.utime(path, (NOW - 40 * DAY, NOW - 40 * DAY))
        require(
            reclaim_unit(self.cold) == reclaim_unit(self.sibling) == shared,
            "fixture lost wider reclaim unit",
        )
        require(reclaim_unit(self.positive) != shared, "positive shares protected unit")
        self.registry = LeaseRegistry(self.home / "leases")
        self.config = dataclasses.replace(
            DEFAULT_CONFIG, artefacts=ArtefactPolicy(enabled=True)
        )

    def sweep(self, *, dry: bool, late: bool = False) -> CleanupOutcome:
        """Observe one invocation with no overlap between active audit hooks.

        Returns
        -------
        CleanupOutcome
            The unchanged preview or mutation result from the real sweep.
        """
        observer = TraversalObserver(self.root, self.processes)
        self.observations.append(observer)
        sys.addaudithook(observer.hook)
        with pytest.MonkeyPatch.context() as patch, observer.watch(patch):
            if late:
                freeze = group_execution.freeze_groups

                def appeared(*args: typ.Any, **kwargs: typ.Any) -> typ.Any:  # ruff: ignore[any-type] - forwards the established fixed-selection signature.
                    """Plant the writer only after both strategies' plans freeze.

                    Returns
                    -------
                    object
                        The exact fixed selection and execution objects.
                    """
                    answer = freeze(*args, **kwargs)
                    self.frozen.append(answer[0])
                    write_proc_process(
                        self.processes, self.cold, ProcessSpec("cargo", ("build",))
                    )
                    return answer

                patch.setattr(group_execution, "freeze_groups", appeared)
            return inert_sweep(
                self.root,
                self.home,
                now=float(NOW),
                monotonic=lambda: 0.0,
                dry_run=dry,
                config=self.config,
                prune_groups=not dry,
                activity_getter=None,
                active_build_detector=None,
                detector_factory=None,
                lease_guard=self.registry,
                mounts=artefact_trees.WORKING,
            )

    def select(self) -> set[tuple[str, str, str, str]]:
        """Prove the competing group is selectable before applying the whole veto.

        Returns
        -------
        set
            Independent declared full group keys across both target identities.
        """
        selectable = self.sweep(dry=True)
        require(selectable.artefacts is not None, "selectability preview is missing")
        selected = typ.cast("ArtefactPreview", selectable.artefacts)
        expected = {
            (str(target), "debug", self.layout.value, HASH)
            for target in (self.cold, self.sibling)
        }
        require(
            {group_key(row.group) for row in selected.planned} == expected,
            "competing sibling was not initially selectable",
        )
        os.utime(self.cold / "build.o", (NOW - 40 * DAY, NOW - 40 * DAY))
        fixed = self.sweep(dry=True)
        require(
            set(fixed.planned_deletions) == {self.cold, self.positive},
            "whole selection did not freeze both units",
        )
        require(
            fixed.artefacts is not None and not fixed.artefacts.planned,
            "whole selection did not veto its sibling",
        )
        self.before = {
            target: _everything(target) for target in (self.cold, self.sibling)
        }
        return expected

    def check(self, result: CleanupOutcome) -> None:
        """Check preserved payloads, a removed positive and free guards."""
        require(
            len(self.frozen) == 1 and not self.frozen[0].preview.planned,
            "mutation refilled a frozen partial plan",
        )
        require(
            result.protection_reasons["active-build"] == 1,
            "late writer did not protect the whole target",
        )
        require(
            result.deleted == 1 and not self.positive.exists(),
            "independent whole positive was not removed",
        )
        require(not result.group_records, "invalidated whole gained a partial attempt")
        for target in (self.cold, self.sibling):
            require(
                _everything(target) == self.before[target],
                "protected shared-unit payload changed",
            )
            released_guards(self.home, target)

    def run(self) -> dict:
        """Execute the three finite invocations and retain their independent outcomes.

        Returns
        -------
        dict
            No native Cargo or universal filesystem-race claim follows.
        """
        expected = self.select()
        result = self.sweep(dry=False, late=True)
        self.check(result)
        observer = self.observations[-1]
        return {
            "layout": self.layout.value,
            "mode": self.mode,
            "selectable": sorted(expected),
            "frozen_groups": 0,
            "physical": {
                "positive_removed": not self.positive.exists(),
                "cold_unchanged": _everything(self.cold) == self.before[self.cold],
                "sibling_unchanged": _everything(self.sibling)
                == self.before[self.sibling],
            },
            "scopes": observer.summary(),
            "groups": [row.state.value for row in result.group_records],
            "whole_activity_targets": [
                key[0]
                for phase, key, name in observer.calls
                if (phase, name) == ("whole-inventory", "inventory")
            ],
            "positive": str(self.positive),
            "cold": str(self.cold),
        }


def run(home: Path, layout: GroupLayout, mode: str) -> dict:
    """Run the declared shared-unit witness in its owning probe child.

    Returns
    -------
    dict
        Actual frozen-plan, late-writer and physical removal facts.
    """
    return Veto(home, layout, mode).run()
