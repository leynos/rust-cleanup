"""Interrupt the guarded remover in owned trees and verify the recorded prefix."""

import contextlib
import dataclasses
import os
import typing as typ
from pathlib import Path, PurePosixPath
from unittest import mock

import group_removal_support as units
import pytest
from attempt_world import IDENTITY, World
from profile_guard_support import REQUIRED, before_call, held_guard, states

from rust_cleanup import group_removal, lease_lock
from rust_cleanup.artefact_contracts import GroupCounts, GroupDisposition
from rust_cleanup.artefact_vocabulary import GroupState
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_attempt import attempt_group
from rust_cleanup.profile_guard import profile_guard

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.profile_guard import GuardOutcome

OUTPUT = PurePosixPath("debug/unit/output")
EARLY = OUTPUT.with_name("first")


def _interrupt(profile: Path, stage: str, error: BaseException) -> typ.Never:
    """Move the held parent where requested and interrupt at the syscall."""
    if stage in {"move", "replace", "link"}:
        unit = profile / "unit"
        moved = unit.rename(profile / "original")
        match stage:
            case "replace":
                unit.mkdir()
                (unit / "other").write_bytes(b"new")
            case "link":
                unit.symlink_to(moved)
    raise error


def _disturb(
    patch: pytest.MonkeyPatch, profile: Path, stage: str, error: BaseException
) -> None:
    """Intercept only the named member, leaving earlier operations real."""
    name = "rmdir" if stage.startswith("directory") else "unlink"
    real = getattr(os, name)
    chosen = "unit" if name == "rmdir" else "output"

    def syscall(entry: str, *, dir_fd: int) -> None:
        """Inject on either side of the original operation.

        Raises
        ------
        OSError
            Force the remover to pop the provisional member before cleanup.
        """
        if entry != chosen:
            real(entry, dir_fd=dir_fd)
            return
        if stage.endswith("pop"):
            original = lease_lock.close_all

            def close(opened: list[int]) -> None:
                """Close the actual parents before interrupting cleanup."""
                patch.setattr(lease_lock, "close_all", original)
                original(opened)
                raise error

            patch.setattr(lease_lock, "close_all", close)
            raise OSError
        if stage.endswith("after"):
            real(entry, dir_fd=dir_fd)
        _interrupt(profile, stage, error)

    patch.setattr(os, name, syscall)


@pytest.mark.parametrize("earlier", [False, True])
@pytest.mark.parametrize("exception", [KeyboardInterrupt, RuntimeError])
@pytest.mark.parametrize(
    "stage",
    [
        "entry",
        "append",
        "before",
        "after",
        "pop",
        "move",
        "replace",
        "link",
        "directory-append",
        "directory-before",
        "directory-after",
        "directory-pop",
        "release",
    ],
)
def test_guarded_interruption(
    tmp_path: Path,
    stage: str,
    exception: type[BaseException],
    *,
    earlier: bool,
) -> None:
    """An absent old path cannot confirm removal through an original handle."""
    profile = units.make_unit(tmp_path)
    if earlier:
        (tmp_path / EARLY).touch()
    with held_guard(tmp_path) as held:
        planned = GroupDisposition(units.listed(held).group, GroupState.PLANNED)
    world = World(tmp_path)
    error = exception("injected")

    @contextlib.contextmanager
    def guard(target: Path, relative: PurePosixPath) -> cabc.Generator[GuardOutcome]:
        """Interrupt after normal removal only once the actual guard is free.

        Yields
        ------
        GuardOutcome
            The production guard.
        """
        with profile_guard(target, relative) as outcome:
            yield outcome
        if stage == "release":
            raise error

    ports = dataclasses.replace(
        world.ports(),
        guard=guard,
        revalidate=lambda current, _group, _invocation: units.listed(current),
        remove=mock.Mock(side_effect=error)
        if stage == "entry"
        else group_removal.remove_group,
    )
    with pytest.MonkeyPatch.context() as patch:
        if stage in {"append", "directory-append"}:
            hook = "_take" if stage == "append" else "_remove_directories"
            before_call(patch, (group_removal, hook), mock.Mock(side_effect=error))
        elif stage != "release":
            _disturb(patch, profile, stage, error)
        with pytest.raises(exception, match="injected") as caught:
            attempt_group(planned, IDENTITY, ports)
    assert caught.value is error, "replaced the interruption"
    assert states(profile) == dict.fromkeys(REQUIRED, "free"), "guard leaked"
    _check_record(world, stage, exception, earlier=earlier)
    _check_disk(profile, stage, earlier=earlier)


def _check_record(
    world: World, stage: str, exception: type[BaseException], *, earlier: bool
) -> None:
    """Assert the handwritten lower bound and both compatible counts."""
    [record] = world.records
    reason = (
        Reason.CANCELLED if exception is KeyboardInterrupt else Reason.REMOVAL_FAILED
    )
    assert (record.state, record.reason) == (GroupState.FAILED, reason), "failure lost"
    prefix = (EARLY,) if earlier else ()
    match stage:
        case "entry" | "append" | "pop":
            expected = ()
        case "directory-before" | "directory-after" | "release":
            expected = (*prefix, OUTPUT)
        case _:
            expected = prefix
    assert record.completed_members == expected, "uncertain or missing member"
    counted = GroupCounts.from_dispositions(world.records)
    assert counted == GroupCounts(0, 0, 1, 0, len(expected), int(bool(expected))), (
        "counts"
    )


def _check_disk(profile: Path, stage: str, *, earlier: bool) -> None:
    """Check the original output and replacements independently of the record."""
    unit = profile / "unit"
    original = profile / "original" if stage in {"move", "replace", "link"} else unit
    assert (original / "first").exists() == (
        earlier and stage in {"entry", "append"}
    ), "prefix"
    if stage.startswith("directory") or stage in {"after", "release"}:
        assert not (original / "output").exists(), "unlink never ran"
    else:
        assert (original / "output").read_bytes() == b"built", "lost original"
    assert original.exists() == (stage not in {"directory-after", "release"}), "rmdir"
    match stage:
        case "replace":
            assert (unit / "other").read_bytes() == b"new", "replacement changed"
        case "link":
            assert unit.readlink() == original, "link changed"
        case "move":
            assert not unit.exists(), "old path still present"
