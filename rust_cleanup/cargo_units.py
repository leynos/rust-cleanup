"""Read one Cargo profile's evidence, in either build layout.

The earlier layout keeps a profile's records in ``.fingerprint``, ``deps`` and
``incremental``. The per-unit layout keeps each unit's fingerprint and output
under ``build/<package>/<hash>``. The names prove nothing, so evidence is read
by content, and a per-unit ``build`` holding anything Cargo would not put there
declines the candidate.

Nothing below a unit's, or an earlier-layout directory's, contents is read
this way: a ``build`` found there is whatever a build script made.

``build`` is judged only once it holds at least one ``<package>/<hash>``
directory, so a tree in the earlier layout, whose ``build`` entries are named
``<package>-<hash>``, is read as before. Beside a unit, such an entry may hold
only what that layout puts there. The contents of a unit's ``out`` and
``run`` are whatever rustc and a build script wrote, and are not judged.
"""

import contextlib
import dataclasses
import re
import stat
import typing as typ

from rust_cleanup import cargo_artefacts
from rust_cleanup.bounded_reads import scan_entries
from rust_cleanup.holding import is_holding

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.bounded_reads import Entry
    from rust_cleanup.read_notices import TargetNotices

# Containers the earlier layout writes directly inside a profile.
PROFILE_CONTAINERS = frozenset({".fingerprint", "deps", "incremental"})
# The per-unit layout's container, and what one of its unit directories holds.
UNIT_CONTAINER = "build"
UNIT_ENTRIES = frozenset({"fingerprint", "out", "run"})
_UNIT = re.compile(r"[0-9a-f]{16}")
# ``build/<package>-<hash>`` is the earlier layout's directory.
_EARLIER = re.compile(r".+-[0-9a-f]{16}")
# What Cargo puts in one, by its sources. A build script's run leaves ``out``
# (compilation_files.rs, ``build_script_out_dir``), three records
# (custom_build.rs, ``BuildScriptRunFiles``) and a timestamp (custom_build.rs,
# ``set_invocation_time``).
_RUN_DIRECTORY = "out"
_RUN_FILES = frozenset({"output", "root-output", "stderr", "invoked.timestamp"})
# Its compilation leaves files named from the target (compilation_files.rs,
# ``build_script_dir``): ``build-script-<stem>``, where the stem is the script
# file's, or ``metabuild-<package>`` (workspace/parser/targets.rs), and the same
# with underscores for rustc's files. macOS debug symbols are a directory.
_SCRIPT = re.compile(r"(?:build-script-|build_script_|metabuild[-_]).+")
# At or below one build's own files, in either layout.
_CONTENTS = re.compile(
    r"(?:\A|/)build/(?:[^/]+-[0-9a-f]{16}|[^/]+/[0-9a-f]{16})(?:/|\Z)"
)


@dataclasses.dataclass(frozen=True, slots=True)
class ProfileEvidence:
    """What one profile position supplies to the fallback.

    Attributes
    ----------
    families : frozenset[str]
        Artefact families validated by content.
    unrecognized : bool
        Whether a per-unit ``build`` holds an entry Cargo would not put there.
    """

    families: frozenset[str] = frozenset()
    unrecognized: bool = False


@dataclasses.dataclass(slots=True)
class _Listing:
    """Lists directories within a shared entry budget.

    Attributes
    ----------
    budget : int
        Entries that may still be read.
    """

    budget: int

    def entries(self, directory: Path) -> list[Entry]:
        """Return the entries of ``directory``, leaving out holding directories.

        Returns
        -------
        list[Entry]
            The other direct children.

        Raises
        ------
        OSError
            If the directory cannot be listed, or holds more than the budget
            allows, so part of it was never seen.
        """
        found = scan_entries(directory, limit=self.budget + 1)
        if len(found) > self.budget:
            msg = "the entry budget is exhausted"
            raise OSError(msg)
        self.budget -= len(found)
        return [entry for entry in found if not is_holding(directory / entry.name)]


def _is_earlier_entry(directory: Path, entry: Entry) -> bool:
    """Return whether the earlier layout puts ``entry`` in its directories.

    Returns
    -------
    bool
        ``True`` for a build script's run files and compiled files, which are
        regular files, and for its ``out`` and debug symbol directories.

    Examples
    --------
    >>> from pathlib import Path
    >>> from rust_cleanup.bounded_reads import Entry
    >>> _is_earlier_entry(Path("/nonexistent"), Entry("out", True, False))
    True
    >>> _is_earlier_entry(Path("/nonexistent"), Entry("notes", True, False))
    False
    """
    if entry.name == _RUN_DIRECTORY:
        return entry.is_dir
    script = _SCRIPT.fullmatch(entry.name) is not None
    if entry.is_dir:
        return script and entry.name.endswith(".dSYM")
    if not script and entry.name not in _RUN_FILES:
        return False
    # ``is_dir`` does not tell a file from a FIFO or a socket.
    return stat.S_ISREG((directory / entry.name).lstat().st_mode)


def _units(build: Path, listing: _Listing) -> tuple[list[Path], bool]:
    """Find the unit directories of a ``build``, and any entry out of place.

    A directory holding a ``<hash>`` directory is a package's, whatever it is
    called: a package name may itself end like an earlier-layout directory. One
    that holds none and is named like an earlier-layout directory may hold only
    what that layout puts there. An empty one is a package's whose units were
    removed: a cleanup that takes units leaves their shared directory.

    Returns
    -------
    tuple[list[pathlib.Path], bool]
        The unit directories, and whether anything sits where neither layout
        would put it.

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> root = tempfile.TemporaryDirectory()
    >>> build = Path(root.name)
    >>> (build / "demo" / "0123456789abcdef").mkdir(parents=True)
    >>> units, stray = _units(build, _Listing(10))
    >>> [unit.name for unit in units], stray
    (['0123456789abcdef'], False)
    >>> (build / "notes.txt").touch()
    >>> _units(build, _Listing(10))[1]
    True
    >>> root.cleanup()
    """
    units: list[Path] = []
    stray = False
    for package in listing.entries(build):
        if not package.is_dir:
            stray = True
            continue
        children = listing.entries(build / package.name)
        found = [
            build / package.name / child.name
            for child in children
            if child.is_dir and _UNIT.fullmatch(child.name)
        ]
        if found or not _EARLIER.fullmatch(package.name):
            stray = stray or len(found) != len(children)
            units.extend(found)
        else:
            directory = build / package.name
            stray = stray or not all(
                _is_earlier_entry(directory, child) for child in children
            )
    return units, stray


def _is_unit_shaped(unit: Path, listing: _Listing) -> bool:
    """Return whether a unit directory holds only Cargo's three directories.

    Returns
    -------
    bool
        ``True`` for an empty one too.

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> root = tempfile.TemporaryDirectory()
    >>> unit = Path(root.name)
    >>> (unit / "out").mkdir()
    >>> _is_unit_shaped(unit, _Listing(10))
    True
    >>> (unit / "notes").mkdir()
    >>> _is_unit_shaped(unit, _Listing(10))
    False
    >>> root.cleanup()
    """
    return all(
        entry.is_dir and entry.name in UNIT_ENTRIES for entry in listing.entries(unit)
    )


def _unit_families(unit: Path, listing: _Listing, notices: TargetNotices) -> set[str]:
    """Return the families one unit's fingerprint and output validate.

    Returns
    -------
    set[str]
        The families found, possibly none.

    Examples
    --------
    >>> from pathlib import Path
    >>> from rust_cleanup.read_notices import DISCARD
    >>> _unit_families(Path("/nonexistent"), _Listing(10), DISCARD)
    set()
    """
    # The readers below list these in full, so the budget is drawn first.
    for name in ("fingerprint", "out"):
        with contextlib.suppress(FileNotFoundError):
            listing.entries(unit / name)
    found: set[str] = set()
    if cargo_artefacts.holds_fingerprint_record(unit / "fingerprint", notices=notices):
        found.add(cargo_artefacts.FAMILY_FINGERPRINT)
    if cargo_artefacts.holds_rustc_output(unit / "out"):
        found.add(cargo_artefacts.FAMILY_RUSTC_OUTPUT)
    return found


def _per_unit(
    build: Path, listing: _Listing, notices: TargetNotices | None
) -> ProfileEvidence:
    """Judge a ``build`` directory as the per-unit layout's container.

    Returns
    -------
    ProfileEvidence
        Nothing when it holds no unit directory.

    Examples
    --------
    >>> from pathlib import Path
    >>> _per_unit(Path("/nonexistent/build"), _Listing(10), None).unrecognized
    False
    """
    try:
        is_directory = stat.S_ISDIR(build.lstat().st_mode)
    except FileNotFoundError:
        is_directory = False
    if not is_directory:
        return ProfileEvidence()
    units, stray = _units(build, listing)
    if not units:
        return ProfileEvidence()
    if stray or not all(_is_unit_shaped(unit, listing) for unit in units):
        return ProfileEvidence(unrecognized=True)
    if notices is None:
        return ProfileEvidence()
    found: set[str] = set()
    for unit in units:
        found |= _unit_families(unit, listing, notices)
    return ProfileEvidence(frozenset(found))


def judged_names(parts: tuple[str, ...], names: set[str]) -> set[str]:
    """Leave out ``build`` for a directory inside a build directory's contents.

    Parameters
    ----------
    parts : tuple[str, ...]
        The directory's path below the candidate.
    names : set[str]
        Names of its direct children.

    Returns
    -------
    set[str]
        ``names``, without ``build`` when the directory lies at or below
        ``build/<package>/<hash>`` or ``build/<package>-<hash>``.

    Examples
    --------
    >>> judged_names(("debug", "build", "a-0123456789abcdef"), {"build"})
    set()
    >>> judged_names(("llvm-cov-target", "debug"), {"build"})
    {'build'}
    """
    if _CONTENTS.search("/".join(parts)):
        return names - {UNIT_CONTAINER}
    return names


def profile_evidence(
    directory: Path,
    names: set[str],
    *,
    budget: int,
    notices: TargetNotices | None,
) -> ProfileEvidence:
    """Read what ``directory`` supplies if it is a profile of either layout.

    Parameters
    ----------
    directory : pathlib.Path
        Directory in any position below a candidate.
    names : set[str]
        Names of its direct children.
    budget : int
        Entries that reading its per-unit ``build`` may list.
    notices : TargetNotices | None
        As for :func:`~rust_cleanup.cargo_artefacts.profile_families`, or
        ``None`` to judge the shape only and read no evidence file.

    Returns
    -------
    ProfileEvidence
        The validated families, and whether its per-unit ``build`` holds
        something unrecognized.

    Raises
    ------
    OSError
        If a directory that could supply evidence cannot be listed, or the
        budget runs out.

    Examples
    --------
    >>> from pathlib import Path
    >>> debug = Path("/nonexistent/debug")
    >>> profile_evidence(debug, set(), budget=1, notices=None).families
    frozenset()
    """  # ruff: ignore[extraneous-docstring-exception] - the reads raise it.
    units = (
        _per_unit(directory / UNIT_CONTAINER, _Listing(budget), notices)
        if UNIT_CONTAINER in names
        else ProfileEvidence()
    )
    if notices is None or PROFILE_CONTAINERS.isdisjoint(names):
        return units
    read = cargo_artefacts.profile_families(directory, notices=notices)
    families = read | units.families
    return dataclasses.replace(units, families=families)
