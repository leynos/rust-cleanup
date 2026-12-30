"""Interrupt the guarded remover in owned trees and verify the recorded prefix."""

import contextlib
import dataclasses
import os
import typing as typ
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from unittest import mock

import group_removal_support as units
import pytest
from attempt_world import IDENTITY, World
from hypothesis import example, given
from hypothesis import strategies as st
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
) -> list[str]:
    """Intercept only the named member, leaving earlier operations real.

    Returns
    -------
    list[str]
        Attempted names in order, including the interrupted call.
    """
    calls: list[str] = []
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
        calls.append(entry)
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
    return calls


@pytest.mark.parametrize("earlier", [False, True])
@pytest.mark.parametrize("exception", [KeyboardInterrupt, RuntimeError])
@pytest.mark.parametrize(
    "stage",
    [
        "lookup",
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
        if stage == "lookup":
            patch.setattr(type(ports), "remove", mock.PropertyMock(side_effect=error))
        elif stage in {"append", "directory-append"}:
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
    prefix = (EARLY,) if earlier else ()
    match stage:
        case "lookup" | "entry" | "append" | "pop":
            expected = ()
        case "directory-before" | "directory-after" | "release":
            expected = (*prefix, OUTPUT)
        case _:
            expected = prefix
    _check_failure(world, exception, expected)


def _check_failure(
    world: World, exception: type[BaseException], expected: tuple[PurePosixPath, ...]
) -> None:
    """Compare the only disposition and aggregate counts with a known prefix."""
    [record] = world.records
    reason = (
        Reason.CANCELLED if exception is KeyboardInterrupt else Reason.REMOVAL_FAILED
    )
    assert (record.state, record.reason) == (GroupState.FAILED, reason), "failure lost"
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
        earlier and stage in {"lookup", "entry", "append"}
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


@pytest.mark.parametrize("stage", ["before", "after", "pop"])
@pytest.mark.parametrize("exception", [KeyboardInterrupt, RuntimeError])
@given(earlier=st.integers(0, 8), later=st.integers(0, 8))
@example(earlier=0, later=0)
@example(earlier=0, later=2)
@example(earlier=1, later=0)
@example(earlier=1, later=2)
@example(earlier=3, later=0)
@example(earlier=3, later=2)
def test_interrupted_file_prefix(
    stage: str, exception: type[BaseException], earlier: int, later: int
) -> None:
    """An interrupted unlink cannot certify the last provisional name."""
    prefix = tuple(OUTPUT.with_name(f"a{i}") for i in range(earlier))
    suffix = tuple(OUTPUT.with_name(f"z{i}") for i in range(later))
    with TemporaryDirectory() as root:
        target = Path(root)
        profile = units.make_unit(target)
        for member in (*prefix, *suffix):
            (target / member).write_text(member.name, encoding="utf-8")
        with held_guard(target) as held:
            planned = GroupDisposition(units.listed(held).group, GroupState.PLANNED)
        world = World(target)
        ports = dataclasses.replace(
            world.ports(),
            guard=profile_guard,
            revalidate=lambda current, _group, _invocation: units.listed(current),
            remove=group_removal.remove_group,
        )
        error = exception("injected")
        with pytest.MonkeyPatch.context() as patch:
            calls = _disturb(patch, profile, stage, error)
            with pytest.raises(exception, match="injected") as caught:
                attempt_group(planned, IDENTITY, ports)
        assert caught.value is error, "exception replaced"
        assert calls == [p.name for p in (*prefix, OUTPUT)], "wrong injection point"
        assert states(profile) == dict.fromkeys(REQUIRED, "free"), "guard leaked"
        _check_survivors(profile, suffix, stage)
        confirmed = prefix[:-1] if stage == "pop" else prefix
        _check_failure(world, exception, confirmed)


def _check_survivors(
    profile: Path, suffix: tuple[PurePosixPath, ...], stage: str
) -> None:
    """Check surviving names and contents independently of the disposition."""
    survivors = {p.name: p.name for p in suffix}
    if stage != "after":
        survivors["output"] = "built"
    unit = profile / "unit"
    assert {p.name: p.read_text("utf-8") for p in unit.iterdir()} == survivors, (
        "unexpected survivors"
    )
