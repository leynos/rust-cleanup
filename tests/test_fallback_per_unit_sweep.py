"""Sweep-level contracts for a fallback target in the per-unit layout.

Discovery reads the units. The check before deletion judges their shape only
where the base rule now accepts the candidate, and keeps the refusal for a
directory the fallback admitted; any other candidate is surveyed again in full.
"""

import typing as typ

import pytest
from cargo_fixture_support import RUSTC_METADATA_MAGIC, write_incremental_session
from ext4_support import requires_git
from git_repo_support import init_repository
from sweep_support import inert_sweep
from test_fallback_sweep import _MutateOnce

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

_UNIT = "debug/build/demo/0123456789abcdef"


def _per_unit_candidate(tmp_path: Path, nested: str = "") -> tuple[Path, Path]:
    """Create a partly cleaned per-unit target the fallback admits.

    The profile lies in the candidate, or in the target ``nested`` inside it.

    Returns
    -------
    tuple[Path, Path]
        The repository and the candidate inside it.
    """
    repository = init_repository(tmp_path / "repo")
    candidate = repository / "target"
    holder = candidate / nested
    out = holder / _UNIT / "out"
    out.mkdir(parents=True)
    (out / "libdemo.rmeta").write_bytes(RUSTC_METADATA_MAGIC + bytes(24))
    write_incremental_session(holder / "debug")
    return repository, candidate


def _add_unit_entry(target: Path) -> None:
    """Put something Cargo would not into a unit directory."""
    (target / _UNIT / "notes.txt").write_text("keep", encoding="utf-8")


def _mark_and_add_unit_entry(target: Path) -> None:
    """Gain the cache marker as well, which the base rule alone would accept."""
    (target / "CACHEDIR.TAG").touch()
    _add_unit_entry(target)


@requires_git
@pytest.mark.parametrize("nested", ["", "llvm-cov-target"], ids=["direct", "nested"])
def test_a_per_unit_target_is_deleted_by_a_real_sweep(
    tmp_path: Path, nested: str
) -> None:
    """The per-unit admission survives the pre-deletion evidence re-check."""
    repository, candidate = _per_unit_candidate(tmp_path, nested)

    outcome = inert_sweep(repository, tmp_path)

    assert outcome.deleted == 1, "the per-unit target was not deleted"
    assert not candidate.exists(), "the per-unit target is still there"


@requires_git
@pytest.mark.parametrize(
    "mutate",
    [_add_unit_entry, _mark_and_add_unit_entry],
    ids=["unit-entry", "marker-and-unit-entry"],
)
def test_a_unit_refusal_holds_for_a_directory_the_fallback_admitted(
    tmp_path: Path, mutate: cabc.Callable[[Path], None]
) -> None:
    """A cache marker gained after discovery does not switch the refusal off."""
    repository, candidate = _per_unit_candidate(tmp_path)
    detector = _MutateOnce(mutate)

    outcome = inert_sweep(repository, tmp_path, detector_factory=lambda: detector)

    assert candidate.exists(), "the refused target was removed"
    assert outcome.protection_reasons["evidence-lost"] == 1, (
        f"the re-check did not refuse it: {outcome.protection_reasons!r}"
    )


@requires_git
def test_a_target_the_base_rule_accepted_never_sees_the_unit_refusal(
    tmp_path: Path,
) -> None:
    """Its marker was there at discovery, so the fallback never vouched for it."""
    repository, candidate = _per_unit_candidate(tmp_path)
    _mark_and_add_unit_entry(candidate)

    outcome = inert_sweep(repository, tmp_path)

    assert outcome.deleted == 1, "the marked target was kept"
