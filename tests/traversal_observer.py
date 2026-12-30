"""Attribute qualification traversals with exclusive nested scope intervals.

This test-only extension reuses the process/inventory observer and independent
audit placement. Scope records never authorize cleanup and callbacks perform no
target traversal, content inspection or canonicalization.
"""

import contextlib
import dataclasses
import typing as typ
from pathlib import Path

from attempt_support import stub
from matrix_contract import require
from phase_observer import Observer, group_key
from sweep_events import place

from rust_cleanup import (
    active_build,
    deletion_checks,
    discovery,
    fallback_survey,
    sweep_discovery,
    sweep_enrolment,
)
from rust_cleanup.artefact_vocabulary import AtimeClass, MountClass
from rust_cleanup.running_programs import runs_within

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import pytest
    from phase_observer import Key

    from rust_cleanup.group_attempt import AttemptPorts

PHASES = frozenset({
    "inventory",
    "whole-inventory",
    "whole",
    "group",
    "discovery",
    "root",
    "enrolment",
    "enrol-one",
    "verify-enrolment",
    "survey",
    "veto",
    "process",
    "executable",
    "classifier",
    "revalidation",
})


@dataclasses.dataclass(slots=True)
class Scope:
    """One attempt and its complete parent lineage over the raw audit sequence."""

    lineage: tuple[tuple[str, Key], ...]
    start: int
    end: int | None = None
    returned: bool = False
    error: BaseException | None = None


class Site(typ.NamedTuple):
    """One captured test call site and its declared attribution rule.

    This metadata is local to TraversalObserver; it is not a product port.
    """

    owner: object
    name: str
    phase: str
    key: cabc.Callable[[tuple], Key]


@dataclasses.dataclass(slots=True)
class TraversalObserver(Observer):
    """Keep parent context while the inherited adapters delegate actual work."""

    scopes: list[Scope] = dataclasses.field(default_factory=list)
    stack: list[Scope] = dataclasses.field(default_factory=list)
    raw: list[tuple[str, str | None]] = dataclasses.field(default_factory=list)
    watched: bool = False
    mount_evidence: MountClass = dataclasses.field(
        default_factory=lambda: MountClass(AtimeClass.COALESCED)
    )
    normal_read_targets: list[Path] = dataclasses.field(default_factory=list)
    refused_atime_paths: list[Path] = dataclasses.field(default_factory=list)

    @contextlib.contextmanager
    def during(self, phase: str, key: Key) -> cabc.Generator[None]:
        """Retain whole rechecks and restore exact context even on cancellation.

        Yields
        ------
        None
            For example, inventory inside a whole check stays whole-inventory.
        """
        if self.mode == "quiet":
            yield
            return
        scope = self._new_scope(phase, key)
        phase, key = scope.lineage[-1]
        ancestors = tuple(self.stack)
        self.scopes.append(scope)
        self.stack.append(scope)
        try:
            with Observer.during(self, phase, key):
                yield
            scope.returned = True
        except BaseException as error:
            scope.error = error
            raise
        finally:
            self._finish_scope(scope, ancestors)

    def _new_scope(self, phase: str, key: Key) -> Scope:
        """Validate an identity before any observation state changes.

        Returns
        -------
        Scope
            A whole activity inventory retains its enclosing whole lineage.
        """
        require(phase in PHASES, "unknown traversal phase")
        require(all(isinstance(value, str) for value in key), "invalid traversal key")
        require(
            not key or Path(key[0]).is_relative_to(self.root), "foreign traversal key"
        )
        self._bound("scope")
        lineage = self.stack[-1].lineage if self.stack else ()
        if phase == "inventory" and any(kind == "whole" for kind, _ in lineage):
            phase = "whole-inventory"
        return Scope((*lineage, (phase, key)), len(self.raw))

    def _finish_scope(self, scope: Scope, ancestors: tuple[Scope, ...]) -> None:
        """Restore parent state even if a nested adapter corrupts its lineage."""
        scope.end = len(self.raw)
        complete = tuple(self.stack) == (*ancestors, scope)
        self.stack[:] = ancestors
        if not complete:
            self.unplaced.append("corrupt-lineage")
            scope.returned = False
            if scope.error is None:
                require(complete, "traversal lineage was corrupted")

    def hook(self, event: str, arguments: tuple) -> None:
        """Retain raw path order independently from wrapper interval records."""
        if not self.active or event not in {"os.scandir", "os.listdir"}:
            return
        # The predecessor's separate hook retains raw per-path totals and its
        # own placement. A second descriptor-name lookup is observation cost,
        # never another target traversal; later timing trials must measure it.
        Observer.hook(self, event, arguments)
        named = place(*arguments[:2])
        if named is None:
            self.raw.append((event, None))
        elif Path(named).is_relative_to(self.root) or Path(named) == self.processes:
            self.raw.append((event, named))

    def wrap(
        self,
        patch: pytest.MonkeyPatch,
        site: Site,
    ) -> None:
        """Observe an established call site without changing its return or error.

        For example, wrapping survey before run construction preserves notices.
        """
        original = getattr(site.owner, site.name)

        def measured(*args: typ.Any, **kwargs: typ.Any) -> typ.Any:  # ruff: ignore[any-type] - forwards the inspected existing port signatures.
            """Delegate exactly once within the named scope.

            Returns
            -------
            object
                The original object; exception identity is preserved too.
            """
            with self.during(site.phase, site.key(args)):
                self.note("attempt")
                result = original(*args, **kwargs)
                self.note("return")
                return result

        patch.setattr(site.owner, site.name, measured)

    @contextlib.contextmanager
    def watch(self, patch: pytest.MonkeyPatch) -> cabc.Generator[None]:
        """Bind captured sites before the sweep builds its planner and reclaimer.

        Yields
        ------
        None
            Scoped wrappers; permanent audit hooks still require a child process.
        """
        require(not self.watched, "traversal observer already used")
        self.watched = True
        with Observer.watch(self, patch):
            if self.mode == "quiet":
                yield
                return
            for site in (
                Site(sweep_discovery, "scan_roots", "discovery", lambda _: ()),
                Site(
                    discovery, "scan_target_dirs", "root", lambda args: (str(args[0]),)
                ),
                Site(
                    sweep_enrolment.Enrolment,
                    "enrol_targets",
                    "enrolment",
                    lambda _: (),
                ),
                Site(
                    sweep_enrolment.Enrolment,
                    "_enrol_one",
                    "enrol-one",
                    lambda args: (str(args[1].path),),
                ),
                Site(
                    sweep_enrolment.Enrolment,
                    "_still_verified",
                    "verify-enrolment",
                    lambda args: (str(args[1].path),),
                ),
                Site(fallback_survey, "survey", "survey", lambda args: (str(args[0]),)),
                Site(
                    fallback_survey,
                    "structural_veto",
                    "veto",
                    lambda args: (str(args[0]),),
                ),
                Site(
                    deletion_checks.DeletionChecks,
                    "protection",
                    "whole",
                    lambda args: (str(args[2].path),),
                ),
                Site(
                    active_build.ProcActiveBuildDetector,
                    "snapshot",
                    "process",
                    lambda _: self.phase[1],
                ),
            ):
                self.wrap(patch, site)
            yield

    def ports(self, actual: AttemptPorts) -> AttemptPorts:
        """Bind both group-stage host inputs while retaining real guard/removal.

        Returns
        -------
        AttemptPorts
            Only process input and deterministic fixture mount evidence change.
        """
        reader = self._reader()

        def running(target: Path) -> bool:
            """Inspect the owned process table using the real executable predicate.

            Returns
            -------
            bool
                The actual predicate result, including conservative uncertainty.
            """
            with self.during("executable", (str(target),)):
                self.note("attempt")
                result = runs_within(target, self.processes, reader)
                self.note("return")
                return result

        def classify(profile: Path) -> MountClass:
            """Return only the declared source fixture's access-time input.

            Returns
            -------
            MountClass
                Coalesced fixture evidence, never native mount qualification.
            """
            with self.during("classifier", (str(profile),)):
                self.note("attempt")
                self.note("return")
                return self.mount_evidence

        def revalidate(*args: typ.Any, **kwargs: typ.Any) -> typ.Any:  # ruff: ignore[any-type] - exact existing checked-group port forwarded.
            """Observe the real held-profile relisting without changing its answer.

            Returns
            -------
            object
                The unchanged checked group or preservation reason.
            """
            with self.during("revalidation", group_key(args[1])):
                self.note("attempt")
                result = actual.revalidate(*args, **kwargs)
                self.note("return")
                return result

        return dataclasses.replace(
            actual,
            running=running,
            classifier=lambda: stub(classify=classify),
            revalidate=revalidate,
        )

    def summary(self) -> list[dict]:
        """Project bounded records after observation, without reading a target.

        Returns
        -------
        list[dict]
            Full lineage and raw interval, not an estimate of bytes reclaimed.
        """
        require(not self.stack and not self.unplaced, "incomplete traversal placement")
        return [
            {
                "lineage": scope.lineage,
                "start": scope.start,
                "end": scope.end,
                "returned": scope.returned,
                "error": type(scope.error).__name__ if scope.error else None,
            }
            for scope in self.scopes
        ]
