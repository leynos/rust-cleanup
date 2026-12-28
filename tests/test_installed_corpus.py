"""Cross-check native selection, guarded deletion and installed physical effects."""

import contextlib
import dataclasses
import fcntl
import time
import typing as typ

import artefact_trees as trees
import installed_support as support
import pytest
import upstream_corpus_support as corpus
from cuprum import Program, ProgramCatalogue, ProjectSettings
from test_installed_cargo_cleanup import verify_counts
from test_installed_corpus_support import (
    BOTH,
    LEGACY,
    LOCKS,
    MODERN,
    TABLE,
    Expected,
    closure,
    prepare,
    spans,
    trial,
)
from test_installed_files import unchanged

from rust_cleanup.activity import inventory_target
from rust_cleanup.artefact_collect import ArtefactCollector
from rust_cleanup.artefact_contracts import ArtefactPolicy
from rust_cleanup.artefact_inventory import Invocation, assemble

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cmd_mox import CmdMox

TREES = {tree["name"]: tree for tree in corpus.CORPUS["trees"]}
ROWS = pytest.mark.parametrize("name", tuple(TREES))
RELEASE = "release/.fingerprint/example-9988776655443322"
UNSUPPORTED = "a build might not restore this kind of file"
MISSING = "a build lock file is missing"
UNLISTED = "there is a build lock that is not recognized"
BUSY = "a build lock is held"
TRIALS = (*LOCKS, "unlisted", "unsupported", "busy", "collision")


def _controls(change: str) -> tuple[dict, Expected]:
    """Put a distinct negative control beside one independently eligible group.

    Returns
    -------
    tuple
        A fresh corpus-like tree and the fixed expectations.
    """
    base = TREES["legacy-names"]
    files = dict(base["files"])
    expected = Expected(LEGACY, 8, BOTH, planning=1, reason=MISSING)
    if change == "collision":
        # A recent modern unit shares the old legacy hash. A second unit is out-only.
        unit = MODERN.replace("850868ef81ac941c", "4ee1367aad25fba0")
        files[f"{unit}/fingerprint/lib-probe"] = 1
        files[f"{unit}/out/probe"] = 5
        files["debug/build/probe/9999999999999999/out/probe"] = 5
        return base | {"files": files}, TABLE["legacy-names"]
    kind = "run-build-script-example" if change == "unsupported" else "lib-example"
    files[f"{RELEASE}/{kind}"] = 5
    files["release/deps/libexample-9988776655443322.rlib"] = 5
    roots = [*LEGACY, RELEASE, "release/deps/libexample-9988776655443322.rlib"]
    match change:
        case "unlisted":
            files["release/.cargo-unknown-lock"] = 5
            expected = dataclasses.replace(expected, reason=UNLISTED)
        case "unsupported":
            expected = dataclasses.replace(expected, reason=UNSUPPORTED)
        case "busy":
            expected = dataclasses.replace(
                expected, planning=0, reason=BUSY, busy=RELEASE
            )
    return base | {"files": files, "ours_selected": roots}, expected


def _inventory(target: Path, now: float, expected: Expected) -> None:
    """Compare the real walk and assembler with a handwritten closure."""
    collector = ArtefactCollector(target)
    inventory = inventory_target(target, collector)
    result = assemble(
        inventory,
        collector,
        Invocation(now, ArtefactPolicy(), trees.WORKING),
        renewed=False,
    )
    assert result.unavailable is None, result.unavailable
    assert len(result.groups) == int(bool(expected.roots)) + int(bool(expected.busy)), (
        expected
    )
    wanted = set(expected.roots)
    if expected.busy:
        wanted.update({RELEASE, "release/deps/libexample-9988776655443322.rlib"})
    assert {name for g in result.groups for name in g.roots} == wanted, wanted
    assert sum(n for _, n in result.preserved_groups) == expected.planning, (
        result.preserved_groups
    )
    before = {p: p.lstat() for p in target.rglob("*")}
    assert len(closure(target, expected, before)) == expected.entries, expected


def test_corpus_denominators() -> None:
    """Five groups, eleven roots and thirty-four entries are different counts."""
    assert len(TREES) == len(corpus.CORPUS["trees"]) == 12, TREES.keys()
    assert TABLE.keys() == TREES.keys(), TREES.keys()
    assert sum(bool(row.roots) for row in TABLE.values()) == 5, "incorrect group count"
    assert sum(len(row.roots) for row in TABLE.values()) == 11, "incorrect root count"
    assert sum(row.entries for row in TABLE.values()) == 34, "incorrect member count"


@ROWS
def test_installed_expectations(name: str, tmp_path: Path) -> None:
    """Production grouping and age alone may select no-output fingerprints."""
    now = float(int(time.time()))
    expected = TABLE[name]
    target = prepare(TREES[name], tmp_path, now, expected)
    _inventory(target, now, expected)


@pytest.mark.parametrize("change", TRIALS)
def test_protected_profile_selection(change: str, tmp_path: Path) -> None:
    """A busy profile remains selectable until actual guard acquisition."""
    now = float(int(time.time()))
    tree, expected = _controls(change)
    target = prepare(tree, tmp_path, now, expected)
    if change in LOCKS:
        (target / "release" / change).unlink()
    _inventory(target, now, expected)


@pytest.mark.parametrize("change", ["left", "over-deleted", "new"])
def test_deleted_closure_controls(change: str, tmp_path: Path) -> None:
    """Catch an old output left, a retained entry lost or an unexpected name."""
    expected = TABLE["per-unit-names"]
    target = prepare(
        TREES["per-unit-names"], tmp_path, float(int(time.time())), expected
    )
    before = {p: p.lstat() for p in target.rglob("*")}
    removed = closure(target, expected, before)
    after = {p: info for p, info in before.items() if p not in removed}
    match change:
        case "left":
            output = target / MODERN / "out/probe"
            after[output] = before[output]
        case "over-deleted":
            del after[target / "debug/build/probe/0123456789abcdef/extra"]
        case _:
            after[target / "surprise"] = before[target / "recent-sentinel"]
    with pytest.raises(AssertionError, match="wrong removal set"):
        unchanged(before, after, removed)


def test_empty_reference_is_not_agreement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cmd_mox: CmdMox
) -> None:
    """A successful empty reference must still name the examined target."""
    monkeypatch.setattr(corpus, "BUILD", tmp_path)
    sweep = Program("fixture-sweep")
    catalogue = ProgramCatalogue(projects=[ProjectSettings("test", (sweep,), (), ())])
    monkeypatch.setattr(corpus, "SWEEP", sweep)
    monkeypatch.setattr(corpus, "CATALOGUE", catalogue)
    cmd_mox.stub(sweep).returns(stdout="", exit_code=0)
    with pytest.raises(RuntimeError, match=r"^$"):
        corpus.upstream_select(tmp_path, "cargo")


@pytest.fixture(scope="session")
def candidate() -> support.Candidate:
    """Require a separately admitted wheel for destructive trials.

    Returns
    -------
    Candidate
        A pinned installation.
    """
    assert __debug__, "installed mutation requires assertions"
    return support.require_candidate()


@ROWS
@pytest.mark.cargo_witness
def test_installed_copy(name: str, candidate: support.Candidate) -> None:
    """No read by the reference binary can renew an installed copy's evidence."""
    with candidate.case() as case:
        now = float(int(time.time()))
        expected = TABLE[name]
        prepare(TREES[name], case.project, now, expected)
        trial(case, name, expected, now)


@pytest.mark.parametrize("change", TRIALS)
@pytest.mark.cargo_witness
def test_installed_controls(change: str, candidate: support.Candidate) -> None:
    """Prove both non-deletion and a real removal under each adverse profile."""
    with candidate.case() as case, contextlib.ExitStack() as stack:
        now = float(int(time.time()))
        tree, expected = _controls(change)
        target = prepare(tree, case.project, now, expected)
        if change in LOCKS:
            (target / "release" / change).unlink()
        if change == "busy":
            # Holding .cargo-lock instead invokes the wider whole-unit veto.
            lock = stack.enter_context(
                (target / "release/.cargo-build-lock").open("rb")
            )
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        trial(case, change, expected, now)


@pytest.mark.parametrize(
    "change",
    [
        "correlation",
        "foreign",
        "failed",
        "preview",
        "preserved",
        "completed",
        "lost",
        "extra",
    ],
)
def test_receipts_disagree_with_member_oracle(change: str) -> None:
    """Both missing and inflated group counters invalidate a physical success."""
    common: dict[str, object] = {"correlation": "r", "dry_run": False}
    events = [
        common | {"operation": op, "lifecycle": phase, "outcome": "completed"}
        for op in ("artefact_inventory", "filesystem_decision", "artefact_deletion")
        for phase in ("start", "finish")
    ]
    expected = TABLE["mixed-profile"]
    events[1].update(
        groups_planned=1,
        groups_preserved=1,
        targets_unexamined=0,
        groups_outside_mode=0,
    )
    events[-1].update(
        groups_completed=1,
        groups_preserved=0,
        groups_failed=0,
        completed_member_paths=6,
        affected_retained_targets=1,
    )
    good = support.Observation("", "", tuple(events), 0.1, 0)
    spans(good, expected)
    verify_counts(good, expected.entries)
    match change:
        case "foreign":
            events[2]["correlation"] = events[3]["correlation"] = "unrelated"
        case "failed":
            events[-1]["outcome"] = "failed"
        case "preview":
            events[0]["dry_run"] = True
        case "correlation":
            events[-1]["correlation"] = "other"
        case "preserved":
            events[-1]["groups_preserved"] = 1
        case "completed":
            events[-1]["completed_member_paths"] = 1
        case "lost":
            events.pop()
        case _:
            events.append(events[-1])
    bad = dataclasses.replace(good, events=tuple(events))
    with pytest.raises(AssertionError):
        spans(bad, expected)
    with pytest.raises(AssertionError):
        verify_counts(bad, expected.entries)
