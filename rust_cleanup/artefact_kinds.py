"""Say why a group's files keep it: ADR 001's amendment A3.

A unit may be removed in part only when a real-Cargo witness shows that the next
build recovers from the loss of any one of its files. Cargo names a unit's kind
in the files of its fingerprint directory; every kind without such a witness is
kept, as is a unit that holds what no witness covered.
"""

import typing as typ

from rust_cleanup.artefact_vocabulary import FileType, PreservationReason

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_manifest import Listing

# The witnessed kinds; ``docs/design/cargo-lock-matrix.json`` records them.
ELIGIBLE_KINDS = frozenset({
    "lib",
    "bin",
    "test-lib",
    "test-bin",
    "test-integration-test",
    "test-bench",
    "example",
    "build-script",
    "doc-lib",
})
# A build script's run is a kind of its own, which does not recover.
_KINDS = ELIGIBLE_KINDS | {"run-build-script"}
_SPLIT_DEBUG = (".dwo", ".dwp", ".o")


def kind_of(names: cabc.Iterable[str]) -> str | None:
    """Name a unit's kind from the files of its fingerprint directory.

    Parameters
    ----------
    names : collections.abc.Iterable[str]
        The names of those files.

    Returns
    -------
    str | None
        The one kind that prefixes a name, or ``None`` when none or several do.

    Examples
    --------
    >>> kind_of(["dep-lib-probe", "lib-probe", "lib-probe.json"])
    'lib'
    >>> kind_of(["run-build-script-build-script-build"])
    'run-build-script'
    >>> kind_of(["invoked.timestamp"]) is None
    True
    """
    found = {kind for name in names for kind in _KINDS if name.startswith(f"{kind}-")}
    return found.pop() if len(found) == 1 else None


def shares_a_fingerprint(listing: Listing) -> bool:
    """Say whether a fingerprint file of a group has another name, anywhere.

    A read through that name would renew the file's access time, and Cargo
    gives no fingerprint file a second one. The link count of the walk's
    status is judged, so the other name need not be in the target.

    Returns
    -------
    bool
        ``True`` also where a link count is not known.

    Examples
    --------
    >>> from rust_cleanup.artefact_vocabulary import GroupLayout
    >>> empty = Listing("debug", "0" * 16, GroupLayout.LEGACY, (), (), (), ())
    >>> shares_a_fingerprint(empty)
    False
    """
    inside = tuple(f"{directory}/" for directory in listing.fingerprints)
    return any(
        member.nlink != 1
        and member.file_type is FileType.FILE
        and member.relative_path.startswith(inside)
        for member in listing.members
    )


def _file_names(
    listing: Listing, directories: set[str]
) -> tuple[dict[str, list[str]], list[str]]:
    """Separate kind evidence from output names in one pass over the members.

    Returns
    -------
    tuple
        Direct file names for every fingerprint directory, including empty
        lists, and output names outside all fingerprint subtrees. For example,
        a nested fingerprint file contributes to neither collection.
    """
    inside = tuple(f"{directory}/" for directory in directories)
    names: dict[str, list[str]] = {directory: [] for directory in directories}
    outputs: list[str] = []
    for member in listing.members:
        if member.file_type is not FileType.FILE:
            continue
        parent, _, name = member.relative_path.rpartition("/")
        if parent in names:
            names[parent].append(name)
        elif not member.relative_path.startswith(inside):
            outputs.append(name)
    return names, outputs


def unit_reason(listing: Listing) -> PreservationReason | None:
    """Say why a group's own files keep it, whatever its age or mount.

    Where several apply, the first of these is given: a fingerprint file with
    another name; a kind without a witness, split debug information, or anything
    but files in a fingerprint directory; then no output.

    Parameters
    ----------
    listing : Listing
        One group's members.

    Returns
    -------
    PreservationReason | None
        The reason, or ``None``.

    Examples
    --------
    >>> from rust_cleanup.artefact_vocabulary import GroupLayout
    >>> empty = Listing("debug", "0" * 16, GroupLayout.LEGACY, (), (), (), ())
    >>> unit_reason(empty).value
    'no-output'
    """
    if shares_a_fingerprint(listing):
        return PreservationReason.SHARED_FINGERPRINT
    directories = set(listing.fingerprints)
    names, outputs = _file_names(listing, directories)
    unwitnessed = any(kind_of(found) not in ELIGIBLE_KINDS for found in names.values())
    unwitnessed |= any(name.endswith(_SPLIT_DEBUG) for name in outputs)
    unwitnessed |= any(
        member.relative_path.rpartition("/")[0] in directories
        for member in listing.members
        if member.file_type is not FileType.FILE
    )
    if unwitnessed:
        return PreservationReason.UNWITNESSED_KIND
    return None if outputs else PreservationReason.NO_OUTPUT
