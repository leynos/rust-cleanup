"""Say where Cargo's two build layouts put things below a profile's ``build``.

This module judges names and kinds only and opens no evidence file. The one file
it may open is the marker of a directory that a stopped removal left behind.
:mod:`rust_cleanup.unit_evidence` reads what the units it finds contain.

The per-unit layout keeps each unit's files under ``build/<package>/<hash>``.
``build`` is judged only once it holds at least one such directory, so a tree
in the earlier layout, whose ``build`` entries are named ``<package>-<hash>``,
is read as before. Beside a unit, such an entry may hold only what that layout
puts there. The contents of a unit's ``out`` and ``run`` are whatever rustc and
a build script wrote, and are not judged, and a ``build`` found there is not
Cargo's.
"""

import dataclasses
import re
import stat
import typing as typ

from rust_cleanup.bounded_reads import scan_entries
from rust_cleanup.holding import is_holding

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.bounded_reads import Entry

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
class UnitShape:
    """What a profile's ``build`` looks like by names and kinds.

    Attributes
    ----------
    units : tuple[pathlib.Path, ...]
        Its unit directories, when everything in it is where Cargo puts it.
    unrecognized : bool
        Whether it holds units and also an entry Cargo would not put there.
    """

    units: tuple[Path, ...] = ()
    unrecognized: bool = False


@dataclasses.dataclass(slots=True)
class Listing:
    """Lists directories within one entry budget, shared by all who hold it.

    Attributes
    ----------
    budget : int
        Entries that may still be read. Only :meth:`draw` changes it.
    """

    budget: int

    def draw(self, directory: Path) -> tuple[Entry, ...]:
        """List ``directory`` and take its entries off the budget.

        Parameters
        ----------
        directory : pathlib.Path
            Directory to list. Nothing in it is opened.

        Returns
        -------
        tuple[Entry, ...]
            Every direct child.

        Raises
        ------
        OSError
            If the directory cannot be listed, or holds more than the budget
            allows, so part of it was never seen.

        Examples
        --------
        >>> import tempfile
        >>> from pathlib import Path
        >>> root = tempfile.TemporaryDirectory()
        >>> (Path(root.name) / "out").mkdir()
        >>> listing = Listing(budget=3)
        >>> [entry.name for entry in listing.draw(Path(root.name))]
        ['out']
        >>> listing.budget
        2
        >>> root.cleanup()
        """
        found = scan_entries(directory, limit=self.budget + 1)
        if len(found) > self.budget:
            msg = "the entry budget is exhausted"
            raise OSError(msg)
        self.budget -= len(found)
        return found


def _children(directory: Path, listing: Listing) -> list[Entry]:
    """Draw the entries of ``directory``, leaving out holding directories.

    Returns
    -------
    list[Entry]
        The direct children that no stopped removal left.

    Raises
    ------
    OSError
        If :meth:`Listing.draw` cannot list it, or an entry with the holding
        prefix, or its marker, cannot be read.

    Examples
    --------
    >>> import tempfile
    >>> from pathlib import Path
    >>> root = tempfile.TemporaryDirectory()
    >>> (Path(root.name) / "out").mkdir()
    >>> [entry.name for entry in _children(Path(root.name), Listing(3))]
    ['out']
    >>> root.cleanup()
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise it.
    return [
        entry
        for entry in listing.draw(directory)
        if not is_holding(directory / entry.name)
    ]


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


def _units(build: Path, listing: Listing) -> tuple[list[Path], bool]:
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
    >>> units, stray = _units(build, Listing(10))
    >>> [unit.name for unit in units], stray
    (['0123456789abcdef'], False)
    >>> (build / "notes.txt").touch()
    >>> _units(build, Listing(10))[1]
    True
    >>> root.cleanup()
    """
    units: list[Path] = []
    stray = False
    for package in _children(build, listing):
        if not package.is_dir:
            stray = True
            continue
        children = _children(build / package.name, listing)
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


def _is_unit_shaped(unit: Path, listing: Listing) -> bool:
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
    >>> _is_unit_shaped(unit, Listing(10))
    True
    >>> (unit / "notes").mkdir()
    >>> _is_unit_shaped(unit, Listing(10))
    False
    >>> root.cleanup()
    """
    return all(
        entry.is_dir and entry.name in UNIT_ENTRIES
        for entry in _children(unit, listing)
    )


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


def profile_shape(directory: Path, names: set[str], listing: Listing) -> UnitShape:
    """Judge a profile's ``build`` by names and kinds, reading no evidence file.

    Recognizing a holding directory may still read that directory's marker.

    Parameters
    ----------
    directory : pathlib.Path
        Directory in any position below a candidate.
    names : set[str]
        Names of its direct children.
    listing : Listing
        Lists directories, drawing on the budget of the whole walk.

    Returns
    -------
    UnitShape
        Empty when there is no ``build`` or it holds no unit directory.

    Raises
    ------
    OSError
        If a directory cannot be listed, the budget runs out, or a holding
        directory's marker cannot be read.

    Examples
    --------
    >>> from pathlib import Path
    >>> profile_shape(Path("/nonexistent/debug"), {"build"}, Listing(1)).units
    ()
    """  # ruff: ignore[extraneous-docstring-exception] - the listings raise it.
    build = directory / UNIT_CONTAINER
    if UNIT_CONTAINER not in names:
        return UnitShape()
    try:
        is_directory = stat.S_ISDIR(build.lstat().st_mode)
    except FileNotFoundError:
        is_directory = False
    units, stray = _units(build, listing) if is_directory else ([], False)
    if not units:
        return UnitShape()
    if stray or not all(_is_unit_shaped(unit, listing) for unit in units):
        return UnitShape(unrecognized=True)
    return UnitShape(tuple(units))
