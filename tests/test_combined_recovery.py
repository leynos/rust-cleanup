"""Run the pressure corpus via the opt-in command on real disposable trees."""

import dataclasses
import typing as typ
from pathlib import Path

import pytest
import pytest_bdd
from conftest import InactiveBuilds, recorded_lines, synthetic_identity
from pytest_bdd import parsers
from test_artefact_preview import NOW, OLD, _target, make_group
from test_combined_reclamation import Site
from test_group_pressure_faults import (
    READINGS,
    RECOVERED,
    UNAVAILABLE,
    History,
    _fail_unlink,
    _output,
)

from rust_cleanup import cli
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.pressure import Mode
from rust_cleanup.state import StateStore
from rust_cleanup.sweep import cleanup_selected_roots

if typ.TYPE_CHECKING:
    from rust_cleanup import CleanupOutcome, CleanupRun
    from rust_cleanup.lease_handle import Lease
    from rust_cleanup.reclaim import LeaseStatus

pytest_bdd.scenarios("features/combined_recovery.feature")
_CASES = {
    **READINGS,
    "critical-equality": (97, 90, 89),
    "lost-after-partial": READINGS["reread-fails"],
    "lost-after-whole": READINGS["reread-fails"],
}
_RESULTS = {
    "R": ("preserved", RECOVERED, 0),
    "U": ("preserved", UNAVAILABLE, 0),
    "C": ("completed", None, 4),
    "F": ("failed", "removal-failed", 1),
}


@dataclasses.dataclass(slots=True)
class Scenario:
    """Bind the script and expected positions to the private command."""

    site: Site
    history: History
    readings: tuple[float | None, ...]
    whole: Path | None
    groups: list[tuple[Path, str, str]]
    status: int = -1
    stdout: str = ""
    stderr: str = ""


@pytest_bdd.given(
    parsers.parse("eligible groups and the pressure history {history}"),
    target_fixture="case",
)
def arrange(
    tmp_path: Path, isolate_xdg: None, monkeypatch: pytest.MonkeyPatch, history: str
) -> Scenario:
    """Keep a real independent follower beyond every interrupted profile.

    Returns
    -------
    Scenario
        The command inputs, with a recent member under the critical cutoff.
    """
    first = _target(tmp_path, "first")
    site = Site(tmp_path / "root", first, LeaseRegistry(tmp_path / "leases"))
    readings = _CASES[history]
    whole = _target(tmp_path, "cold", OLD) if "whole" in history else None
    groups = [(first, "a", "debug")]
    if history in {"partial-failure-reread", "lost-after-partial"}:
        _fail_unlink(monkeypatch, first, "partial")
    if history != "equality-does-not-recover":
        if whole is None:
            groups.append((first, "b", "release"))
        if history in {"artefact-batch-recovers", "critical-equality"}:
            groups.append((first, "c", "release"))
        groups.append((_target(tmp_path, "later"), "d", "debug"))
    for offset, (target, digit, profile) in enumerate(groups):
        make_group(target, digit, OLD + offset, profile)
    return Scenario(
        site, History(tmp_path, {tmp_path: readings}), readings, whole, groups
    )


@pytest_bdd.when("the operator previews and runs combined cleanup")
def run_command(
    case: Scenario, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Provide only the private ports while keeping the command and guards."""
    site = case.site
    script = case.history
    acquire = site.registry.try_exclusive
    preview_script = History(script.root, {script.root: case.readings[:1]})

    def lease(path: Path) -> tuple[LeaseStatus, Lease | None]:
        """Trace even a lease acquired without any subsequent unlink.

        Returns
        -------
        tuple
            The registry result.
        """
        site.acquired.append(path)
        return acquire(path)

    def sweep(roots: tuple[Path, ...], run: CleanupRun) -> CleanupOutcome:
        """Constrain both commands to the intended fixture.

        Returns
        -------
        CleanupOutcome
            The actual production sweep.
        """
        assert roots == (site.root,), roots
        isolated = dataclasses.replace(
            run,
            now=NOW,
            monotonic=lambda: 0.0,
            active_build_detector=InactiveBuilds(),
            lease_guard=site.registry,
            usage_getter=(preview_script if run.dry_run else script).usage,
            identity_getter=lambda _: synthetic_identity(script.root),
            state_store=StateStore(script.root / "saved.json"),
        )
        outcome = cleanup_selected_roots(roots, isolated)
        site.outcomes.append(outcome)
        return outcome

    monkeypatch.setattr(site.registry, "try_exclusive", lease)
    monkeypatch.setattr(cli, "cleanup_selected_roots", sweep)
    preview = site.preview({(t, d * 16) for t, d, _ in case.groups})
    assert preview.planned_deletions == ((case.whole,) if case.whole else ()), preview
    assert not site.acquired, site
    assert not preview_script.streams[script.root], preview_script
    assert script.saved(script.root) is None, script
    assert not any(
        str(r["operation"]).startswith("artefact_")
        for r in recorded_lines(capsys.readouterr().err)
    ), "preview emitted mutation events"
    case.status = cli.main(["--artefacts", "--verbose", str(site.root)])
    case.stdout, case.stderr = capsys.readouterr()
    assert len(site.outcomes) == 2, site


@pytest_bdd.then(
    parsers.parse("the command exits with {status:d} and records the stage as {stage}")
)
def state_and_events(case: Scenario, status: int, stage: str) -> None:
    """Keep removal failure independent of measured recovery."""
    script = case.history
    assert case.status == status, case.stderr
    assert not script.streams[script.root], script.reads
    mode = Mode.CRITICAL if case.readings[0] == 97 else Mode.PRESSURE
    lost = case.readings[-1] is None
    assert script.saved(script.root) == (None if lost else mode), script
    assert ("filesystem usage is unavailable" in case.stderr) == lost, case
    events = recorded_lines(case.stderr)
    spans = [
        r
        for r in events
        if r["operation"]
        in {"artefact_inventory", "artefact_deletion", "recovery_watermark"}
    ]
    assert [(r["operation"], r["lifecycle"]) for r in spans] == [
        ("artefact_inventory", "start"),
        ("artefact_inventory", "finish"),
        ("artefact_deletion", "start"),
        ("artefact_deletion", "finish"),
        ("recovery_watermark", "finish"),
    ], spans
    _, inventory, _, deletion, recovery = spans
    assert inventory["groups_planned"] == len(case.groups), inventory
    assert inventory["groups_outside_mode"] == 0, inventory
    assert deletion["mode"] == recovery["mode"] == mode, deletion
    assert deletion["outcome"] == stage, deletion
    assert recovery["outcome"] == ("not_reached" if status else "reached"), recovery


@pytest_bdd.then(parsers.parse("the observed removals and protections match {result}"))
def effects(case: Scenario, result: str) -> None:
    """Check every terminal record against its paths and the public totals."""
    site = case.site
    outcome = site.outcomes[-1]
    assert tuple(outcome) == (
        len({t for t, _, _ in case.groups}) + int(bool(case.whole)),
        int(bool(case.whole)),
    ), case
    if case.whole:
        assert not case.whole.exists(), case
    assert site.acquired == [case.whole or site.recent], site
    for record, (target, digit, profile), code in zip(
        outcome.group_records, case.groups, result, strict=True
    ):
        assert record.group.target == target, record
        assert record.group.hash == digit * 16, record
        assert (record.state, record.reason, len(record.completed_members)) == _RESULTS[
            code
        ], record
        assert _output(target, digit, profile).exists() == (code in "RU"), profile
        directory = target / profile / ".fingerprint" / f"p-{digit * 16}"
        assert directory.exists() == (code != "C"), (
            "directory.exists() == (code != 'C')"
        )
        for member in ("lib-p", "lib-p.json"):
            assert (directory / member).exists() == (code != "C"), (
                "(directory / member).exists() == (code != 'C')"
            )
    completed, failed = result.count("C"), result.count("F")
    kept = len(result) - completed - failed
    removed = completed * 4 + failed
    assert ("some artefact members could not be removed" in case.stderr) == bool(
        failed
    ), case
    assert (
        f"Artefact groups: {len(result)} planned, {completed} completed, "
        f"{failed} failed, {kept} preserved." in case.stdout
    ), case
    assert f"Member paths removed: {removed} " in case.stdout, case
    deletion = next(
        r
        for r in recorded_lines(case.stderr)
        if r["operation"] == "artefact_deletion" and r["lifecycle"] == "finish"
    )
    assert deletion["groups_completed"] == completed, deletion
    assert deletion["groups_failed"] == failed, deletion
    assert deletion["groups_preserved"] == kept, deletion
    assert deletion["completed_member_paths"] == removed, deletion
