"""Planning lists each directory of an accepted target once for activity.

``INV-listings``: a dry run with the production activity walk, less one whose
activity source reads nothing, leaves exactly the walk's listings. The second
run's own listings are discovery's, among them the fallback survey of a
partially cleaned target, which is admission and not planning (design §11.4).
"""

import collections
import dataclasses
import json
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs the probe.
import sys
import time
import typing as typ
from pathlib import Path

import pytest
from conftest import make_target as make_marked
from ext4_support import requires_git
from fallback_support import partial_target
from git_repo_support import init_repository
from hypothesis import example, given, settings
from hypothesis import strategies as st
from lease_support import GrantedLeases
from relisting_support import write_unit
from removal_support import make_target
from sweep_support import inert_sweep

from rust_cleanup.artefact_contracts import ArtefactPolicy
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.holding import HOLDING_PREFIX, MARKER_NAME, marker_text
from rust_cleanup.reclaim import BuildStatus, LeaseStatus

if typ.TYPE_CHECKING:
    from rust_cleanup import CleanupOutcome

_PROBE = Path(__file__).with_name("listing_probe.py")
# What admission lists in a partial target today, with no activity walk.
_ADMISSION = {
    "": 3,
    "/debug": 2,
    "/debug/.fingerprint": 2,
    "/debug/.fingerprint/demo-0123456789abcdef": 2,
    "/debug/deps": 2,
    "/debug/incremental": 1,
}


def _directories(target: Path, root: Path) -> set[str]:
    """Name the directories the activity walk enters, relative to ``root``.

    Returns
    -------
    set[str]
        The target and each directory below it outside a holding directory.
    """
    found = {target, *(path for path in target.rglob("*") if path.is_dir())}
    return {
        path.relative_to(root).as_posix()
        for path in found
        if not path.is_symlink() and HOLDING_PREFIX not in path.as_posix()
    }


def _observed(root: Path, state: Path, source: str) -> dict:
    """Observe planning in a child whose permanent audit hook dies with it.

    Returns
    -------
    dict
        Actual traversal calls and listings, relative to the private root.
    """
    done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv.
        [sys.executable, str(_PROBE), str(root), str(state), source],
        capture_output=True,
        check=True,
        text=True,
        timeout=25,
    )
    seen = json.loads(done.stdout)
    assert seen["interpreter"] == sys.executable, "different child interpreter"
    assert Path(seen["probe"]) == _PROBE.resolve(), "different planning probe"
    package = _PROBE.resolve().parents[1] / "rust_cleanup"
    for module in ("activity", "sweep", "artefact_preview"):
        assert Path(seen[module]).resolve() == package / f"{module}.py", module
    assert seen["planning_finished"], "the probe observed the planning boundary"
    assert seen["scanned"] == 2, "both targets are accepted"
    assert "unplaced" not in seen["listed"], "every listing is placed"
    return seen


def _listed(root: Path, state: Path, source: str) -> collections.Counter[str]:
    """Project the original listing series without changing its denominator.

    Returns
    -------
    collections.Counter[str]
        Listings of each directory, relative to ``root``.
    """
    return collections.Counter(_observed(root, state, source)["listed"])


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_inventory_observer_detects_an_extra_walk_of_one_target(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """Real directory events independently confirm the seeded duplicate call."""
    root = tmp_path / "root"
    targets = {}
    for name in ("first", "second"):
        target = make_marked(root, name, time.time())
        write_unit(target, layout)
        targets[target.relative_to(root).as_posix()] = target
    seen = {}
    for mode in ("default", "off", "constant", "extra"):
        (tmp_path / mode).mkdir()
        seen[mode] = _observed(root, tmp_path / mode, mode)
    _one_inventory(seen["default"]["inventories"], targets)
    _one_inventory(seen["off"]["inventories"], targets)
    assert seen["constant"]["inventories"] == {}, "the comparator reads no inventory"
    assert seen["default"]["listed"] == seen["off"]["listed"], (
        "preview adds no planning traversal"
    )
    _ordinary_listings(seen, targets, root)
    _duplicate_walk(seen, targets, root)
    assert all(path.is_dir() for path in targets.values()), "preview keeps both trees"


def _ordinary_listings(seen: dict, targets: dict[str, Path], root: Path) -> None:
    """Count even walks shared by all modes on these two marked targets."""
    # Discovery enters the root, each project and its target. The lock
    # survey lists the marked target and debug profile once more.
    admission = collections.Counter({".": 1})
    inventory: collections.Counter[str] = collections.Counter()
    for name, target in targets.items():
        admission[target.parent.relative_to(root).as_posix()] += 1
        admission[name] += 2
        admission[f"{name}/debug"] += 1
        inventory.update(_directories(target, root))
    constant = collections.Counter(seen["constant"]["listed"])
    assert constant == admission, "unexpected admission listings"
    normal = collections.Counter(seen["default"]["listed"])
    assert normal == admission + inventory, "unexpected normal planning listings"
    assert normal - constant == inventory, "wrong inventory contribution"


def _one_inventory(calls: dict, targets: dict[str, Path]) -> None:
    """Apply the same fixture-derived one-per-target oracle to every mode."""
    assert calls == collections.Counter(dict.fromkeys(targets, 1)), (
        "one ordinary inventory per accepted target"
    )


def _duplicate_walk(seen: dict, targets: dict[str, Path], root: Path) -> None:
    """Require the call oracle and actual listings to expose the same defect."""
    calls = collections.Counter(seen["extra"]["inventories"])
    assert sorted(calls.values()) == [1, 2], "the mutant repeats exactly one target"
    assert calls.keys() == targets.keys(), "the mutant visits only known targets"
    with pytest.raises(AssertionError, match="one ordinary inventory"):
        _one_inventory(calls, targets)
    (repeated,) = (name for name, count in calls.items() if count == 2)
    changed = collections.Counter(seen["extra"]["listed"])
    original = collections.Counter(seen["default"]["listed"])
    assert not original - changed, "no missing listing can mask the duplicate"
    assert changed - original == collections.Counter(
        _directories(targets[repeated], root)
    ), "the duplicate is a real walk confined to its original target"


@requires_git
def test_planning_lists_each_target_directory_once(tmp_path: Path) -> None:
    """Activity adds one listing of each directory it enters, and no other."""
    root = tmp_path / "root"
    marked = make_target(root / "marked")
    holding = marked / f"{HOLDING_PREFIX}0123456789abcdef"
    (holding / "debug").mkdir(parents=True)
    (holding / MARKER_NAME).write_bytes(marker_text(holding))
    (tmp_path / "elsewhere" / "deeper").mkdir(parents=True)
    (marked / "linked").symlink_to(tmp_path / "elsewhere")
    partial = partial_target(init_repository(root / "repository"))
    expected = _directories(marked, root) | _directories(partial, root)

    walked = _listed(root, tmp_path, "default")
    discovered = _listed(root, tmp_path, "constant")
    unpreviewed = _listed(root, tmp_path, "off")

    assert walked - discovered == collections.Counter(expected), "once each"
    assert walked == unpreviewed, "the preview lists nothing more"
    assert not discovered - walked, "no activity source hides a listing"
    name = partial.relative_to(root).as_posix()
    admitted = {tail: discovered[f"{name}{tail}"] for tail in _ADMISSION}
    assert admitted == _ADMISSION, "admission of a partial target is as it was"


class _Told(GrantedLeases):
    """Build and lease probes that answer as told, and say what they were asked."""

    def __init__(self, states: dict[Path, str], said: list[str]) -> None:
        """Bind each target's state and the warning sink."""
        super().__init__()
        self.states, self.said = states, said

    def detect(self, path: Path) -> BuildStatus:
        """Answer for a build.

        Returns
        -------
        BuildStatus
            ``ACTIVE`` for a target told to be building.
        """
        self.said.append(f"build {path}")
        building = self.states[path] == "build"
        return BuildStatus.ACTIVE if building else BuildStatus.FREE

    def inspect(self, path: Path) -> LeaseStatus:
        """Answer for a lease.

        Returns
        -------
        LeaseStatus
            What the target was told to report.
        """
        self.said.append(f"lease {path}")
        told = {"held": LeaseStatus.BUSY, "unknown": LeaseStatus.UNKNOWN}
        return told.get(self.states[path], LeaseStatus.ACQUIRED)


_STATES = ["free", "build", "held", "unknown", "blind"]
# The last reads a path that is not there, so it raises ``OSError``.
_USAGE = {
    "low": lambda _path: 1.0,
    "high": lambda _path: 99.0,
    "none": lambda path: os.statvfs(path / "absent").f_blocks,
}


def _planted(
    tmp_path: Path, targets: list[tuple[bool, bool, str]]
) -> tuple[dict[Path, str], list[Path]]:
    """Make each target, given as stale, sharing a unit, and its state.

    Returns
    -------
    tuple[dict[pathlib.Path, str], list[pathlib.Path]]
        Each target's state, and the directories left unreadable.
    """
    states, sealed = {}, []
    for number, (stale, shared, state) in enumerate(targets):
        parent = tmp_path / ("target" if shared else "apart")
        made = make_marked(parent, str(number), 1.0 if stale else time.time())
        states[made] = state
        if state == "blind":
            sealed.append(made / "sealed")
            sealed[-1].mkdir(mode=0)
    return states, sealed


def _swept(
    roots: tuple[Path, ...], states: dict[Path, str], **options: object
) -> tuple[CleanupOutcome, list[str]]:
    """Return one dry run's outcome, the group projections apart, and what was said.

    Each project is its own scan root, never a target itself, so the order of
    the roots interleaves the units.

    Returns
    -------
    tuple[rust_cleanup.CleanupOutcome, list[str]]
        The outcome, then the warnings and probe questions in order.
    """
    said: list[str] = []
    told = _Told(states, said)
    outcome = inert_sweep(
        roots,
        roots[0].parent,
        dry_run=True,
        activity_getter=None,
        active_build_detector=told,
        lease_guard=told,
        warn=said.append,
        **options,
    )
    assert (outcome.artefact_report is None) == (outcome.artefacts is None), outcome
    return dataclasses.replace(outcome, artefacts=None, artefact_report=None), said


@settings(max_examples=40)
@given(
    targets=st.lists(
        st.tuples(st.booleans(), st.booleans(), st.sampled_from(_STATES)), max_size=4
    ),
    order=st.permutations(range(4)),
    usage=st.sampled_from(sorted(_USAGE)),
)
@example(targets=[(False, False, "free")] * 2, order=(0, 1, 2, 3), usage="none")
@example(
    targets=[(True, True, "free"), (True, False, "build"), (True, True, "held")],
    order=(0, 1, 2, 3),
    usage="low",
)
def test_the_preview_pass_plans_the_same_whole_targets(
    tmp_path_factory: pytest.TempPathFactory,
    targets: list[tuple[bool, bool, str]],
    order: list[int],
    usage: str,
) -> None:
    """The group projections apart, the outcome and the warnings are equal."""
    tmp_path = tmp_path_factory.mktemp("plans")
    states, sealed = _planted(tmp_path, targets)
    found = list(states)
    roots = tuple(found[index].parent for index in order if index < len(found))
    now = time.time()
    try:
        previewed, plain = (
            _swept(
                roots or (tmp_path,),
                states,
                usage_getter=_USAGE[usage],
                now=now,
                config=dataclasses.replace(
                    DEFAULT_CONFIG, artefacts=ArtefactPolicy(enabled=enabled)
                ),
            )
            for enabled in (True, False)
        )
    finally:
        for directory in sealed:
            directory.chmod(0o700)

    assert plain[0].scanned == len(targets), "every target is found"
    assert previewed == plain, targets
