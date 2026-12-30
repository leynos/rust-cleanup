"""Witness the physical operations and usage samples of one CLI matrix row.

The matrix has one synthetic volume and at most one removal of each kind.
An ordered transcript distinguishes the two equal readings that follow a
whole target and its independent retained neighbour under pressure.
"""

import dataclasses
import typing as typ

from matrix_contract import require
from relisting_support import HASH

from rust_cleanup import sweep

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    import pytest
    from matrix_subject import Subject

    from rust_cleanup.artefact_contracts import ArtefactGroup
    from rust_cleanup.filesystem import UsageGetter


class Event(typ.NamedTuple):
    """An actual port call or return, using fixture-relative labels only."""

    action: str
    mount: str
    subject: str = ""
    confirmed: tuple[str, ...] = ()
    reading: float | None = None


@dataclasses.dataclass(slots=True)
class Timeline:
    """Observe the private subject without replacing a guard or removal policy."""

    subject: Subject
    events: list[Event] = dataclasses.field(default_factory=list)

    def _label(self, path: Path) -> str:
        """Normalize a candidate while keeping its concrete fixture identity.

        Returns
        -------
        str
            The relative path including the synthetic mount name.
        """
        return path.relative_to(self.subject.lab.home).as_posix()

    def meter(self, getter: UsageGetter) -> UsageGetter:
        """Keep each requested mount and the actual answer, including loss.

        Returns
        -------
        UsageGetter
            The same measurement port with observation at call time.
        """

        def sample(path: Path) -> float:
            """Delegate once even when the adapter raises.

            Returns
            -------
            float
                The usage observed for this mount.

            Raises
            ------
            OSError
                Propagate an unreadable measurement to the real recovery policy.
            """
            mount = self._label(path)
            try:
                value = getter(path)
            except OSError:
                self.events.append(Event("read", mount))
                raise
            self.events.append(Event("read", mount, reading=value))
            return value

        return sample

    def watch_whole(self, patch: pytest.MonkeyPatch) -> None:
        """Wrap the default deletion adapter without changing leftover handling."""
        delete = sweep.delete_directory

        def remove(directory: Path, *, warn: cabc.Callable[[str], None]) -> bool:
            """Reject any unexpected destination before entering the remover.

            Returns
            -------
            bool
                The underlying whole-target result.
            """
            require(directory == self.subject.whole, directory)
            name = self._label(directory)
            mount = name.partition("/")[0]
            self.events.append(Event("whole-enter", mount, name))
            result = delete(directory, warn=warn)
            require(result and not directory.exists(), directory)
            self.events.append(Event("whole-return", mount, name, (name,)))
            return result

        patch.setattr(sweep, "delete_directory", remove)

    def group(self, group: ArtefactGroup, confirmed: tuple[str, ...] | None) -> None:
        """Mark entry with None, or use the prefix returned by the real remover."""
        require(group.target == self.subject.target, group.target)
        name = self._label(group.target)
        identity = f"{name}/{group.profile}/{group.layout.value}/{group.hash}"
        action = "group-enter" if confirmed is None else "group-return"
        self.events.append(
            Event(action, name.partition("/")[0], identity, confirmed or ())
        )

    def _expected_attempts(self) -> cabc.Iterator[tuple[Event, Event]]:
        """Order the attempted removals independently of the observed transcript.

        Yields
        ------
        tuple[Event, Event]
            Entry and return, including refusals after removal starts.
        """
        subject = self.subject
        if subject.selected and not subject.dry:
            whole = "a/0/cold/target"
            yield (
                Event("whole-enter", "a", whole),
                Event("whole-return", "a", whole, (whole,)),
            )
        if subject.trace["removal"] is not None:
            group = f"a/0/kept/target/debug/{subject.layout.value}/{HASH}"
            yield (
                Event("group-enter", "a", group),
                Event("group-return", "a", group, subject.expected_members()),
            )

    def verify(self) -> None:
        """Require an initial observation and one read per measured attempt."""
        readings = iter(self.subject.clocks())
        expected = [Event("read", "a", reading=next(readings))]
        for attempt in self._expected_attempts():
            expected.extend(attempt)
            if self.subject.mode != "normal" or attempt[0].action == "group-enter":
                expected.append(Event("read", "a", reading=next(readings)))
        require(self.events == expected, ("operation timeline", self.events, expected))
