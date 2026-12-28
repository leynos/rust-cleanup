"""Property: each filesystem of a sweep is decided on its own.

A sweep over two or three filesystems is compared, filesystem by filesystem,
with a sweep over that filesystem's targets alone. Each run has its own state
file, seeded separately, and records deletions without making them.
"""

import itertools
import tempfile
import typing as typ
from pathlib import Path

from conftest import InactiveBuilds, build_run, make_target, synthetic_identity
from deletion_support import RecordingDeleter
from hypothesis import event, example, given, settings
from hypothesis import strategies as st
from planner_doubles import NOW
from pressure_strategies import ages, configs, usage_readings

from rust_cleanup import cleanup_scan_roots
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.pressure import Mode
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.config import CleanupConfig
    from rust_cleanup.pressure import FilesystemIdentity


class _Filesystem(typ.NamedTuple):
    """One filesystem's saved mode and its scripted readings."""

    previous: Mode | None
    readings: list[float]


class _Target(typ.NamedTuple):
    """One discovered target: its filesystem and how long it has been idle."""

    owner: int
    age: int | None


class _Scenario(typ.NamedTuple):
    """Filesystems, and their targets in the order discovery meets them."""

    config: CleanupConfig
    filesystems: list[_Filesystem]
    targets: list[_Target]


class _Seen(typ.NamedTuple):
    """What a sweep decided for one filesystem."""

    mode: Mode
    deleted: tuple[str, ...]
    saved: Mode | None
    recovered: bool
    protected: int
    reasons: dict[str, int]
    receipts: list[tuple[str, str, Path]]


@st.composite
def _scenarios(draw: st.DrawFn) -> _Scenario:
    """Draw filesystems that each own at least one target.

    Returns
    -------
    _Scenario
        Owners in a drawn order, so one filesystem's targets are often split by
        another's.
    """
    config = draw(configs())
    reading = usage_readings(config)
    count = draw(st.integers(2, 3))
    extra = draw(st.lists(st.integers(0, count - 1), min_size=1, max_size=3))
    owners = draw(st.permutations([*range(count), *extra]))
    targets = [
        _Target(owner, draw(st.one_of(st.none(), ages(config)))) for owner in owners
    ]
    filesystems = [
        _Filesystem(
            draw(st.one_of(st.none(), st.sampled_from(Mode))),
            draw(
                st.lists(
                    reading,
                    min_size=owners.count(number) + 1,
                    max_size=owners.count(number) + 1,
                )
            ),
        )
        for number in range(count)
    ]
    return _Scenario(config, filesystems, targets)


class _Receipts:
    """Keep decision receipts in memory, without their synchronized writes."""

    def __init__(self) -> None:
        """Start with no receipts."""
        self.entries: list[tuple[str, str, Path]] = []

    def record(self, *, sweep_id: str, mode: str, decision: str, path: Path) -> None:
        """Keep one receipt, less the token that differs between sweeps."""
        self.entries.append((mode, decision, path))


class _Tree:
    """The targets of one scenario laid out on disk."""

    def __init__(self, root: Path, scenario: _Scenario) -> None:
        """Create a target for every entry of the scenario."""
        self.root = root
        self.scenario = scenario
        self.targets = [
            make_target(root, f"t{number}", 1).resolve()
            for number in range(len(scenario.targets))
        ]
        # Mounts need not exist: the usage and identity ports answer for them.
        device = root.stat().st_dev
        self.mounts = [
            synthetic_identity(root / f"mount{number}", device)
            for number in range(len(scenario.filesystems))
        ]

    def _identity(self, path: Path) -> FilesystemIdentity:
        """Return the filesystem that owns a target.

        Returns
        -------
        FilesystemIdentity
            The synthetic mount backing the target.
        """
        return self.mounts[self.scenario.targets[self.targets.index(path)].owner]

    def _activity(self, path: Path) -> float | None:
        """Return a target's scripted activity.

        Returns
        -------
        float | None
            Its newest activity, or ``None`` when unknown.
        """
        age = self.scenario.targets[self.targets.index(path)].age
        return None if age is None else NOW - age

    def sweep(self, chosen: cabc.Sequence[int], state: Path) -> dict[int, _Seen]:
        """Sweep the targets of the chosen filesystems with a fresh state file.

        Parameters
        ----------
        chosen : collections.abc.Sequence[int]
            Filesystems whose targets are scan roots, seeded in ``state``.
        state : pathlib.Path
            State file that no other run has used.

        Returns
        -------
        dict[int, _Seen]
            What was decided for each chosen filesystem.
        """
        seeded = StateStore(state)
        scripts = {}
        for number in chosen:
            filesystem = self.scenario.filesystems[number]
            if filesystem.previous is not None:
                seeded.set_mode(self.mounts[number], filesystem.previous)
            scripts[self.mounts[number].mount_point] = iter(filesystem.readings)
        seeded.save()
        deleter = RecordingDeleter()
        receipts = _Receipts()
        outcome = cleanup_scan_roots(
            tuple(
                path.parent
                for path, target in zip(
                    self.targets, self.scenario.targets, strict=True
                )
                if target.owner in chosen
            ),
            build_run(
                config=self.scenario.config,
                state_store=StateStore(state),
                active_build_detector=InactiveBuilds(),
                usage_getter=lambda mount: next(scripts[mount]),
                identity_getter=self._identity,
                activity_getter=self._activity,
                delete_directory=deleter,
                now=NOW,
                receipts=receipts,
            ),
        )
        saved = StateStore(state)
        saved.load(lambda _message: None)
        return {
            self.mounts.index(item.identity): _Seen(
                item.selected_mode,
                tuple(str(path) for path in item.deleted_paths),
                saved.mode_for(item.identity),
                item.exit_reached,
                item.protected,
                dict(item.protection_reasons),
                [
                    entry
                    for entry in receipts.entries
                    if self._identity(entry[2]) == item.identity
                ],
            )
            for item in outcome.filesystems
        }


# Two filesystems interleaved, one entering critical and recovering, the other
# held by its saved mode.
@example(
    scenario=_Scenario(
        DEFAULT_CONFIG,
        [
            _Filesystem(None, [96.0, 10.0, 10.0]),
            _Filesystem(Mode.PRESSURE, [76.0, 75.0]),
        ],
        [_Target(0, 7201), _Target(1, 601), _Target(0, 7201)],
    )
)
@given(scenario=_scenarios())
# Every example synchronizes state and provenance files to disk, so the count
# is kept low enough for a slow disk to finish inside the test timeout.
@settings(max_examples=30)
def test_a_filesystem_is_decided_as_if_it_were_swept_alone(
    scenario: _Scenario,
) -> None:
    """Another filesystem's usage, mode and targets change nothing here."""
    numbers = range(len(scenario.filesystems))
    with tempfile.TemporaryDirectory() as directory:
        tree = _Tree(Path(directory).resolve(), scenario)

        together = tree.sweep(numbers, tree.root / "together" / "state.json")

        assert sorted(together) == list(numbers), "a filesystem was lost or merged"
        for number in numbers:
            alone = tree.sweep((number,), tree.root / f"alone{number}" / "state.json")
            assert together[number] == alone[number], (
                f"filesystem {number} was affected by the others"
            )
    _observation_classes(scenario, together)


def _observation_classes(scenario: _Scenario, together: dict[int, _Seen]) -> None:
    """Emit the original three coverage labels from the completed joint sweep."""
    owners = [target.owner for target in scenario.targets]
    if len([owner for owner, _ in itertools.groupby(owners)]) > len(set(owners)):
        event("filesystems interleaved in discovery order")
    if len({seen.mode for seen in together.values()}) > 1:
        event("filesystems in different modes")
    if any(seen.deleted for seen in together.values()):
        event("something deleted")
