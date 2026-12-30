"""Scoped source observers; permanent audit hooks belong only to probe children.

Counts describe calls and listing intent, not bytes reclaimed or native Cargo.
The default factory selector is untouched. Its snapshot method is adapted to
owned process files before the sweep captures it. No observer walks a target.
"""

import collections
import contextlib
import dataclasses
import sys
import typing as typ
from pathlib import Path

from matrix_contract import require
from phase_claims import Claims, sample_target
from reclamation_effects import key_of
from sweep_events import place

from rust_cleanup import active_build, activity, artefact_preview, group_batch
from rust_cleanup.proc_reader import KERNEL, ProcReader

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import pytest

    from rust_cleanup.artefact_contracts import ArtefactGroup

type Key = tuple[str, ...]
MAX_EVENTS = 20_000
MAX_PATH = 4096


def group_key(group: ArtefactGroup) -> Key:
    """Bind all four identity components without joining Cargo grammars.

    Returns
    -------
    tuple[str, ...]
        For example, equal hashes in different targets still have different keys.
    """
    target, profile, layout, unit_hash = key_of(group)
    return str(target), str(profile), layout.value, unit_hash


@dataclasses.dataclass(slots=True)
class Observer:
    """Attribute calls while an independent hook observes physical listings."""

    root: Path
    processes: Path
    mode: str = "observe"
    calls: collections.Counter = dataclasses.field(default_factory=collections.Counter)
    listings: collections.Counter = dataclasses.field(
        default_factory=collections.Counter
    )
    placed: collections.Counter = dataclasses.field(default_factory=collections.Counter)
    groups: list[Key] = dataclasses.field(default_factory=list)
    unplaced: list[str] = dataclasses.field(default_factory=list)
    phase: tuple[str, Key] = ("planning", ())
    active: bool = False
    events: int = 0
    error: BaseException | None = None
    extra_walked: bool = False
    claims: dict[Key, Claims] = dataclasses.field(default_factory=dict)
    _opening: active_build.ProcActiveBuildDetector | None = None

    def note(self, kind: str) -> None:
        """Count a call without substituting evidence for the original operation."""
        if self.mode == "quiet":
            return
        if self.mode == "drop" and kind == "inventory":
            return
        self._bound(kind)
        self.calls[*self.phase, kind] += 1
        if (self.phase[0], kind) == ("group", "snapshot") and self.error is not None:
            raise self.error

    def _check_claims(self) -> None:
        """Require both original claims before observing a group process table."""
        phase, key = self.phase
        if phase == "group":
            self.claims[key].check("exclusive")
            self.note("held")

    def _bound(self, operation: str) -> None:
        """Refuse overflow rather than return a truncated qualification."""
        self.events += 1
        require(
            self.events <= MAX_EVENTS, f"phase observation overflow after {operation}"
        )

    def hook(self, event: str, arguments: tuple) -> None:
        """Keep independently placed listing intent only during the sweep."""
        if not self.active or event not in {"os.scandir", "os.listdir"}:
            return
        self._bound("listing")
        named = place(*arguments[:2])
        if named is None:
            self.unplaced.append(event)
            return
        require(len(named) <= MAX_PATH, "phase observation path overflow")
        path = Path(named)
        if path == self.processes:
            self.listings["processes", ""] += 1
            if (self.mode, self.phase[0]) != ("drop-audit", "group"):
                self.placed[*self.phase, "processes"] += 1
        elif path.is_relative_to(self.root):
            self.listings["target", path.relative_to(self.root).as_posix()] += 1
            self.placed[*self.phase, "target"] += 1

    def placement(self) -> dict:
        """Project actual audit intent by phase and complete group identity.

        Returns
        -------
        dict
            Opening enumeration remains separate from each group's enumeration.
        """
        return {
            "opening_process": self.placed["planning", (), "processes"],
            "group_process": [
                self.placed["group", key, "processes"] for key in self.groups
            ],
            "inventory_targets": {
                Path(key[0]).relative_to(self.root).as_posix(): value
                for (phase, key, domain), value in self.placed.items()
                if (phase, domain) == ("inventory", "target")
            },
            "group_targets": [
                self.placed["group", key, "target"] for key in self.groups
            ],
        }

    @contextlib.contextmanager
    def during(self, phase: str, key: Key) -> cabc.Generator[None]:
        """Restore the outer phase even when the delegated operation raises.

        Yields
        ------
        None
            For example, an attempt nests group attribution inside planning.
        """
        previous = self.phase
        self.phase = phase, key
        try:
            yield
        finally:
            self.phase = previous

    def reading[**P, T](self, read: cabc.Callable[P, T]) -> cabc.Callable[P, T]:
        """Observe an entry read while retaining its result or exception.

        Returns
        -------
        collections.abc.Callable
            The original operation with one attributed call report.
        """

        def observed(*args: P.args, **kwargs: P.kwargs) -> T:
            """Delegate once.

            Returns
            -------
            T
                The unchanged operation result.

            Raises
            ------
            PermissionError
                The entry-error schedule refuses every synthetic process read.
            """
            self.note("entry-attempt")
            if self.mode == "entry-error":
                raise PermissionError
            result = read(*args, **kwargs)
            self.note("entry")
            return result

        return observed

    def _reader(self) -> ProcReader:
        """Build only the measured reader; quiet mode uses the original kernel port.

        Returns
        -------
        ProcReader
            For example, attempted reads and successful returns have separate counts.
        """
        return ProcReader(
            open_directory=self.reading(KERNEL.open_directory),
            read_file=self.reading(KERNEL.read_file),
            read_link=self.reading(KERNEL.read_link),
            list_directory=self.reading(KERNEL.list_directory),
            look_up=self.reading(KERNEL.look_up),
            read_path=self.reading(KERNEL.read_path),
            resolve_path=self.reading(KERNEL.resolve_path),
        )

    @contextlib.contextmanager
    def quiet(self, patch: pytest.MonkeyPatch) -> cabc.Generator[None]:
        """Keep synthetic input and independent audit, bypassing measured wrappers.

        Yields
        ------
        None
            The source sweep uses the real uninstrumented reader and factory.
        """
        original = active_build.ProcActiveBuildDetector.snapshot
        patch.setattr(
            active_build.ProcActiveBuildDetector,
            "snapshot",
            lambda: original(self.processes, reader=KERNEL),
        )
        self.active = True
        try:
            yield
        finally:
            self.active = False

    @contextlib.contextmanager
    def watch(self, patch: pytest.MonkeyPatch) -> cabc.Generator[None]:
        """Install adapters before run construction, scoped by the caller's patch.

        Yields
        ------
        None
            The real sweep may run once; audit hooks must remain child-local.
        """
        if self.mode == "quiet":
            with self.quiet(patch):
                yield
            return
        reader = self._reader()
        original_snapshot = active_build.ProcActiveBuildDetector.snapshot
        original_inventory = activity.inventory_target
        original_attempt = group_batch.attempt_group

        def snapshot() -> active_build.ProcActiveBuildDetector:
            """Return a fresh detector, or plant actual cached-result reuse.

            Returns
            -------
            ProcActiveBuildDetector
                The detector returned by real production inspection code.
            """
            self.note("factory")
            self._check_claims()
            if self.mode == "cached" and self._opening is not None:
                return self._opening
            self.note("snapshot-attempt")
            found = original_snapshot(self.processes, reader=reader)
            if found.uncertain:
                self.note("uncertain")
            self.note("snapshot")
            self._opening = found
            return found

        def inventory(*args: typ.Any, **kwargs: typ.Any) -> typ.Any:  # ruff: ignore[any-type] - forwards both captured inventory signatures.
            """Observe the existing traversal without making another one.

            Returns
            -------
            TargetInventory
                The original traversal result.
            """
            with self.during("inventory", (str(args[0]),)):
                self.note("inventory")
                if self.mode == "extra-walk" and not self.extra_walked:
                    self.extra_walked = True
                    original_inventory(args[0])
                return original_inventory(*args, **kwargs)

        def attempt(*args: typ.Any, **kwargs: typ.Any) -> typ.Any:  # ruff: ignore[any-type] - forwards the existing batch import site.
            """Enter the complete group identity before its real guarded attempt.

            Returns
            -------
            Attempt
                The original attempt and delivered disposition.
            """
            key = group_key(args[0].group)
            self.claims[key] = Claims.capture(self.root.parent, Path(key[0]))
            self.groups.append(key)
            with self.during("group", key):
                self.note("attempt")
                return original_attempt(*args, **kwargs)

        patch.setattr(active_build.ProcActiveBuildDetector, "snapshot", snapshot)
        patch.setattr(activity, "inventory_target", inventory)
        patch.setattr(artefact_preview, "inventory_target", inventory)
        patch.setattr(group_batch, "attempt_group", attempt)
        self.active = True
        try:
            yield
        finally:
            self.active = False


def origins() -> list[str | None]:
    """Report actual child imports for independent comparison by the parent.

    Returns
    -------
    list
        Source files of both adapters and all measured production modules.
    """
    return [
        sys.modules[name].__file__
        for name in (
            "phase_claims",
            "phase_observer",
            "rust_cleanup.activity",
            "rust_cleanup.active_build",
            "rust_cleanup.artefact_preview",
            "rust_cleanup.group_batch",
            "rust_cleanup.group_execution",
        )
    ]


def check_origins(child: Path, files: list[str]) -> None:
    """Reject missing or unexpected child imports before using the report."""
    expected = (
        "phase_claims phase_observer activity active_build "
        "artefact_preview group_batch group_execution"
    )
    for name, origin in zip(expected.split(), files, strict=True):
        parent = (
            child.parent
            if name.startswith("phase_")
            else child.parents[1] / "rust_cleanup"
        )
        require(Path(origin).resolve() == parent / (name + ".py"), name)


def check_listing_budget(
    root: Path, counts: dict[str, int], baseline: int, samples: dict[str, list[int]]
) -> None:
    """Predict the exact listing count independently of the observer.

    The private targets survive the sweep. Where a generation-bearing
    identity is available, enrolment must recheck admission after reading
    it. For example, two recordable legacy targets need 62 listings.
    """
    bare_fields = 2
    expected = baseline
    for name in ("first/target", "last/target"):
        sample = sample_target(root / name)
        require(samples[name] == sample, ("phase identity changed", name))
        recordable = len(sample) > bare_fields
        require(
            counts.get(name) == 5 + recordable, ("root listing count", name, counts)
        )
        expected += recordable
    require(
        sum(counts.values()) == expected, ("ordinary listing total", expected, counts)
    )
