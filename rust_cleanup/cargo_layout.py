"""Positive evidence that a directory holds Cargo build output.

Cargo writes ``CACHEDIR.TAG`` only when it creates the target directory
itself, so a directory that already existed stays unmarked
(rust-lang/cargo#12441). A marker-only rule therefore misses real build output,
which is what left hundreds of gigabytes behind on the host this tool exists
for. A directory name is no better: Cargo accepts any ``--target-dir``, and
worktree tooling routinely names build outputs after the branch or variant it
belongs to.

This module therefore recognizes the layout Cargo itself creates. A build
directory holds ``.rustc_info.json`` at its root and a profile directory that
contains at least one of Cargo's own artefacts. Anything less is reported with
a reason instead of being offered for deletion, because the cost of deleting a
source tree is far higher than the cost of leaving build output behind.

The evidence deliberately accepts *any* single artefact. A partially cleaned
output loses ``.fingerprint`` and ``deps`` while keeping ``.cargo-lock``,
``build``, ``examples``, and ``incremental``; requiring both of the first two
would miss exactly the directories this tool exists to reclaim.
"""

import os
import stat
import typing as typ

from rust_cleanup.holding import is_holding

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

CARGO_INFO = ".rustc_info.json"

# Cargo writes this marker only when it creates the target directory itself.
CACHEDIR_TAG = "CACHEDIR.TAG"

# One of these inside a profile is enough to prove Cargo owns the directory.
PROFILE_ARTEFACTS = frozenset({".cargo-lock", ".fingerprint", "deps", "build"})

# A crate checkout keeps its sources beside its manifest or repository state.
SOURCE_MARKERS = frozenset({"Cargo.toml", ".git"})

# Fixed tokens, so a reason can be reported or counted without carrying a path.
OMIT_UNMARKED = "unmarked-no-evidence"
OMIT_LOOKALIKE = "lookalike"
OMIT_SYMLINK = "symlink"
OMIT_SOURCE = "source-tree"

# Declines the conservative fallback may reconsider. The base rule refuses these
# because the layout it needs is gone; that is exactly the partial-cleanup case
# the fallback exists for. Every other base decline - a symbolic link or a
# source tree - is final, because no additional evidence makes a checkout or a
# link disposable output.
RECONSIDERABLE = frozenset({OMIT_UNMARKED, OMIT_LOOKALIKE})


def _names(directory: Path) -> set[str]:
    """Return the entry names directly inside ``directory``.

    Returns
    -------
    set[str]
        The names of the directory's direct children.

    Raises
    ------
    OSError
        If the directory cannot be read, which callers treat as an inspection
        failure rather than as an empty directory.
    """  # ruff: ignore[extraneous-docstring-exception] - scandir raises it.
    with os.scandir(directory) as entries:
        return {entry.name for entry in entries}


def _listed(directory: Path) -> tuple[set[str], set[str]]:
    """Return the entry names in ``directory``, and those naming directories.

    The kinds come with the listing, so a file is never asked about again.

    Returns
    -------
    tuple[set[str], set[str]]
        Every direct child's name, and the names of the directories among them,
        links not followed.

    Raises
    ------
    OSError
        If the directory cannot be read, or an entry's kind cannot be asked.
    """  # ruff: ignore[extraneous-docstring-exception] - scandir raises it.
    with os.scandir(directory) as entries:
        kinds = {entry.name: entry.is_dir(follow_symlinks=False) for entry in entries}
    return set(kinds), {name for name, is_dir in kinds.items() if is_dir}


def _is_plain_directory(path: Path) -> bool:
    """Return whether ``path`` is a directory rather than a link to one.

    Returns
    -------
    bool
        Whether the entry is a real directory, so a link cannot smuggle extra
        evidence into the layout test.

    Raises
    ------
    OSError
        If the entry cannot be asked. "Unknown" is not "not a directory".
    """  # ruff: ignore[extraneous-docstring-exception] - lstat raises it.
    return stat.S_ISDIR(path.lstat().st_mode)


def _holds_profile_artefact(profile: Path) -> bool:
    """Return whether ``profile`` is Cargo output rather than a checkout.

    A profile legitimately holds Cargo's build artefacts. A directory that
    also carries a checkout marker is a source tree that happens to contain a
    build directory, and it must not supply the evidence that allows its
    parent to be deleted recursively.

    Returns
    -------
    bool
        Whether a Cargo artefact is present without a source marker.

    Raises
    ------
    OSError
        If the profile cannot be read.
    """  # ruff: ignore[extraneous-docstring-exception] - _names raises it.
    names = _names(profile)
    return SOURCE_MARKERS.isdisjoint(names) and not PROFILE_ARTEFACTS.isdisjoint(names)


def _holds_nested_profile_artefact(profile: Path) -> bool:
    """Return whether a triple directory directly below ``profile`` qualifies.

    A build that targets an explicit triple nests the profile one level deeper:
    ``target/<triple>/<profile>``. Only that shape is inspected, so an
    unrelated directory further down cannot supply the evidence. The
    intermediate directory is checked for a checkout marker too, because a
    nested source tree must not qualify either.

    Returns
    -------
    bool
        Whether ``profile`` is not a checkout and a plain child holds Cargo
        artefacts.

    Raises
    ------
    OSError
        If ``profile`` or a child cannot be read.
    """  # ruff: ignore[extraneous-docstring-exception] - _names raises it.
    names, directories = _listed(profile)
    if not SOURCE_MARKERS.isdisjoint(names):
        return False
    return any(
        _is_plain_directory(profile / nested)
        and _holds_profile_artefact(profile / nested)
        for nested in directories
    )


def has_profile_evidence(target: Path, entries: set[str]) -> bool:
    """Return whether ``target`` holds a Cargo profile directory.

    A profile sits directly below the build root, or one level further down
    when a target triple separates them. Only those two shapes are accepted, so
    an unrelated nested project cannot supply the evidence for its parent.

    Parameters
    ----------
    target : pathlib.Path
        Candidate build-output directory.
    entries : set[str]
        Names of the directory's direct children, already read by the caller,
        less any its listing showed not to be directories.

    Returns
    -------
    bool
        Whether Cargo's profile layout is present.

    Raises
    ------
    OSError
        If a directory that would provide the evidence cannot be read.
    """  # ruff: ignore[extraneous-docstring-exception] - _names raises it.
    profiles = [target / name for name in entries if not is_holding(target / name)]
    return any(
        _is_plain_directory(profile)
        and (
            _holds_profile_artefact(profile) or _holds_nested_profile_artefact(profile)
        )
        for profile in profiles
    )


def is_profile_tree(path: Path) -> bool | None:
    """Report whether ``path`` is a profile, or a triple holding profiles.

    Parameters
    ----------
    path : pathlib.Path
        Entry of a target.

    Returns
    -------
    bool | None
        Whether it holds Cargo profile output, or ``None`` when the entry
        cannot be inspected or listed.

    Examples
    --------
    >>> from pathlib import Path
    >>> is_profile_tree(Path("/nonexistent"))
    False
    """
    try:
        if not stat.S_ISDIR(path.lstat().st_mode):
            return False
        return _holds_profile_artefact(path) or _holds_nested_profile_artefact(path)
    except FileNotFoundError, NotADirectoryError:
        return False
    except OSError:
        return None


def holds_rustc_info(directory: Path) -> bool:
    """Report whether a directory holds ``.rustc_info.json``.

    The explicit stat keeps a permission failure distinguishable from an
    absent file, so an uninspectable candidate makes the scan incomplete
    instead of quietly disappearing from the candidate list.

    Returns
    -------
    bool
        Whether the file is present.

    Raises
    ------
    OSError
        If that cannot be established.
    """  # ruff: ignore[extraneous-docstring-exception] - stat raises it.
    try:
        return stat.S_ISREG((directory / CARGO_INFO).stat().st_mode)
    except FileNotFoundError, NotADirectoryError:
        return False


def classify(
    path: Path,
    entries: set[str] | None = None,
    *,
    marked: bool = False,
    files: cabc.Collection[str] = (),
) -> str | None:
    """Classify a candidate directory as build output or as an omission.

    A cache marker makes a directory disposable, not Cargo output. The source
    markers are therefore refused first: a checkout that happens to carry
    ``CACHEDIR.TAG`` is still a checkout, and accepting it on the marker alone
    would hand it to ``shutil.rmtree``. An unmarked candidate must also hold
    ``.rustc_info.json`` as a regular file, so a directory merely named like
    the metadata cannot supply evidence.

    Parameters
    ----------
    path : pathlib.Path
        Directory that was named ``target`` or that holds
        ``.rustc_info.json``.
    entries : set[str] | None, default=None
        Names of the directory's direct children when the caller has already
        read them. Re-reading a large directory costs more than passing what
        the walk already returned.
    marked : bool, default=False
        Whether the caller found the cache marker directly inside ``path``.
    files : collections.abc.Collection[str], default=()
        Those of ``entries`` the caller's listing showed not to be directories.
        None of them can be a profile, so none is asked about as one: a file
        lost meanwhile is then not mistaken for a lost directory.

    Returns
    -------
    str | None
        ``None`` when the directory is Cargo build output, otherwise one of the
        omission tokens.

    Raises
    ------
    OSError
        If the directory cannot be read.
    """  # ruff: ignore[extraneous-docstring-exception] - _names raises it.
    if stat.S_ISLNK(path.lstat().st_mode):
        return OMIT_SYMLINK
    if entries is None:
        entries = _names(path)
    if not SOURCE_MARKERS.isdisjoint(entries):
        return OMIT_SOURCE
    if marked:
        return None
    return _unmarked_reason(path, entries, files)


def _unmarked_reason(
    path: Path, entries: set[str], files: cabc.Collection[str]
) -> str | None:
    """Classify a candidate that carries no cache marker.

    An unmarked candidate must hold ``.rustc_info.json`` as a regular file and
    a Cargo profile, so a directory merely named like the metadata cannot
    supply evidence. An unreadable metadata entry is an inspection failure, so
    its ``OSError`` propagates rather than accepting the candidate.

    Returns
    -------
    str | None
        ``None`` when the directory is Cargo build output, otherwise the
        omission token that declines it.
    """
    if CARGO_INFO not in entries:
        return OMIT_UNMARKED
    try:
        info_mode = (path / CARGO_INFO).stat().st_mode
    except FileNotFoundError, NotADirectoryError:
        return OMIT_UNMARKED
    if not stat.S_ISREG(info_mode):
        return OMIT_UNMARKED
    if has_profile_evidence(path, entries.difference(files)):
        return None
    return OMIT_LOOKALIKE
