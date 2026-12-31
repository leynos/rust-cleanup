"""Whole-target decisions are those the frozen walk would have led to.

``INV-decisions`` compares dry runs over real trees, and ``INV-revalidate``
checks that the planning and deletion reads still agree. Both dry runs share the
planner, so each plan is also held against the drawn ages, which no code under
test has read.
"""

import tempfile
import typing as typ
from pathlib import Path

from conftest import make_target, synthetic_identity
from hypothesis import event, example, given, settings
from hypothesis import strategies as st
from legacy_activity import legacy_inspect_activity
from pressure_strategies import ages
from sweep_support import inert_sweep

from rust_cleanup.config import DEFAULT_CONFIG

if typ.TYPE_CHECKING:
    from rust_cleanup.diagnostics import CleanupOutcome
    from rust_cleanup.pressure import FilesystemIdentity

_NOW = 100_000_000
# Each target's filesystem, and its age; an unknown one has a dangling link.
_TARGETS = st.lists(
    st.tuples(st.integers(0, 1), st.one_of(st.none(), ages(DEFAULT_CONFIG))),
    min_size=1,
    max_size=4,
)
# Older than every mode's cutoff.
_STALE = 365 * 86400
_USAGE = st.tuples(*[st.sampled_from([10.0, 80.0, 96.0])] * 2)


def _dry_run(
    root: Path,
    owners: list[int],
    usage: tuple[float, ...],
    *,
    frozen: bool,
) -> CleanupOutcome:
    """Plan the targets below ``root`` with one of the two activity sources.

    Returns
    -------
    CleanupOutcome
        What the dry run decided.
    """
    device = root.stat().st_dev
    mounts = [synthetic_identity(root / f"mount{n}", device) for n in range(2)]

    def identity(path: Path) -> FilesystemIdentity:
        """Place a target on its drawn filesystem.

        Returns
        -------
        FilesystemIdentity
            The synthetic mount.
        """
        return mounts[owners[int(path.parent.name)]]

    source = None
    if frozen:

        def source(path: Path) -> float | None:
            """Read activity as the frozen walk did.

            Returns
            -------
            float | None
                Its answer.
            """
            return legacy_inspect_activity(path).newest_mtime

    return inert_sweep(
        root,
        root / ("old-state" if frozen else "new-state"),
        dry_run=True,
        activity_getter=source,
        identity_getter=identity,
        usage_getter=lambda mount: usage[
            mounts.index(synthetic_identity(mount, device))
        ],
        now=_NOW,
    )


def _hold_to_the_ages(
    outcome: CleanupOutcome, root: Path, targets: list[tuple[int, int | None]]
) -> None:
    """Require each filesystem's plan to be the one the drawn ages give."""
    device = root.stat().st_dev
    drawn = {synthetic_identity(root / f"mount{owner}", device) for owner, _ in targets}
    planned = [item.identity for item in outcome.filesystems]
    # Without this, a filesystem missing from both dry runs would go unchecked.
    assert len(planned) == len(drawn), targets
    assert set(planned) == drawn, targets
    for item in outcome.filesystems:
        here = [
            (age, root / str(number) / "target")
            for number, (owner, age) in enumerate(targets)
            if synthetic_identity(root / f"mount{owner}", device) == item.identity
        ]
        stale = [
            (-age, path)
            for age, path in here
            if age is not None and age > item.cutoff_seconds
        ]
        assert item.scanned == len(here), targets
        assert item.eligible == len(stale), targets
        assert item.unknown_activity == sum(age is None for age, _ in here), targets
        oldest = [path for _age, path in sorted(stale)]
        # A dry run deletes nothing: its order is in ``planned_deletions``.
        assert item.planned_deletions == oldest, targets


def _record_decisions(planned: CleanupOutcome) -> None:
    """Report which modes and protections the generated sweeps exercised."""
    for item in planned.filesystems:
        event(f"mode: {item.selected_mode.value}")
        for reason in item.protection_reasons:
            event(f"protected: {reason}")
        if item.eligible:
            event("something eligible")


@settings(max_examples=30)
@given(targets=_TARGETS, usage=_USAGE)
# Eligible, recent, unknown, and tied targets, on both filesystems.
@example(
    targets=[(0, _STALE), (0, _STALE), (0, 0), (0, None), (1, _STALE)],
    usage=(96.0, 80.0),
)
def test_a_dry_run_decides_as_the_frozen_walk_would(
    targets: list[tuple[int, int | None]], usage: tuple[float, float]
) -> None:
    """Protections, reasons, order, and counts are equal in every mode."""
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch).resolve() / "root"
        for number, (_owner, age) in enumerate(targets):
            target = make_target(root, str(number), _NOW - (age or 0))
            if age is None:
                (target / "gone").symlink_to(root / "absent")
        owners = [owner for owner, _age in targets]

        planned = _dry_run(root, owners, usage, frozen=False)
        expected = _dry_run(root, owners, usage, frozen=True)
        _hold_to_the_ages(planned, root, targets)

    assert planned.filesystems == expected.filesystems, targets
    assert planned.scanned == expected.scanned == len(targets), targets
    _record_decisions(planned)
    if len({age for _owner, age in targets}) < len(targets):
        event("tied or repeated ages")


def test_an_unchanged_target_is_still_deleted(tmp_path: Path) -> None:
    """The deletion pass reads the value planning read, to the nanosecond."""
    target = make_target(tmp_path / "root", "project", 1_000.123456789)

    outcome = inert_sweep(tmp_path / "root", tmp_path, activity_getter=None, now=_NOW)

    assert outcome.deleted == 1, outcome.filesystems
    assert not target.exists(), "removed, not preserved as changed"
