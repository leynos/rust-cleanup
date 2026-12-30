"""Run the fixed owned three-target source schedule and project its evidence.

Input adapters and physical baselines are separate from this orchestration.
For example, run(home, layout, "observe:mutate") removes two whole targets and
one eligible group while retaining the recent parent. No native claim follows.
"""

import collections
import os
import sys
import typing as typ

from attempt_support import ORDER
from matrix_contract import require
from test_combined_sequence_support import released_guards
from test_group_survival_properties import _everything
from traversal_fixtures import Baseline, atimes, capture, declared_path, directed, plant
from traversal_inputs import Inputs, captured_sites
from traversal_observer import TraversalObserver

from rust_cleanup.artefact_vocabulary import AtimeClass, MountClass
from rust_cleanup.provenance_identity import DirectoryIdentity

if typ.TYPE_CHECKING:
    from pathlib import Path

    from traversal_fixtures import Trees

    from rust_cleanup import CleanupOutcome
    from rust_cleanup.artefact_vocabulary import GroupLayout

OBSERVATIONS = frozenset({
    "observe",
    "quiet",
    "extra",
    "cancel",
    "error",
    "disabled",
    "constant",
    "fallback",
    "marker",
    "normal-read",
    "incomplete",
    "refuse",
    "unexpected",
})


def _mode(mode: str) -> str:
    """Validate the fixed schedule's explicit mode before preparing any fixture.

    Returns
    -------
    str
        The selected observation or directed fault.
    """
    parts = mode.split(":")
    require(len(parts) in {2, 3}, "invalid mode components")
    require(parts[0] in OBSERVATIONS, "unknown observation mode")
    require(parts[1] in {"off", "preview", "mutate"}, "unknown sweep mode")
    require(parts[2:] in ([], ["unavailable"]), "unknown identity evidence")
    return parts[0]


def _observer(trees: Trees, observation: str) -> TraversalObserver:
    """Bind private process input and the named source mount evidence.

    Returns
    -------
    TraversalObserver
        Both fixture adapters are declared; neither is native qualification.
    """
    processes = trees.root.parent / "processes"
    processes.mkdir()
    observer = TraversalObserver(
        trees.root, processes, mode="quiet" if observation == "quiet" else "observe"
    )
    if observation == "disabled":
        observer.mount_evidence = MountClass(AtimeClass.DISABLED)
    return observer


def _interruption(observation: str) -> BaseException | None:
    """Construct the exact directed failure identity before observation.

    Returns
    -------
    BaseException | None
        Only cancel/error rows deliberately interrupt held revalidation.
    """
    if observation == "cancel":
        return KeyboardInterrupt("owned traversal cancellation")
    return ValueError("owned traversal failure") if observation == "error" else None


def _predicted_answers(inputs: Inputs) -> list[tuple[Path, DirectoryIdentity | None]]:
    """Declare the expected enrolment answers before any whole removal.

    Returns
    -------
    list
        One answer per original target, or none for a preview.
    """
    if inputs.operation == "preview":
        return []
    answers = []
    for target in inputs.trees.targets:
        info = target.lstat()
        value = None
        if not inputs.mode.endswith(":unavailable"):
            value = DirectoryIdentity(info.st_dev, info.st_ino, 1, 1)
        answers.append((target, value))
    return answers


def _observe(inputs: Inputs) -> CleanupOutcome | None:
    """Preserve the original error and restore every captured adapter.

    Returns
    -------
    CleanupOutcome | None
        Actual result, or None only for the exact expected interruption.
    """
    installed = captured_sites()
    sys.addaudithook(inputs.observer.hook)
    try:
        with directed(inputs.trees.root.parent, inputs.trees, inputs.observation):
            outcome = inputs.run()
    except BaseException as error:
        if inputs.failure is None:
            raise
        require(error is inputs.failure, "original traversal exception changed")
        return None
    finally:
        require(installed == captured_sites(), "traversal adapter leaked")
    require(inputs.failure is None, "directed interruption was not reached")
    return outcome


def _validate(
    inputs: Inputs, baseline: Baseline, outcome: CleanupOutcome | None
) -> None:
    """Refuse incomplete evidence before projecting any successful row."""
    if outcome is not None:
        if inputs.observation == "incomplete":
            require(
                outcome.discovery_failed, "unreadable fixture did not fail discovery"
            )
        else:
            require(
                outcome.scanned == len(inputs.trees.targets),
                "the declared target inventory was not reached",
            )
            require(not outcome.discovery_failed, "fixture discovery was incomplete")
    unknown = [
        path
        for _, path in inputs.observer.raw
        if not declared_path(path, inputs.trees, baseline.declared)
    ]
    require(not unknown, "undeclared raw traversal: " + repr(unknown[:3]))
    if inputs.trees.retained.is_dir():
        released_guards(inputs.trees.root.parent, inputs.trees.retained)


def _physical(inputs: Inputs, baseline: Baseline, layout: GroupLayout) -> dict:
    """Inspect physical survivors only after the observer is inactive.

    Returns
    -------
    dict
        Independent identities, bytes, removal complement and judged times.
    """
    trees = inputs.trees
    return {
        "cold_removed": not trees.cold.exists(),
        "fallback_removed": not trees.fallback.exists(),
        "retained_exists": trees.retained.is_dir(),
        "retained_unchanged": _everything(trees.retained)
        == baseline.payload[trees.retained],
        "group_removed": all(
            not os.path.lexists(trees.retained / name) for name in ORDER[layout]
        ),
        "all_unchanged": all(
            _everything(target) == baseline.payload[target] for target in trees.targets
        ),
        "survivor_atimes_unchanged": all(
            baseline.times[path] == atime
            for path, atime in atimes(trees.targets).items()
            if path in baseline.times
        ),
    }


def _report(
    inputs: Inputs,
    baseline: Baseline,
    outcome: CleanupOutcome | None,
    layout: GroupLayout,
) -> dict:
    """Keep scope/audit evidence distinct from physical and terminal outcomes.

    Returns
    -------
    dict
        A bounded source row, never an installed or native receipt.
    """
    observer = inputs.observer
    return {
        "layout": layout.value,
        "mode": inputs.mode,
        "scanned": outcome.scanned if outcome else None,
        "deleted": outcome.deleted if outcome else None,
        "discovery_failed": outcome.discovery_failed if outcome else None,
        "exception_identity": inputs.failure is not None and outcome is None,
        "exception": type(inputs.failure).__name__
        if inputs.failure is not None
        else None,
        "physical": _physical(inputs, baseline, layout),
        "groups": [record.state.value for record in outcome.group_records]
        if outcome
        else None,
        "preview_groups": len(outcome.artefacts.planned)
        if outcome and outcome.artefacts
        else None,
        "normal_reads": list(map(str, observer.normal_read_targets)),
        "noatime_refusals": list(map(str, observer.refused_atime_paths)),
        "scopes": observer.summary(),
        "calls": [
            [phase, key, name, n] for (phase, key, name), n in observer.calls.items()
        ],
        "raw": observer.raw,
        "listings": [[kind, path, n] for (kind, path), n in observer.listings.items()],
        "declared": sorted(baseline.declared),
        "targets": {
            name: str(getattr(inputs.trees, name))
            for name in ("cold", "retained", "fallback")
        },
    }


def run(home: Path, layout: GroupLayout, mode: str) -> dict:
    """Run one owned row, restoring inputs before every physical comparison.

    Returns
    -------
    dict
        The unchanged sweep result and independent attribution witnesses.
    """
    observation = _mode(mode)
    trees = plant(
        home,
        layout,
        fallback_group=observation in {"fallback", "marker", "normal-read"},
    )
    observer = _observer(trees, observation)
    baseline = capture(trees, observer.processes)
    inputs = Inputs(trees, observer, mode, _interruption(observation))
    predicted = _predicted_answers(inputs)
    outcome = _observe(inputs)
    if observation in {"observe", "disabled", "quiet"}:
        require(
            collections.Counter(inputs.answers) == collections.Counter(predicted),
            "enrolment identity answers changed",
        )
    _validate(inputs, baseline, outcome)
    return _report(inputs, baseline, outcome, layout)
