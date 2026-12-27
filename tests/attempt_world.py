"""Stand-in ports for one attempt: what each answers, and the order asked."""

import contextlib
import dataclasses
import typing as typ
from pathlib import Path, PurePosixPath

from attempt_support import stub

from rust_cleanup.artefact_vocabulary import GuardResult as Guard
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.atime_mounts import AtimeClass, MountClass
from rust_cleanup.deletion_checks import DeletionChecks
from rust_cleanup.group_attempt import AttemptPorts
from rust_cleanup.profile_guard import GuardOutcome
from rust_cleanup.reclaim import BuildStatus, FileIdentity, ScopeStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_contracts import ArtefactGroup, GroupDisposition

PROFILE = PurePosixPath("debug")
FIRST, SECOND = PurePosixPath("debug/deps/a"), PurePosixPath("debug/deps/b")
IDENTITY = FileIdentity(1, 2)


class _Held(typ.NamedTuple):
    """A held profile, as far as the attempt asks about it."""

    current: cabc.Callable[[], bool]


@dataclasses.dataclass(slots=True)
class World:
    """What each port answers, and what was called, in order."""

    target: Path
    identity: FileIdentity | None = IDENTITY
    scope: ScopeStatus = ScopeStatus.IN_SCOPE
    declined: str | None = None
    mount: str | None = None
    atime: Reason | None = None
    guard: tuple[Guard, Reason | None] = (Guard.ACQUIRED, None)
    build: BuildStatus = BuildStatus.FREE
    running: bool = False
    checked: Reason | None = None
    later: Reason | None = None
    locks_current: bool | OSError = True
    seconds: float = 0.0
    inspect_seconds: float = 0.0
    removes: tuple[PurePosixPath, ...] = (FIRST, SECOND)
    ending: Reason | BaseException | None = None
    calls: list[str] = dataclasses.field(default_factory=list)
    records: list[GroupDisposition] = dataclasses.field(default_factory=list)
    asked: dict[str, tuple[object, ...]] = dataclasses.field(default_factory=dict)

    def current(self) -> bool:
        """Answer for the held locks, or raise what was set instead.

        Returns
        -------
        bool
            As set.

        Raises
        ------
        OSError
            As set.
        """  # ruff: ignore[extraneous-docstring-exception] - the set value is one.
        answer = self.said("current", self.locks_current)()
        if isinstance(answer, OSError):
            raise answer
        return answer

    def said[Answer](self, name: str, answer: Answer) -> cabc.Callable[..., Answer]:
        """Make a port that notes its call and arguments, with a fixed answer.

        Returns
        -------
        collections.abc.Callable
            The port.
        """

        def port(*arguments: object) -> Answer:
            """Note the call.

            Returns
            -------
            object
                The fixed answer.
            """
            self.calls.append(name)
            self.asked[name] = arguments
            return answer

        return port

    @contextlib.contextmanager
    def hold(
        self, _target: Path, _profile: PurePosixPath
    ) -> cabc.Generator[GuardOutcome]:
        """Stand in for the profile guard.

        Yields
        ------
        GuardOutcome
            As set.
        """
        self.calls.append("guard")
        result, reason = self.guard
        held = None
        if result is Guard.ACQUIRED:
            held = typ.cast("typ.Any", _Held(self.current))
        try:
            yield GuardOutcome(result, reason, held)
        finally:
            self.calls.append("release")

    def ports(self) -> AttemptPorts:
        """Wire every port to this world.

        Returns
        -------
        AttemptPorts
            With a clock that inspection and revalidation move on.
        """
        now = [0.0]
        found = MountClass(AtimeClass.COALESCED, self.atime)

        def revalidate(
            _held: object, group: ArtefactGroup, _invocation: object
        ) -> typ.Any:  # ruff: ignore[any-type] - opaque to the attempt.
            """Take the time set, and give the reason set or the group.

            Returns
            -------
            object
                What the attempt takes as the checked group.
            """
            self.calls.append("revalidate")
            now[0] += self.seconds
            again = self.calls.count("revalidate") > 1
            return (self.later if again else self.checked) or group

        def remove(_checked: object, completed: list[PurePosixPath]) -> Reason | None:
            """List what is set as removed, then end as set.

            Returns
            -------
            PreservationReason | None
                As set.
            """
            self.calls.append("remove")
            completed.extend(self.removes)
            if isinstance(self.ending, BaseException):
                raise self.ending
            return self.ending

        inspect = self.said("inspect", self.build)

        def detect(directory: Path) -> BuildStatus:
            """Take the time set for the inspection, and answer as set.

            Returns
            -------
            BuildStatus
                As set.
            """
            now[0] += self.inspect_seconds
            return inspect(directory)

        checks = DeletionChecks(
            detector_factory=lambda: stub(detect=detect),
            lock_probe=typ.cast("typ.Any", None),
            path_identity=self.said("identity", self.identity),
            activity_getter=typ.cast("typ.Any", None),
            evidence=self.said("evidence", self.declined),
            scope_resolver=self.said("scope", self.scope),
            roots=(self.target,),
            mount_check=self.said("mount", self.mount),
        )
        return AttemptPorts(
            checks=checks,
            invocation=typ.cast("typ.Any", None),
            remove=remove,
            record=self.records.append,
            clock=lambda: now[0],
            guard=self.hold,
            revalidate=revalidate,
            running=self.said("running", self.running),
            classifier=lambda: stub(classify=self.said("atime", found)),
        )
