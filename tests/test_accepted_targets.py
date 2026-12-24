"""Contracts for targets the base rule accepts on its own evidence.

The fallback's vetoes protect directories that only the fallback admitted. A
target that carries Cargo's cache marker or its own layout needs no such
admission, so a manifest, a link, repository metadata, or a very large tree
beneath it must not keep it, and the sweep must not survey it at all.
"""

import typing as typ

import pytest
from deletion_support import RecordingDeleter
from ext4_support import requires_git
from fallback_support import partial_target
from git_repo_support import init_repository
from sweep_support import inert_sweep

from rust_cleanup import fallback_survey, sweep_enrolment
from rust_cleanup.active_build import BuildStatus
from rust_cleanup.discovery import fallback_check, scan_target_dirs

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def _marked(target: Path) -> None:
    """Mark ``target`` with the cache directory tag."""
    target.mkdir(parents=True)
    (target / "CACHEDIR.TAG").touch()


def _cargo_layout(target: Path) -> None:
    """Give ``target`` the root metadata and a profile Cargo writes."""
    (target / "debug" / "deps").mkdir(parents=True)
    (target / ".rustc_info.json").write_text("{}", encoding="utf-8")


def _holds(*parts: str) -> cabc.Callable[[Path], None]:
    """Return a change writing one file at ``parts`` below a target.

    Returns
    -------
    collections.abc.Callable[[pathlib.Path], None]
        The change.
    """

    def write(target: Path) -> None:
        """Write the file below ``target``."""
        path = target.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")

    return write


def _holds_symlink(target: Path) -> None:
    """Link from inside ``target`` to a sibling directory outside it."""
    outside = target.parent / "outside"
    outside.mkdir()
    (outside / "keep").touch()
    (target / "escape").symlink_to(outside, target_is_directory=True)


def _holds_many_entries(target: Path) -> None:
    """Give ``target`` more entries than the survey's (shrunken) budget."""
    for index in range(8):
        (target / f"object-{index}").touch()


_CONTENTS = {
    "plain": lambda _target: None,
    "packaged-manifest": _holds("package", "demo-0.1.0", "Cargo.toml"),
    "nested-lockfile": _holds("tests", "trybuild", "Cargo.lock"),
    "symlink": _holds_symlink,
    "nested-repository": _holds("tmp", "checkout", ".git"),
    "over-budget": _holds_many_entries,
}


@pytest.mark.parametrize("layout", [_marked, _cargo_layout], ids=["marked", "layout"])
@pytest.mark.parametrize("change", _CONTENTS.values(), ids=_CONTENTS.keys())
def test_an_accepted_target_is_deleted_whatever_it_holds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    layout: cabc.Callable[[Path], None],
    change: cabc.Callable[[Path], None],
) -> None:
    """Discovery and the pre-deletion check both accept it on the base rule."""
    monkeypatch.setattr(fallback_survey, "MAX_ENTRIES", 6)
    root = tmp_path / "root"
    target = root / "crate" / "target"
    layout(target)
    change(target)

    outcome = inert_sweep(root, tmp_path)

    assert outcome.deleted == 1, (
        f"kept: {outcome.omissions!r} {outcome.protection_reasons!r}"
    )
    assert not target.exists(), "the accepted target survived"
    if change is _holds_symlink:
        assert (target.parent / "outside" / "keep").exists(), "the link was followed"


def test_a_linked_scan_root_does_not_change_the_answer(tmp_path: Path) -> None:
    """Acceptance is remembered by canonical path, not by the walked name."""
    target = tmp_path / "real" / "crate" / "target"
    _marked(target)
    _holds("package", "Cargo.toml")(target)
    linked = tmp_path / "linked"
    linked.symlink_to(tmp_path / "real", target_is_directory=True)

    outcome = inert_sweep(linked, tmp_path)

    assert outcome.deleted == 1, f"kept: {outcome.protection_reasons!r}"


def test_an_ordinary_target_is_never_surveyed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No step of a real sweep walks an accepted target for vetoes.

    The record is scripted so that enrolment reaches both of its admission
    checks on every filesystem.
    """

    def forbid(root: Path, *_args: object) -> None:
        """Fail the case if anything surveys a tree."""
        pytest.fail(f"an accepted target was surveyed: {root}")

    class _Store:
        """A provenance store that only notes what it is asked to record."""

        def read(self, _path: Path) -> None:
            """Hold no record."""

        def enrol(self, path: Path, _identity: object = None) -> Path:
            """Note ``path``.

            Returns
            -------
            pathlib.Path
                A stand-in for the stored record.
            """
            enrolled.append(path)
            return path

    enrolled: list[Path] = []
    monkeypatch.setattr(fallback_survey, "_walk", forbid)
    monkeypatch.setattr(sweep_enrolment, "directory_identity", lambda _path: object())
    target = tmp_path / "root" / "target"
    _marked(target)

    outcome = inert_sweep(
        tmp_path / "root",
        tmp_path,
        provenance=_Store(),
        delete_directory=RecordingDeleter(),
    )

    assert outcome.deleted == 1, "the target was not reclaimed"
    assert enrolled == [target], "the target was not enrolled"


def _one_of_each(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create a repository with a fallback candidate beside an ordinary target.

    Returns
    -------
    tuple[pathlib.Path, pathlib.Path, pathlib.Path]
        The repository, the partially cleaned target, and the marked target.
    """
    repository = init_repository(tmp_path / "repo")
    ordinary = repository / "other" / "target"
    _marked(ordinary)
    return repository, partial_target(repository), ordinary


@requires_git
def test_discovery_tells_the_two_admissions_apart(tmp_path: Path) -> None:
    """Only a target the base rule accepted is exempt from the vetoes."""
    repository, admitted, ordinary = _one_of_each(tmp_path)

    scan = scan_target_dirs(repository, fallback_check)

    assert set(scan.targets) == {admitted, ordinary}, "a target was not offered"
    assert scan.base_accepted == {ordinary}, "the admissions were confused"


class _GrowsMarkerOnce:
    """A detector that rewrites the partial candidate before its deletion."""

    def __init__(self, candidate: Path) -> None:
        """Bind the candidate the change applies to."""
        self._candidate = candidate.resolve()

    def detect(self, target_path: Path) -> BuildStatus:
        """Add a cache marker and a nested manifest, then report free.

        Returns
        -------
        BuildStatus
            Always ``FREE``, so the evidence check decides.
        """
        if target_path == self._candidate:
            (target_path / "CACHEDIR.TAG").touch()
            _holds("debug", "checkout", "Cargo.toml")(target_path)
        return BuildStatus.FREE


@requires_git
def test_a_fallback_target_that_gains_a_marker_keeps_its_vetoes(
    tmp_path: Path,
) -> None:
    """A cache marker gained after discovery does not buy the exemption."""
    repository, admitted, ordinary = _one_of_each(tmp_path)
    _holds("package", "Cargo.toml")(ordinary)
    detector = _GrowsMarkerOnce(admitted)

    outcome = inert_sweep(repository, tmp_path, detector_factory=lambda: detector)

    assert admitted.exists(), "the changed fallback candidate was deleted"
    assert not ordinary.exists(), "the ordinary target beside it was kept"
    assert outcome.protection_reasons == {"evidence-lost": 1}, (
        f"unexpected protections: {outcome.protection_reasons!r}"
    )
    assert (admitted / "debug" / "checkout" / "Cargo.toml").exists(), "it was emptied"
