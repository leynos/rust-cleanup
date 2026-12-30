"""Challenge phase custody and uncertainty with real private fixture entries.

Run both Cargo grammars through the bounded child. Separately exercise the
release oracle with an unlocked replacement so a successful fresh claim
cannot hide loss of the original name.
"""

import typing as typ

import phase_claims
import phase_observer
import pytest
import test_phase_observer as phases
from phase_claims import Claims
from profile_guard_support import make_profile

from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.provenance_identity import DirectoryIdentity
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("layout", list(GroupLayout))
@pytest.mark.parametrize("mode", ["observe", "root-error", "entry-error"])
def test_process_observations(tmp_path: Path, layout: GroupLayout, mode: str) -> None:
    """A returned detector may still lack complete process evidence."""
    seen = phases._run(tmp_path / "case", layout, mode)
    phases._protected(seen)
    phases._placed(seen, mode)
    opening = seen["opening"]
    for name in ("factory", "snapshot-attempt", "snapshot"):
        assert opening[name] == 1, opening
    for name in ("entry-attempt", "entry", "uncertain"):
        assert opening[name] == 0, opening
    phases._keyed_counts(seen)
    first, last = seen["groups"]
    assert first["entry_attempts"] == first["entry_reads"] == first["uncertain"] == 0, (
        first
    )
    assert last["entry_attempts"] == (0 if mode == "root-error" else 4), last
    assert last["entry_reads"] == (4 if mode == "observe" else 0), last
    assert last["uncertain"] == seen["uncertain"] == int(mode != "observe"), last
    assert seen["released_targets"] == ["first/target", "last/target"], seen


@pytest.mark.parametrize("index", range(4))
def test_fresh_lock_is_not_release(tmp_path: Path, index: int) -> None:
    """A different unlocked inode cannot earn credit for releasing a claim."""
    target = tmp_path / "target"
    make_profile(target)
    registry = LeaseRegistry(tmp_path / "leases")
    status, lease = registry.try_exclusive(target)
    assert status is LeaseStatus.ACQUIRED, status
    assert lease is not None, status
    with lease:
        claims = Claims.capture(tmp_path, target)
    claims.check("free")
    original = tuple(claims.originals)[index]
    original.rename(original.with_suffix(".moved"))
    original.touch(mode=0o600)
    with pytest.raises(AssertionError, match="changed phase lock"):
        claims.check("free")


def test_equal_totals_cannot_hide_a_misplaced_listing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Missing identities require five listings at each root independently."""
    monkeypatch.setattr(phase_claims, "directory_identity", lambda _: None)
    for name in ("first", "last"):
        (tmp_path / name / "target").mkdir(parents=True)
    with phase_claims.stable_targets(tmp_path) as samples:
        pass
    counts = {"first/target": 5, "last/target": 5, "first/target/debug": 50}
    phase_observer.check_listing_budget(tmp_path, counts, 60, samples)
    counts["first/target"] += 1
    counts["last/target"] -= 1
    with pytest.raises(AssertionError, match="root listing count"):
        phase_observer.check_listing_budget(tmp_path, counts, 60, samples)


@pytest.mark.parametrize("change", ["replace", "availability", "generation"])
def test_changed_prediction_is_inconclusive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    """A matching listing total cannot repair drift across the sweep."""
    target = tmp_path / "first/target"
    target.mkdir(parents=True)
    (tmp_path / "last/target").mkdir(parents=True)
    original = DirectoryIdentity(1, 2, 3, 1)
    monkeypatch.setattr(phase_claims, "directory_identity", lambda _: original)

    def sweep() -> None:
        """Change the named directory or its reported generation."""
        with phase_claims.stable_targets(tmp_path):
            if change == "replace":
                target.rename(target.with_name("old"))
                target.mkdir()
            else:
                changed = (
                    None if change == "availability" else DirectoryIdentity(1, 2, 4, 1)
                )
                monkeypatch.setattr(
                    phase_claims, "directory_identity", lambda _: changed
                )

    with pytest.raises(AssertionError, match="phase identity changed"):
        sweep()
