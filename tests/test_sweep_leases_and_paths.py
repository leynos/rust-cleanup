"""A whole sweep: what it reports of its leases, and whom it protects.

Each case runs the sweep over a real tree with its own registry or process
table, and scripts only what decides eligibility.
"""

import typing as typ

from conftest import RecordingSink, make_target
from sweep_support import inert_sweep

from rust_cleanup import path_resolution
from rust_cleanup.active_build import ProcActiveBuildDetector
from rust_cleanup.lease_registry import LeaseRegistry, default_registry_path
from rust_cleanup.lease_sidecar import digest
from rust_cleanup.observability import EventEmitter

if typ.TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_a_sweep_reports_a_sidecar_it_cannot_publish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The failure is counted and warned of, and the lock still serves."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    target = make_target(tmp_path / "root", "crate", 1).resolve()
    # One lease first, so that the registry is made as private as it must be.
    _status, lease = LeaseRegistry().try_exclusive(target)
    assert lease is not None, "no lease"
    lease.release()
    sidecar = default_registry_path() / f"{digest(target)}.unit"
    sidecar.unlink()
    sidecar.mkdir()
    sink, warnings = RecordingSink(), []

    outcome = inert_sweep(
        tmp_path / "root",
        tmp_path,
        lease_guard=None,
        events=EventEmitter(sink=sink),
        warn=warnings.append,
    )

    assert outcome.deleted == 1, "the unpublished sidecar stopped the deletion"
    reported = [
        record.get("outcome")
        for record in sink.records
        if record["operation"] == "sidecar_publication"
    ]
    assert reported == ["failed"], f"not reported once: {reported}"
    said = [line for line in warnings if "sidecar" in line]
    assert said == [
        f"unit sidecar not published: unit={digest(target)} step=replace"
    ], f"not warned of by digest and step: {said}"


def _build(table: Path, number: int, cwd: Path, argument: Path) -> None:
    """Write one build process that names ``argument``."""
    process = table / str(number)
    process.mkdir(parents=True)
    (process / "comm").write_text("cargo\n", encoding="utf-8")
    (process / "cmdline").write_bytes(f"rustc\0{argument}\0".encode())
    (process / "environ").write_bytes(b"")
    (process / "cwd").symlink_to(cwd)


def test_a_link_made_between_two_lookups_still_protects_its_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A lookup that failed for one build is made again for the next.

    No real process table can be made to create the link between the two
    lookups, so the table is written out and the link is made as the first
    lookup returns.
    """
    target = make_target(tmp_path / "root", "crate", 1)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    link = tmp_path / "link"
    table = tmp_path / "proc"
    for number in (1, 2):
        _build(table, number, elsewhere, link / "output")
    real = path_resolution.resolve_argument

    def then_link(argument: str) -> Path:
        """Resolve, and only then make the link.

        Returns
        -------
        pathlib.Path
            The path as it resolved before the link was there.
        """
        resolved = real(argument)
        if not link.is_symlink():
            link.symlink_to(target)
        return resolved

    monkeypatch.setattr(path_resolution, "resolve_argument", then_link)

    def snapshot() -> ProcActiveBuildDetector:
        """Snapshot the table with the link not yet made.

        Returns
        -------
        ProcActiveBuildDetector
            The snapshot.
        """
        link.unlink(missing_ok=True)
        return ProcActiveBuildDetector.snapshot(table)

    outcome = inert_sweep(tmp_path / "root", tmp_path, detector_factory=snapshot)

    assert outcome.deleted == 0, "a tree a build names was deleted"
    assert outcome.protection_reasons["active-build"] == 1, "not seen as active"
    assert target.exists(), "the target is gone"
