"""Observe audit intent and confirmed effects in a disposable child.

Called by test_effect_audit.py with an owned fixture directory and Cargo layout,
this probe installs an irreversible audit hook, exercises a kernel refusal and
real output unlink through reclamation_effects, then emits one JSON receipt.
The hook dies with the child; real guard-release checks precede success.
"""

import dataclasses
import json
import os
import sys
import typing as typ
from pathlib import Path, PurePosixPath

import pytest
import relisting_support as planning
from attempt_support import ORDER
from matrix_contract import require
from profile_guard_support import EVERY_LOCK, states
from reclamation_effects import Effects
from sweep_events import Tally

from rust_cleanup import group_relisting, group_removal
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from rust_cleanup.artefact_contracts import ArtefactGroup, Member
    from rust_cleanup.lease_handle import Lease


@dataclasses.dataclass(slots=True)
class AuditRow:
    """One fixed owned fixture; no audit event itself confirms a removal."""

    target: Path
    effects: Effects
    tally: Tally
    completed: list[PurePosixPath] = dataclasses.field(default_factory=list)
    refusal: dict[str, int | float | bool | None] | None = None
    has_positive_unlink: bool = False

    def take(self, member: Member, *, succeeds: bool) -> None:
        """Observe one genuine kernel operation through the existing member port."""
        path = self.target / member.relative_path
        parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            if succeeds:
                group_removal._take(
                    os.unlink, (parent, path.name), member, self.completed
                )
                require(not path.exists(), "the positive unlink did not act")
                require(
                    self.effects.first_file is not None,
                    "real unlink lacked confirmation",
                )
                self.has_positive_unlink = True
            else:
                with pytest.raises(IsADirectoryError) as caught:
                    group_removal._take(
                        os.unlink, (parent, path.name), member, self.completed
                    )
                require(
                    self.tally.first_removal is not None,
                    "failed syscall lacked audit intent",
                )
                require(
                    self.effects.first_file is None, "audit intent supplied file timing"
                )
                require(self.effects.members == 0, "audit intent supplied an effect")
                require(not self.completed, "kernel refusal recorded a removal")
                is_directory = path.is_dir()
                require(is_directory, "kernel refusal changed the directory")
                self.refusal = {
                    "errno": caught.value.errno,
                    "audit_seconds": self.tally.first_removal,
                    "confirmed": self.effects.members,
                    "still_directory": is_directory,
                }
        finally:
            os.close(parent)

    def claim(self, registry: LeaseRegistry) -> Lease:
        """Acquire a new real kernel claim, for admission or independent recheck.

        Returns
        -------
        Lease
            The independently opened exclusive lease.

        Raises
        ------
        AssertionError
            An acquired result supplied no held descriptor.
        """
        status, lease = registry.try_exclusive(self.target)
        require(status is LeaseStatus.ACQUIRED, status)
        if lease is None:
            message = "missing acquired lease"
            raise AssertionError(message)
        return lease

    def controls(self, members: tuple[Member, ...], layout: GroupLayout) -> None:
        """Choose different real syscall inputs from the guarded manifest."""
        output = ORDER[layout][0]
        parent = str(PurePosixPath(output).parent)
        self.take(next(m for m in members if m.relative_path == parent), succeeds=False)
        self.take(next(m for m in members if m.relative_path == output), succeeds=True)

    def run(self, group: ArtefactGroup, registry: LeaseRegistry) -> None:
        """Hold real guards for both controls, then independently claim again."""
        try:
            with (
                self.claim(registry),
                planning.guarded(group) as held,
                self.effects.group(group),
            ):
                listing = group_relisting.relist(held, group, frozenset())
                sys.addaudithook(self.tally.hook)
                with pytest.MonkeyPatch.context() as patch:
                    self.effects.watch(patch)
                    self.controls(listing.members, group.layout)
                require(not self.tally.unplaced, self.tally.unplaced)
                self.effects.require_consistent()
        finally:
            with self.claim(registry):
                pass
            require(
                states(self.target / "debug") == dict.fromkeys(EVERY_LOCK, "free"),
                "audit fixture retained a profile guard",
            )


def main(directory: str, grammar: str) -> None:
    """Require audit intent without effect, then a separate positive unlink."""
    home = Path(directory)
    target = home / "target"
    planning.write_unit(target, GroupLayout(grammar))
    (group,) = planning.planned(target, planning.invocation())
    row = AuditRow(target, Effects(limit=group.entries), Tally(target))
    row.run(group, LeaseRegistry(home / "leases"))
    sys.stdout.write(
        json.dumps({
            "audit_without_effect": row.refusal is not None
            and row.refusal["confirmed"] == 0,
            "positive_unlink": row.has_positive_unlink,
            "refusal": row.refusal,
            "members": row.effects.members,
            "group_completed": row.effects.first_group is not None,
            "guards_released": True,
        })
    )


if __name__ == "__main__":
    main(*sys.argv[1:])
