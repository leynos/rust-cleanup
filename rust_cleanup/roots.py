"""Selection of the scan roots a sweep walks.

The sweep deletes only inside the directories chosen here, so this module
makes the whole boundary explicit. It applies the documented precedence,
canonicalizes every root, and reports the roots it could not use instead of
silently narrowing the scan. The expression language the configuration file
uses lives in :mod:`rust_cleanup.scan_root_expressions`.
"""

import dataclasses
import stat
import typing as typ
from pathlib import Path

from rust_cleanup.root_coverage import Origin, SkipReason, split_unsafe_defaults
from rust_cleanup.scan_root_expressions import builtin_scan_roots

if typ.TYPE_CHECKING:
    import collections.abc as cabc


class ScanRootError(ValueError):
    """Raised when an explicitly requested scan root cannot be used."""

    def __init__(
        self, message: str, *, reason: SkipReason = SkipReason.UNREADABLE
    ) -> None:
        """Keep absence distinct from other errors without parsing path text."""
        super().__init__(message)
        self.reason = reason


@dataclasses.dataclass(frozen=True, slots=True)
class SkippedRoot:
    """One configured root that will not be scanned, and why.

    Attributes
    ----------
    path : pathlib.Path
        The root as it was resolved when it was rejected.
    reason : SkipReason
        One of ``missing``, ``not-directory``, ``duplicate``, ``nested``, or
        ``unreadable`` or ``unsafe-default``.
    builtin : bool
        Whether the root came from the built-in defaults rather than from the
        operator. A missing built-in is an absence the host simply has, so a
        timed run may withhold it; every other skip is news on every run.
    """

    path: Path
    reason: SkipReason
    builtin: bool = False

    @property
    def is_absent_default(self) -> bool:
        """Report whether this skip is a default directory the host lacks.

        Returns
        -------
        bool
            Whether the root is a built-in default that does not exist here.
        """
        return self.builtin and self.reason == SkipReason.MISSING


@dataclasses.dataclass(frozen=True, slots=True)
class RootSelection:
    """The roots one sweep will scan and the ones it declined.

    Attributes
    ----------
    roots : tuple[pathlib.Path, ...]
        Ordered, canonical, duplicate-free roots with no root nested in
        another.
    skipped : tuple[SkippedRoot, ...]
        Configured or built-in roots that were not scanned, with fixed reason
        tokens.
    inspection_failed : bool
        Whether any root's status could not be read. A caller must treat that
        as an incomplete scan rather than as a narrower one.
    origin : Origin
        Which source supplied the requested paths.
    """

    roots: tuple[Path, ...]
    skipped: tuple[SkippedRoot, ...]
    inspection_failed: bool = False
    origin: Origin = Origin.BUILTIN


def _resolve(path: Path) -> Path:
    """Return the canonical form of one root without requiring it to exist.

    Returns
    -------
    pathlib.Path
        The canonical root path.

    Raises
    ------
    RuntimeError
        If the path contains a symbolic link loop. CPython raises this instead
        of returning a path, so callers treat it as an uninspectable root.
    """  # ruff: ignore[extraneous-docstring-exception] - resolve raises it.
    return path.resolve(strict=False)


def _unusable_reason(path: Path) -> SkipReason | None:
    """Return the fixed reason a root cannot be scanned, or ``None``.

    A directory reached through a symbolic link is usable, matching the
    command line's historic behaviour. A path below a regular file is treated as
    absent, since it cannot exist as a directory. A status read that fails for
    any other reason is left to the caller, which reports it as an inspection
    failure rather than as a narrower scan.

    Returns
    -------
    SkipReason | None
        A fixed reason token, or ``None`` for a usable directory.
    """
    try:
        status = path.stat()
    except FileNotFoundError, NotADirectoryError:
        # A root below a regular file is as absent as a root that was never
        # created, and skipping it is what keeps the other roots scanable.
        return SkipReason.MISSING
    return None if stat.S_ISDIR(status.st_mode) else SkipReason.NOT_DIRECTORY


def _classify(
    candidates: cabc.Iterable[Path], *, builtin: bool = False
) -> tuple[list[Path], list[SkippedRoot], bool]:
    """Resolve roots in order, reporting unusable declarations.

    Parameters
    ----------
    candidates : collections.abc.Iterable[pathlib.Path]
        Root paths to resolve, in declaration order.
    builtin : bool, default=False
        Whether these are the built-in defaults, recorded on each skip so the
        command line can tell a host's absent default from an operator's.

    Returns
    -------
    tuple[list[Path], list[SkippedRoot], bool]
        Usable roots in declaration order, skipped roots with reasons, and
        whether any status read failed.
    """
    usable: list[Path] = []
    skipped: list[SkippedRoot] = []
    inspection_failed = False

    def _skip(path: Path, reason: SkipReason) -> None:
        """Record one declined root with its provenance."""
        skipped.append(SkippedRoot(path, reason, builtin=builtin))

    for candidate in candidates:
        try:
            resolved = _resolve(candidate)
        except OSError, RuntimeError:
            # A symlink loop has no canonical form, so the candidate is
            # reported as written rather than as a path that cannot exist.
            inspection_failed = True
            _skip(candidate, SkipReason.UNREADABLE)
            continue
        if resolved in usable:
            # Retain repetitions until every unsafe alias has been excluded.
            usable.append(resolved)
            continue
        try:
            reason = _unusable_reason(resolved)
        except OSError:
            inspection_failed = True
            _skip(resolved, SkipReason.UNREADABLE)
            continue
        if reason is not None:
            _skip(resolved, reason)
            continue
        usable.append(resolved)
    return usable, skipped, inspection_failed


def _explicit_root(candidate: Path) -> Path:
    """Return one explicit root, or raise the command line's path error.

    Returns
    -------
    pathlib.Path
        The canonical root the candidate names.

    Raises
    ------
    ScanRootError
        If the candidate cannot be inspected, does not exist, or is not a
        directory.
    """
    try:
        path = _resolve(candidate)
        # Path predicates suppress inspection errors on Python 3.14.
        reason = _unusable_reason(path)
    except (OSError, RuntimeError) as error:
        msg = f"Path cannot be inspected: {candidate}"
        raise ScanRootError(msg) from error
    if reason == SkipReason.MISSING:
        msg = f"Path does not exist: {path}"
        raise ScanRootError(msg, reason=reason)
    if reason == SkipReason.NOT_DIRECTORY:
        msg = f"Path is not a directory: {path}"
        raise ScanRootError(msg, reason=reason)
    return path


def _validate_explicit(explicit: cabc.Iterable[Path]) -> list[Path]:
    """Resolve explicit roots, raising the command line's path errors.

    Returns
    -------
    list[Path]
        The usable explicit roots in declaration order.

    Raises
    ------
    ScanRootError
        If an explicit root cannot be inspected, does not exist, or is not a
        directory. Inspection fails for a symlink loop and for a path below a
        directory the process may not read, both of which raise rather than
        report a missing path.
    """  # ruff: ignore[extraneous-docstring-exception] - _explicit_root raises it.
    return [_explicit_root(candidate) for candidate in explicit]


def validate_explicit_roots(explicit: cabc.Sequence[Path]) -> tuple[Path, ...]:
    """Validate command-line roots, raising the historic path errors.

    The command line validates its positional roots before it reads
    configuration or takes the advisory lock, so an unusable argument fails
    the invocation without contending for the lock.

    Parameters
    ----------
    explicit : collections.abc.Sequence[pathlib.Path]
        Roots named on the command line.

    Returns
    -------
    tuple[pathlib.Path, ...]
        The canonical explicit roots, in declaration order.

    Raises
    ------
    ScanRootError
        If an explicit root does not exist or is not a directory.

    Examples
    --------
    >>> validate_explicit_roots(())
    ()
    """  # ruff: ignore[extraneous-docstring-exception] - _validate_explicit raises it.
    return tuple(_validate_explicit(explicit))


def _outermost(roots: cabc.Sequence[Path]) -> list[Path]:
    """Drop descendants from a sequence of distinct canonical roots.

    Compare in both directions so a later ancestor still wins.

    Returns
    -------
    list[Path]
        The outermost roots, in the order they were first declared.
    """
    return [
        root
        for root in roots
        if not any(other != root and root.is_relative_to(other) for other in roots)
    ]


def _resolve_home(home: Path) -> Path:
    """Resolve the home directory, for example through a linked ``/home``.

    Returns
    -------
    Path
        Its canonical name.
    """
    return home.resolve(strict=True)


def _candidate_roots(
    explicit: cabc.Sequence[Path],
    configured: cabc.Sequence[Path] | None,
    home: Path | cabc.Callable[[], Path],
    inspect_home: cabc.Callable[[Path], Path],
) -> tuple[list[Path], list[SkippedRoot], bool, bool]:
    """Apply the precedence rule and report the roots and their provenance.

    Returns
    -------
    tuple[list[Path], list[SkippedRoot], bool, bool]
        Usable roots, skipped roots, whether a status read failed, and whether
        the roots came from the built-in defaults.
    """
    if explicit:
        return _validate_explicit(explicit), [], False, False
    if configured is not None:
        return (*_classify(configured), False)
    resolved = home if isinstance(home, Path) else home()
    usable, skipped, failed = _classify(builtin_scan_roots(resolved), builtin=True)
    try:
        canonical_home = inspect_home(resolved) if usable else resolved
    except OSError, RuntimeError:
        skipped.extend(
            SkippedRoot(root, SkipReason.UNREADABLE, builtin=True) for root in usable
        )
        return [], skipped, True, True
    safe, swallowing = split_unsafe_defaults(canonical_home, usable)
    skipped.extend(
        SkippedRoot(root, SkipReason.UNSAFE_DEFAULT, builtin=True)
        for root in swallowing
    )
    return safe, skipped, failed, True


def select_scan_roots(
    *,
    explicit: cabc.Sequence[Path],
    configured: cabc.Sequence[Path] | None,
    home: Path | cabc.Callable[[], Path],
    inspect_home: cabc.Callable[[Path], Path] = _resolve_home,
) -> RootSelection:
    """Choose the roots one sweep scans, applying documented precedence.

    Explicit roots replace everything. A configured sequence, including an
    empty one, replaces the built-ins. When neither is present the built-in
    project locations are used. Configured and built-in roots that are
    missing or not directories are reported and skipped, so one unavailable
    root never suppresses the rest. Explicit roots instead raise, because the
    caller named them directly.

    Parameters
    ----------
    explicit : collections.abc.Sequence[pathlib.Path]
        Roots named on the command line.
    configured : collections.abc.Sequence[pathlib.Path] | None
        Roots from the configuration file, or ``None`` when the file named
        none.
    home : pathlib.Path or Callable[[], pathlib.Path]
        Home directory or lazy resolver for the built-in expressions.
        Exceptions raised by the supplied resolver propagate to its caller.
    inspect_home : Callable[[pathlib.Path], pathlib.Path], optional
        Canonicalizes the home directory for the built-in safety check.

    Returns
    -------
    RootSelection
        The accepted roots and the reported exclusions. If the home boundary
        cannot be inspected, all usable defaults are withheld and
        ``inspection_failed`` is true.

    Raises
    ------
    ScanRootError
        If an explicit root does not exist or is not a directory.

    Examples
    --------
    >>> selection = select_scan_roots(
    ...     explicit=(), configured=(), home=Path("/home/dev")
    ... )
    >>> selection.roots, selection.skipped
    ((), ())
    """  # ruff: ignore[extraneous-docstring-exception] - _validate_explicit raises it.
    usable, skipped, inspection_failed, builtin = _candidate_roots(
        explicit, configured, home, inspect_home
    )
    seen: dict[Path, None] = {}
    for path in usable:
        if path in seen:
            skipped.append(SkippedRoot(path, SkipReason.DUPLICATE, builtin=builtin))
        seen[path] = None
    usable = list(seen)
    kept = _outermost(usable)
    kept_set = set(kept)
    skipped.extend(
        SkippedRoot(root, SkipReason.NESTED, builtin=builtin)
        for root in usable
        if root not in kept_set
    )
    origin = Origin.BUILTIN if builtin else Origin.CONFIG
    return RootSelection(
        roots=tuple(kept),
        skipped=tuple(skipped),
        inspection_failed=inspection_failed,
        origin=Origin.CLI if explicit else origin,
    )
