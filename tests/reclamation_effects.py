"""Confirm private-fixture effects separately from pre-syscall audit intent.

This observer never authorizes removal. Its metadata probes use the remover's
held parent descriptor and never follow links. A row with uncertain evidence
cannot publish successful timings. Use a fresh observer for each invocation.
"""

import collections
import contextlib
import dataclasses
import functools
import os
import time
import typing as typ
from pathlib import PurePosixPath

from rust_cleanup import group_removal
from rust_cleanup.artefact_vocabulary import FileType, GroupState

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    import pytest

    from rust_cleanup.artefact_contracts import ArtefactGroup, GroupDisposition, Member
    from rust_cleanup.artefact_vocabulary import GroupLayout

type GroupKey = tuple[Path, PurePosixPath, GroupLayout, str]


def key_of(group: ArtefactGroup) -> GroupKey:
    """Keep targets, profiles, grammars and hashes distinct in test observations.

    Returns
    -------
    GroupKey
        For example, one hash in two targets produces two observation keys.
    """
    return group.target, group.profile, group.layout, group.hash


@dataclasses.dataclass(slots=True)
class Effects:
    """Bounded, source-only confirmations from one disposable invocation.

    For example, a successful unlink followed by a failed metadata unlink
    records a first file effect and no completed group. It records no freed
    bytes: only a fresh usage reading can establish actual recovery.
    """

    clock: cabc.Callable[[], int] = time.perf_counter_ns
    limit: int = 150_000
    first_file: int | None = None
    first_group: int | None = None
    first_whole: int | None = None
    confirmed: dict[GroupKey, list[PurePosixPath]] = dataclasses.field(
        default_factory=dict
    )
    expected: dict[GroupKey, int] = dataclasses.field(default_factory=dict)
    delivered: set[GroupKey] = dataclasses.field(default_factory=set)
    uncertain: collections.Counter[str] = dataclasses.field(
        default_factory=collections.Counter
    )
    active: GroupKey | None = None
    members: int = 0
    started: int = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        """Reserve a positive observation budget before any fixture mutation.

        Raises
        ------
        ValueError
            If the observation budget is not positive.
        """
        if self.limit <= 0:
            message = "positive observer budget required"
            raise ValueError(message)
        self.started = self.clock()

    @contextlib.contextmanager
    def group(self, group: ArtefactGroup) -> cabc.Generator[None]:
        """Attribute one attempt to the complete, non-aliased group identity.

        Yields
        ------
        None
            The original attempt runs without changes to its ports.

        Raises
        ------
        ValueError
            If the group repeats, nests inside another, or exceeds the budget.

        Examples
        --------
        A second target with the same profile and hash gets a different key.
        """
        key = key_of(group)
        if self.active is not None or key in self.confirmed:
            message = "duplicate or nested group observation"
            raise ValueError(message)
        if len(self.confirmed) >= self.limit:
            message = "group observation budget exhausted"
            raise ValueError(message)
        self.confirmed[key] = []
        self.expected[key] = group.entries
        self.active = key
        try:
            yield
        finally:
            self.active = None

    def watch(self, patch: pytest.MonkeyPatch) -> None:
        """Wrap the real member boundary using the caller's restoring context.

        The existing audit hook, when installed in a child, remains independent.
        """
        original = group_removal._take

        def take(
            remove: cabc.Callable[..., None],
            place: tuple[int, str],
            member: Member,
            completed: list[PurePosixPath],
        ) -> None:
            """Observe only after the original removal returns normally."""
            is_original = self._original(place, member)
            try:
                original(remove, place, member, completed)
            except BaseException:
                if is_original:
                    self._interrupted(place)
                raise
            if is_original:
                self._member(place, member)

        patch.setattr(group_removal, "_take", take)

    def _interrupted(self, place: tuple[int, str]) -> None:
        """Retain uncertainty if an interrupted call may already have acted."""
        try:
            os.stat(place[1], dir_fd=place[0], follow_symlinks=False)
        except FileNotFoundError:
            self.uncertain["member-call-interrupted"] += 1
        except OSError:
            self.uncertain["member-inspection"] += 1

    def _original(self, place: tuple[int, str], member: Member) -> bool:
        """Require the expected inode before attributing any later absence.

        Returns
        -------
        bool
            Whether this name still identifies the planned member.
        """
        try:
            found = os.stat(place[1], dir_fd=place[0], follow_symlinks=False)
        except OSError:
            self.uncertain["member-before"] += 1
            return False
        if (found.st_dev, found.st_ino) != (member.device, member.inode):
            self.uncertain["member-before"] += 1
            return False
        return True

    def _member(self, place: tuple[int, str], member: Member) -> None:
        """Confirm absence through the same held parent after a normal return.

        Unknown metadata is counted without changing production control flow.
        No-op removal therefore supplies no confirmed member or file time.
        """
        inspect = functools.partial(
            os.stat, place[1], dir_fd=place[0], follow_symlinks=False
        )
        if not self._absent(inspect, "member"):
            return
        if self.active is None or self.members >= self.limit:
            self.uncertain["member-attribution"] += 1
            return
        self.confirmed[self.active].append(PurePosixPath(member.relative_path))
        self.members += 1
        if member.file_type is FileType.FILE and self.first_file is None:
            self.first_file = self.clock() - self.started

    def _absent(
        self,
        inspect: cabc.Callable[[], os.stat_result],
        kind: typ.Literal["member", "whole"],
    ) -> bool:
        """Classify one no-follow metadata observation without changing its caller.

        Returns
        -------
        bool
            True only for observed absence; unknown metadata stays uncertain.
        """
        try:
            inspect()
        except FileNotFoundError:
            return True
        except OSError:
            self.uncertain[f"{kind}-inspection"] += 1
        else:
            self.uncertain[f"{kind}-still-present"] += 1
        return False

    def _register_delivery(self, key: GroupKey) -> bool:
        """Accept at most one terminal record per key inside the declared bound.

        Returns
        -------
        bool
            False also after overflow, which makes the whole receipt uncertain.
        """
        if key in self.delivered:
            self.uncertain["duplicate-delivery"] += 1
            return False
        if len(self.delivered) >= self.limit:
            self.uncertain["terminal-budget"] += 1
            return False
        self.delivered.add(key)
        return True

    def record(self, record: GroupDisposition) -> None:
        """Observe a delivered terminal record, before any later usage reread.

        A completion with no independently confirmed prefix cannot establish
        completed-group time. Failed and preserved dispositions never do so.
        """
        key = key_of(record.group)
        if not self._register_delivery(key):
            return
        if record.state is not GroupState.COMPLETED:
            return
        observed = self.confirmed.get(key)
        if not observed:
            self.uncertain["completed-without-prefix"] += 1
            return
        if (
            len(observed) != self.expected.get(key)
            or tuple(observed) != record.completed_members
        ):
            self.uncertain["completed-without-prefix"] += 1
            return
        if self.first_group is None:
            self.first_group = self.clock() - self.started

    def whole(self, target: Path, *, succeeded: bool) -> None:
        """Observe the real deleter's result and the original target name.

        A false result, a replacement, or unreadable metadata supplies no
        completion. This does not assert that a leftover holding is empty.
        """
        if not succeeded:
            return
        if self._absent(target.lstat, "whole") and self.first_whole is None:
            self.first_whole = self.clock() - self.started

    def require_consistent(self) -> None:
        """Refuse to publish a positive qualification with uncertain effects.

        Raises
        ------
        ValueError
            If any confirmation is uncertain or contradicts physical evidence.
        """
        if self.uncertain:
            message = f"uncertain reclamation observations: {self.uncertain}"
            raise ValueError(message)
