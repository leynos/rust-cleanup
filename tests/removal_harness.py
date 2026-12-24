"""Remove a unit's files as ADR 001 amendment A3 describes, step by step.

This shows the protocol's checks and its window. It is not the guard, which
roadmap 3.1.1 implements. A test can act between the steps through ``step``.
"""

import contextlib
import dataclasses
import functools
import os
import typing as typ

from cargo_witness_profile import held

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


@dataclasses.dataclass(frozen=True, slots=True)
class Identity:
    """What a manifest records of a member; a writer cannot set ``ctime``."""

    device: int
    inode: int
    size: int
    mtime_ns: int
    ctime_ns: int


def identity(name: str, directory: int) -> Identity:
    """Read a member's identity, relative to its directory handle.

    Returns
    -------
    Identity
        The identity now.
    """
    found = os.stat(name, dir_fd=directory, follow_symlinks=False)
    fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
    return Identity(*map(functools.partial(getattr, found), fields))


def manifest(directory: int) -> dict[str, Identity]:
    """List the files below a directory handle with their identities.

    Returns
    -------
    dict[str, Identity]
        By path relative to the handle.
    """
    return {
        os.path.normpath(f"{parent}/{name}"): identity(f"{parent}/{name}", directory)
        for parent, _, names, _ in os.fwalk(".", dir_fd=directory)
        for name in names
    }


@dataclasses.dataclass(frozen=True, slots=True)
class HeldUnit:
    """A profile whose locks are held, and one unit opened by handle."""

    locks_current: cabc.Callable[[], bool]
    directory: int


@contextlib.contextmanager
def held_unit(
    profile: Path, unit: Path, locks: cabc.Iterable[str]
) -> cabc.Generator[HeldUnit]:
    """Open a profile and a unit of it by handle, holding the profile's locks.

    Yields
    ------
    HeldUnit
        With a check that every held lock is still the file at its name.
    """
    names = sorted(locks)
    descriptors = [os.open(profile, os.O_DIRECTORY | os.O_NOFOLLOW)]
    root = descriptors[0]
    try:
        flags = os.O_DIRECTORY | os.O_NOFOLLOW
        descriptors.append(os.open(unit.relative_to(profile), flags, dir_fd=root))
        with held([profile / name for name in names]):
            want = {(name, (profile / name).stat().st_ino) for name in names}
            # A held lock is current while its name still leads to its inode.
            now = functools.partial(os.scandir, root)
            yield HeldUnit(
                lambda: want <= {(e.name, e.inode()) for e in now()}, descriptors[1]
            )
    finally:
        for descriptor in descriptors:
            os.close(descriptor)


def _unchanged(
    unit: HeldUnit, name: str, recorded: Identity, *, ctime: bool = True
) -> bool:
    """Report whether a member is still as the manifest records it.

    Returns
    -------
    bool
        ``False`` when it differs or is gone.
    """
    try:
        now = identity(name, unit.directory)
    except FileNotFoundError:
        return False
    if not ctime:
        now = dataclasses.replace(now, ctime_ns=recorded.ctime_ns)
    return now == recorded


def remove_members(
    unit: HeldUnit,
    members: dict[str, Identity],
    step: cabc.Callable[[str, str], None] = lambda stage, name: None,
    *,
    fingerprint: str = "",
) -> list[str]:
    """Unlink the manifest's members, outputs first, while every check passes.

    Members sharing an inode are a link group: every name is checked in full
    before the first is unlinked. Our own unlink then moves the change time of
    the others, so they are checked without it.

    Returns
    -------
    list[str]
        The members removed; the first failed check ends the work. None when a
        link group spans the outputs and the ``fingerprint`` directory.
    """
    removed: list[str] = []
    if not unit.locks_current():
        return removed
    step("locks-checked", "")
    last = {n for n in members if fingerprint and n.startswith(f"{fingerprint}/")}
    groups: dict[tuple[int, int], list[str]] = {}
    for name in sorted(members, key=last.__contains__):
        recorded = members[name]
        groups.setdefault((recorded.device, recorded.inode), []).append(name)
    if any(0 < len(last.intersection(names)) < len(names) for names in groups.values()):
        return removed
    for names in groups.values():
        if not all(_unchanged(unit, name, members[name]) for name in names):
            break
        for name in names:
            first = name == names[0]
            if not first and not _unchanged(unit, name, members[name], ctime=False):
                return removed
            step("member-checked", name)
            os.unlink(name, dir_fd=unit.directory)
            removed.append(name)
    return removed
