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
    """Read a member's identity below its directory handle, following no link.

    Returns
    -------
    Identity
        The identity now.

    Raises
    ------
    FileNotFoundError
        If the member, or a real directory on the way to it, is not there.
    """
    with _places(directory, [name]) as places:
        if name not in places:
            raise FileNotFoundError(name)
        parent, final = places[name]
        found = os.stat(final, dir_fd=parent, follow_symlinks=False)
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
        os.path.normpath(f"{parent}/{name}"): identity(name, handle)
        for parent, _, names, handle in os.fwalk(".", dir_fd=directory)
        for name in names
    }


def contents(directory: int, names: cabc.Iterable[str]) -> dict[str, bytes]:
    """Read files below a directory handle, following no link.

    Returns
    -------
    dict[str, bytes]
        The bytes of each name; empty when a component is not a real directory.
    """
    found = {}
    with _places(directory, names) as places:
        for name, (parent, final) in places.items():
            handle = os.open(final, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent)
            with os.fdopen(handle, "rb") as file:
                found[name] = file.read()
    return found


def written(before: dict[str, bytes], after: dict[str, bytes]) -> set[str]:
    """Name the files whose bytes are not what they were, new ones included.

    Returns
    -------
    set[str]
        The names a build wrote; a change of time or mode alone names nothing.
    """
    return {name for name, held in after.items() if before.get(name) != held}


@dataclasses.dataclass(frozen=True, slots=True)
class HeldUnit:
    """A profile whose locks are held, and one unit opened by handle."""

    locks_current: cabc.Callable[[], bool]
    directory: int


@contextlib.contextmanager
def held_unit(
    profile: Path,
    unit: Path,
    locks: cabc.Iterable[str],
    acquired: cabc.Callable[[], None] = lambda: None,
) -> cabc.Generator[HeldUnit]:
    """Open a profile and a unit of it by handle, holding the profile's locks.

    Yields
    ------
    HeldUnit
        With a check that every held lock is still the file at its name.
    """
    names = sorted(locks)
    opened = {"": os.open(profile, os.O_DIRECTORY | os.O_NOFOLLOW)}
    root = opened[""]
    try:
        directory = _open_below(opened, unit.relative_to(profile).parts)
        with held(names, directory=root) as locked:
            acquired()
            # What is held is the descriptor's file, whatever its name now says.
            want = {
                name: (found.st_dev, found.st_ino)
                for name, found in zip(names, locked, strict=True)
            }

            def current() -> bool:
                """Report whether every held lock is still the file at its name.

                Returns
                -------
                bool
                    ``False`` when a name is gone or leads elsewhere.
                """
                try:
                    named = {name: identity(name, root) for name in want}
                except FileNotFoundError:
                    return False
                return want == {n: (i.device, i.inode) for n, i in named.items()}

            yield HeldUnit(current, directory)
    finally:
        for descriptor in opened.values():
            os.close(descriptor)


# Where a member is: its parent's handle and its final name.
type Place = tuple[int, str]


def _open_below(opened: dict[str, int], parts: cabc.Iterable[str]) -> int:
    """Open a directory below ``opened[""]`` a component at a time, following no link.

    Returns
    -------
    int
        Its handle; every handle opened on the way is kept in ``opened``.
    """
    at = ""
    for part in parts:
        child = f"{at}{part}/"
        if child not in opened:
            flags = os.O_DIRECTORY | os.O_NOFOLLOW
            opened[child] = os.open(part, flags, dir_fd=opened[at])
        at = child
    return opened[at]


@contextlib.contextmanager
def _places(
    directory: int, names: cabc.Iterable[str]
) -> cabc.Generator[dict[str, Place]]:
    """Open each name's parent component by component, following no link.

    Yields
    ------
    dict[str, Place]
        Each name's place; empty when a component is not a real directory.
    """
    opened = {"": directory}
    places: dict[str, Place] = {}
    try:
        try:
            for name in names:
                *parents, final = name.split("/")
                places[name] = (_open_below(opened, parents), final)
        except FileNotFoundError, NotADirectoryError:
            places.clear()
        yield places
    finally:
        for descriptor in list(opened.values())[1:]:
            os.close(descriptor)


def _unchanged(place: Place, recorded: Identity, *, ctime: bool = True) -> bool:
    """Report whether a member is still as the manifest records it.

    Returns
    -------
    bool
        ``False`` when it differs or is gone.
    """
    try:
        now = identity(place[1], place[0])
    except FileNotFoundError:
        return False
    if not ctime:
        now = dataclasses.replace(now, ctime_ns=recorded.ctime_ns)
    return now == recorded


def _link_groups(members: dict[str, Identity], last: cabc.Set[str]) -> list[list[str]]:
    """Group the members by inode, in path order, those in ``last`` after the others.

    Each group stands at the place of its first name.

    Returns
    -------
    list[list[str]]
        The groups in removal order; none when a name in ``last`` shares its
        inode, so that groups are only ever formed among the others.
    """
    groups: dict[tuple[int, int], list[str]] = {}
    for name in sorted(members, key=lambda n: (n in last, n.split("/"))):
        recorded = members[name]
        groups.setdefault((recorded.device, recorded.inode), []).append(name)
    shared = any(len(g) > 1 and last & set(g) for g in groups.values())
    return [] if shared else list(groups.values())


def remove_members(
    unit: HeldUnit,
    members: dict[str, Identity],
    step: cabc.Callable[[str, str], None] = lambda stage, name: None,
    *,
    fingerprint: str = "",
) -> list[str]:
    """Unlink the manifest's members, outputs first, while every check passes.

    Members sharing an inode are a link group: every name is checked in full
    before the first is unlinked. The cleaner's own unlink then moves the change time of
    the others, so they are checked without it.

    Returns
    -------
    list[str]
        The members removed; the first failed check ends the work. None when a
        file in the ``fingerprint`` directory shares its inode.
    """
    removed: list[str] = []
    if not unit.locks_current():
        return removed
    step("locks-checked", "")
    last = {n for n in members if fingerprint and n.startswith(f"{fingerprint}/")}
    with _places(unit.directory, members) as places:
        for names in _link_groups(members, last) if places else []:
            # Again before the first of the fingerprint: it decides what is rebuilt.
            if names[0] in last and not unit.locks_current():
                break
            if not all(_unchanged(places[n], members[n]) for n in names):
                break
            for name in names:
                first, (parent, final) = name == names[0], places[name]
                if not first and not _unchanged(
                    places[name], members[name], ctime=False
                ):
                    return removed
                step("member-checked", name)
                os.unlink(final, dir_fd=parent)
                removed.append(name)
    return removed
