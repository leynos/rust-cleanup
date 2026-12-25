"""Name the paths whose locks cover an unleased workload.

An invocation the launcher can resolve is covered by every lease unit it would
have held. One it cannot resolve, as with an undecidable ``--config``, is still
covered for every directory that the environment, configuration files,
workspace and ``--target-dir``/``--build-dir`` name. A directory that only
such a ``--config`` or an alias redirects cannot be named, and is not covered.
"""

import contextlib
import errno
import typing as typ
from pathlib import Path

from rust_cleanup.cargo_dirs import build_lease_units
from rust_cleanup.cargo_settings import (
    BUILD_DIR_ENVS,
    BUILD_DIR_OPTION,
    MANIFEST_PATH_OPTION,
    TARGET_DIR_ENVS,
    TARGET_DIR_OPTION,
    option_values,
)
from rust_cleanup.cargo_wrapper import parse_invocation
from rust_cleanup.errors import CleanupError
from rust_cleanup.lease_identity import canonical_path, lease_units, reclaim_unit

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# Resolution failures that describe the paths themselves, not this process.
_PATH_ERRNOS = frozenset({
    errno.ENOENT,
    errno.ENOTDIR,
    errno.EISDIR,
    errno.ELOOP,
    errno.EACCES,
    errno.EPERM,
})


class UnsafeStartError(Exception):
    """A lock a cleaner may hold could not be taken, so nothing may start."""


class Workload(typ.NamedTuple):
    """What decides the directories a workload would write.

    Attributes
    ----------
    command : collections.abc.Sequence[str]
        Workload command words.
    environment : collections.abc.Mapping[str, str]
        Environment the workload will run with.
    cwd : pathlib.Path
        Directory the launcher resolved from, used if the current one is gone.
    """

    command: cabc.Sequence[str]
    environment: cabc.Mapping[str, str]
    cwd: Path


def lock_targets(workload: Workload) -> tuple[Path, ...]:
    """Return the paths whose locks cover the workload.

    When the invocation cannot be resolved, as with an alias,
    every directory that the environment, configuration files, workspace and
    ``--target-dir``/``--build-dir`` name is still returned. A directory that
    only an alias or an unreadable ``--config`` redirects cannot be named.

    Parameters
    ----------
    workload : Workload
        Workload to resolve.

    Returns
    -------
    tuple[pathlib.Path, ...]
        Distinct paths in acquisition order; empty when none can be named.

    Examples
    --------
    >>> lock_targets(Workload(["make"], {"CARGO_TARGET_DIR": "/x/y"}, Path("/")))[-1]
    PosixPath('/x/y')
    """
    cwd = workload.cwd
    with contextlib.suppress(OSError):
        cwd = Path.cwd()
    try:
        return _paths(build_lease_units(cwd, workload.command, workload.environment))
    except CleanupError as error:
        _refuse_host_failure(error)
        return _nameable(workload, cwd)


def _nameable(workload: Workload, cwd: Path) -> tuple[Path, ...]:
    """Return the paths still nameable for an unresolvable invocation.

    Returns
    -------
    tuple[pathlib.Path, ...]
        The paths, possibly none.
    """
    words = list(workload.command)
    environment = workload.environment
    with contextlib.suppress(CleanupError):
        invocation = parse_invocation(words, environment)
        environment = invocation.environment
        cwd /= invocation.chdir or "."
    plain = ["cargo"] + [
        f"{option}={value}"
        for option in (MANIFEST_PATH_OPTION, TARGET_DIR_OPTION, BUILD_DIR_OPTION)
        for value in option_values(words, option)
    ]
    try:
        return _paths(build_lease_units(cwd, plain, environment))
    except CleanupError as error:
        _refuse_host_failure(error)
    named = [
        environment[variable]
        for variable in (*TARGET_DIR_ENVS, *BUILD_DIR_ENVS)
        if variable in environment
    ]
    named += option_values(words, TARGET_DIR_OPTION)
    named += option_values(words, BUILD_DIR_OPTION)
    directories: list[Path] = []
    for value in named:
        with contextlib.suppress(CleanupError):
            directories.append(canonical_path(cwd / value))
    return _paths(lease_units(directories))


def _paths(units: cabc.Iterable[Path]) -> tuple[Path, ...]:
    """Return each unit's own path and its managed unit, without repeats.

    Returns
    -------
    tuple[pathlib.Path, ...]
        Distinct paths in order.
    """
    return tuple(
        dict.fromkeys(
            path
            for unit in units
            for path in (reclaim_unit(unit), canonical_path(unit))
        )
    )


def _refuse_host_failure(error: CleanupError) -> None:
    """Refuse when resolution failed for a reason that is not about the paths.

    Raises
    ------
    UnsafeStartError
        If an operating-system failure such as descriptor exhaustion caused it.
    """
    cause = error.__cause__
    if isinstance(cause, OSError) and cause.errno not in _PATH_ERRNOS:
        msg = f"cannot resolve the output directories: {cause.strerror}"
        raise UnsafeStartError(msg) from error
