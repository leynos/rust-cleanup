"""Opt-in command acceptance over disposable targets and real leases (3.2.1)."""

import dataclasses
import os
import typing as typ
from pathlib import Path

import pytest
import pytest_bdd
from conftest import InactiveBuilds, make_target
from test_artefact_preview import OLD, RECENT, make_group

from rust_cleanup import cli
from rust_cleanup.lease_identity import reclaim_unit
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.sweep import cleanup_selected_roots

if typ.TYPE_CHECKING:
    from rust_cleanup import CleanupOutcome, CleanupRun
    from rust_cleanup.lease_registry import Lease

pytest_bdd.scenarios("features/combined_reclamation.feature")


@dataclasses.dataclass(slots=True)
class Site:
    """One isolated command scope with a real registry and observed results."""

    root: Path
    recent: Path
    registry: LeaseRegistry
    outcomes: list[CleanupOutcome] = dataclasses.field(default_factory=list)
    acquired: list[Path] = dataclasses.field(default_factory=list)

    def command(self, *flags: str) -> CleanupOutcome:
        """Require one successful locked sweep, including on a dry run.

        Returns
        -------
        CleanupOutcome
            The actual sweep result before CLI rendering.
        """
        before = len(self.outcomes)
        status = cli.main(["--artefacts", *flags, str(self.root)])
        assert status == 0, "normal cleanup failed"
        assert len(self.outcomes) == before + 1, "expected one sweep"
        return self.outcomes[-1]

    def preview(self, expected: set[tuple[Path, str]]) -> CleanupOutcome:
        """Check the exact group choices without opening any member for reading.

        Returns
        -------
        CleanupOutcome
            The whole-target plan alongside the preview.
        """
        outcome = self.command("--dry-run")
        assert outcome.artefacts is not None, "no preview"
        groups = outcome.artefacts.planned
        assert {(r.group.target, r.group.hash) for r in groups} == expected, groups
        return outcome


def _intact(target: Path, digit: str) -> None:
    """Check both fingerprint children and the output without renewing atime."""
    unit = digit * 16
    profile = target / "debug"
    fingerprint = profile / ".fingerprint" / f"p-{unit}"
    for name in ("lib-p", "lib-p.json"):
        assert (fingerprint / name).is_file(), fingerprint
    assert (profile / "deps" / f"libp-{unit}.rlib").is_file(), target


@pytest_bdd.given(
    "a recent target with an old group and a fresh group", target_fixture="site"
)
def arrange(tmp_path: Path, isolate_xdg: None, monkeypatch: pytest.MonkeyPatch) -> Site:
    """Set only the host-dependent pressure and build detector answers.

    Returns
    -------
    Site
        The command and its real disposable filesystem.
    """
    root = tmp_path / "synthetic"
    recent = make_target(root, "retained", RECENT)
    site = Site(root, recent, LeaseRegistry())
    assert site.registry.directory.is_relative_to(tmp_path / "state"), "live registry"
    old = make_group(recent, "a", OLD)
    make_group(recent, "b", RECENT)

    def sweep(roots: tuple[Path, ...], run: CleanupRun) -> CleanupOutcome:
        """Run the production sweep only on the intended private root.

        Returns
        -------
        CleanupOutcome
            The result the command must render.
        """
        assert roots == (root,), "unexpected cleanup scope"
        isolated = dataclasses.replace(
            run,
            usage_getter=lambda _: 1.0,
            active_build_detector=InactiveBuilds(),
            lease_guard=site.registry,
        )
        outcome = cleanup_selected_roots(roots, isolated)
        site.outcomes.append(outcome)
        return outcome

    monkeypatch.setattr(cli, "cleanup_selected_roots", sweep)
    site.preview({(recent, old)})
    _intact(recent, "a")
    return site


@pytest_bdd.given("a separate cold target", target_fixture="cold")
def separate(site: Site) -> Path:
    """Create a whole-target candidate outside the recent target's unit.

    Returns
    -------
    Path
        The cold target.
    """
    cold = make_target(site.root, "cold", OLD)
    make_group(cold, "c", OLD)
    preview = site.preview({(site.recent, "a" * 16)})
    assert preview.planned_deletions == (cold,), preview
    return cold


@pytest_bdd.when("the operator runs cleanup with artefacts enabled")
def clean(site: Site) -> None:
    """Run the real command with an explicit mutation request."""
    site.command()


@pytest_bdd.then("the cold target is removed and counted once")
def removed(site: Site, cold: Path) -> None:
    """Group removal must never inflate the whole-target count."""
    assert not cold.exists(), cold
    assert tuple(site.outcomes[-1]) == (2, 1), site.outcomes[-1]


@pytest_bdd.then("only the old group disappears from the recent target")
def reclaimed(site: Site) -> None:
    """Require actual removal of the output and its fingerprint directory."""
    (record,) = site.outcomes[-1].group_records
    assert record.state == "completed", record
    assert record.estimated_bytes > 0, record
    (filesystem,) = site.outcomes[-1].filesystems
    assert filesystem.usage_before == pytest.approx(1.0), filesystem
    assert filesystem.usage_after == pytest.approx(filesystem.usage_before), filesystem
    _intact(site.recent, "b")
    profile = site.recent / "debug"
    assert not (profile / "deps" / f"libp-{'a' * 16}.rlib").exists(), profile
    assert not (profile / ".fingerprint" / f"p-{'a' * 16}").exists(), profile
    assert (site.recent / "build.o").is_file(), site.recent


@pytest_bdd.when("the operator runs cleanup while a builder holds a shared lease")
def while_busy(site: Site) -> None:
    """Hold the descriptor over the whole call and release it even on failure."""
    status, lease = site.registry.acquire_shared(site.recent, wait=False)
    assert status is LeaseStatus.ACQUIRED, status
    assert lease is not None, "missing shared lease"
    try:
        site.command()
    finally:
        lease.release()


@pytest_bdd.then("the lease protects both groups")
def protected(site: Site) -> None:
    """Check that the shared lease caused preservation."""
    outcome = site.outcomes[-1]
    assert outcome.protection_reasons["lease-held"] == 1, outcome
    assert not outcome.group_records, "busy at planning"
    _intact(site.recent, "a")
    _intact(site.recent, "b")


@pytest_bdd.given(
    "two more targets sharing a reclaim unit with one planned whole",
    target_fixture="pair",
)
def shared(site: Site) -> tuple[Path, Path]:
    """Prove both old groups qualify before making one parent cold.

    Returns
    -------
    tuple[Path, Path]
        The whole candidate and its retained sibling.
    """
    root = site.root / "target"
    cold = make_target(root, "cold", RECENT)
    sibling = make_target(root, "sibling", RECENT)
    assert reclaim_unit(cold) == reclaim_unit(sibling) == root, root
    independent = (site.recent, "a" * 16)
    site.preview({
        independent,
        (cold, make_group(cold, "c", OLD)),
        (sibling, make_group(sibling, "d", OLD)),
    })
    os.utime(cold / "build.o", (OLD, OLD))
    preview = site.preview({independent})
    assert preview.planned_deletions == (cold,), preview
    return cold, sibling


@pytest_bdd.when("the cold target gains new activity after planning")
def invalidate(
    site: Site, pair: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Arrange a late write immediately before the real exclusive acquisition."""
    cold, _ = pair
    acquire = site.registry.try_exclusive

    def changed(path: Path) -> tuple[LeaseStatus, Lease | None]:
        """Change the whole candidate before revalidation.

        Returns
        -------
        tuple[LeaseStatus, Lease | None]
            The actual non-blocking registry answer.
        """
        if path == cold:
            os.utime(cold / "build.o", (RECENT, RECENT))
        status, lease = acquire(path)
        if lease is not None:
            site.acquired.append(path)
        return status, lease

    monkeypatch.setattr(site.registry, "try_exclusive", changed)
    site.command()


@pytest_bdd.then("neither target in the shared unit loses a group")
def vetoed(site: Site, pair: tuple[Path, Path]) -> None:
    """Exclude a second lease on the invalidated unit even for the sibling."""
    cold, sibling = pair
    assert site.outcomes[-1].protection_reasons["revalidation-changed"] == 1, cold
    _intact(cold, "c")
    _intact(sibling, "d")
    assert site.acquired == [cold, site.recent], site.acquired


@pytest_bdd.when("the required Cargo lock is missing at cleanup")
def missing_lock(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    """Lose a required lock after the real sweep freezes its plan."""
    acquire = site.registry.try_exclusive

    def disappear(path: Path) -> tuple[LeaseStatus, Lease | None]:
        """Unlink the inner lock before the outer lease is acquired.

        Returns
        -------
        tuple[LeaseStatus, Lease | None]
            The real registry result for the planned unit.
        """
        assert path == site.recent, path
        (path / "debug" / ".cargo-lock").unlink()
        return acquire(path)

    monkeypatch.setattr(site.registry, "try_exclusive", disappear)
    site.command()


@pytest_bdd.then("the group is preserved without removing any member")
def preserved(site: Site) -> None:
    """Check the terminal record as well as the names on disk."""
    (record,) = site.outcomes[-1].group_records
    assert record.state == "preserved", record
    assert not record.completed_members, record
    _intact(site.recent, "a")
    _intact(site.recent, "b")


@pytest_bdd.when("cleanup cannot unlink the fingerprint files")
def fail_metadata(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    """Permit the output unlink and refuse only the known metadata names."""
    unlink = os.unlink

    def refuse(name: str, *, dir_fd: int | None = None) -> None:
        """Inject a failure only at the held directory boundary.

        Raises
        ------
        PermissionError
            When the cleaner tries to delete fingerprint metadata.
        """
        if dir_fd is not None and name in {"lib-p", "lib-p.json"}:
            raise PermissionError(name)
        unlink(name, dir_fd=dir_fd)

    with monkeypatch.context() as fault:
        fault.setattr(os, "unlink", refuse)
        site.command()


@pytest_bdd.then("the failed group records only the removed output")
def partial(site: Site) -> None:
    """Retained metadata still identifies the interrupted unit."""
    (record,) = site.outcomes[-1].group_records
    assert record.state == "failed", record
    tally = site.outcomes[-1].artefact_report
    assert tally is not None, "missing partial report"
    assert tally.counts.failed == tally.counts.completed_member_paths == 1, tally
    assert not tally.counts.completed, tally
    (removed_name,) = record.completed_members
    output = site.recent / "debug" / "deps" / f"libp-{'a' * 16}.rlib"
    assert site.recent / removed_name == output, record
    assert not output.exists(), output
    fingerprint = site.recent / "debug" / ".fingerprint" / f"p-{'a' * 16}"
    for name in ("lib-p", "lib-p.json"):
        assert (fingerprint / name).is_file(), fingerprint
    _intact(site.recent, "b")


@pytest_bdd.when("a builder acquires a shared lease after planning")
def late_builder(site: Site, monkeypatch: pytest.MonkeyPatch) -> None:
    """Allow inspection, then interleave a real competing descriptor."""
    acquire = site.registry.try_exclusive

    def compete(path: Path) -> tuple[LeaseStatus, Lease | None]:
        """Hold the writer descriptor until the exclusive attempt returns.

        Returns
        -------
        tuple[LeaseStatus, Lease | None]
            The registry result with a participating writer.
        """
        status, lease = site.registry.acquire_shared(path, wait=False)
        assert status is LeaseStatus.ACQUIRED, status
        assert lease is not None, status
        try:
            return acquire(path)
        finally:
            lease.release()

    monkeypatch.setattr(site.registry, "try_exclusive", compete)
    (record,) = site.command().group_records
    assert record.reason == "lease-held", record
