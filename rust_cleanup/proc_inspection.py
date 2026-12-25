"""Inspection of live build processes below a ``/proc``-shaped root.

The detector needs three answers about a running process: whether it is a build,
where that build is working, and which build outputs it named. This module reads
all three from the process entries alone, leaving the detector to hold the
snapshot and make the decision.

A process that exits while it is being inspected is a race rather than a fault,
so it is reported as absent. A process that still exists but cannot be read
leaves the question unanswered, and :class:`ProcInspectionError` carries that
difference to the caller, which must protect conservatively rather than guess.
The one exception is a process caught inside ``execve``, which clears the
argument and environment areas together: it has no output to name, and its
working directory still protects the build it is becoming.

Output directories are read from both of Cargo's naming mechanisms, because a
build the snapshot sees is not necessarily a build whose command line names its
output. Cargo accepts either environment spelling of its configured output, and
both ``CARGO_TARGET_DIR`` and ``CARGO_BUILD_TARGET_DIR`` are read alongside
``--target-dir``. Every value is resolved against the process's working
directory when relative, exactly as Cargo resolves them.
"""

import typing as typ
from pathlib import Path

from rust_cleanup.cargo_settings import option_values
from rust_cleanup.errors import CleanupError
from rust_cleanup.exit_retry import Sign, memory_sign
from rust_cleanup.path_containment import any_overlaps, any_within
from rust_cleanup.path_resolution import resolve_argument
from rust_cleanup.proc_exit import Liveness, judge_process

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# Cargo documents both spellings as the environment form of ``build.target-dir``.
# A process may set either or both, so every one that is set names an output.
TARGET_DIR_ENVS = ("CARGO_TARGET_DIR", "CARGO_BUILD_TARGET_DIR")
TARGET_DIR_OPTION = "--target-dir"

# Arguments after these markers belong to a program the build runs, not to
# Cargo, so a path that looks like a Cargo option there names no output.
_ARGUMENT_SEPARATORS = frozenset({"--"})

_BUILD_COMMANDS = frozenset({
    "cargo",
    "rustc",
    "rustdoc",
    "rust-lld",
    "ld",
    "lld",
    "gold",
    "mold",
    "cc",
    "c++",
    "clang",
    "clang++",
    "gcc",
    "g++",
    "kani",
    "verus",
})
_BUILD_PREFIXES = ("cargo-", "rustc-", "rustdoc-", "kani-", "verus-", "ld.")

# ``Path.resolve`` reports a symlink loop as ``RuntimeError`` on CPython 3.12 and
# an unreadable filesystem as ``OSError``. Both leave a process uninspectable,
# and both must become conservative uncertainty rather than an escaping
# exception.
_RESOLUTION_FAILURES = (OSError, RuntimeError)


class ProcInspectionError(CleanupError):
    """Raised when a live process cannot be inspected safely."""


class ProcessLocation(typ.NamedTuple):
    """The file-system locations one build process is known to hold.

    Attributes
    ----------
    cwd : pathlib.Path
        Working directory the process holds.
    command_paths : tuple[pathlib.Path, ...]
        Absolute command-line arguments, resolved to canonical paths.
    named_outputs : tuple[pathlib.Path, ...]
        Output directories named by ``CARGO_TARGET_DIR``,
        ``CARGO_BUILD_TARGET_DIR``, or ``--target-dir``, resolved against
        ``cwd`` the way Cargo resolves them.
    """

    cwd: Path
    command_paths: tuple[Path, ...]
    named_outputs: tuple[Path, ...]

    def owns(self, resolved: Path, roots: tuple[Path, Path]) -> bool:
        """Report whether this process may be writing under ``resolved``.

        A working directory or command path protects every output in the
        worktree it belongs to, because Cargo may write any of them. A named
        output is precise evidence about one directory, so it protects only
        itself and the trees nested with it; redirecting one build must not
        shield its siblings.

        Parameters
        ----------
        resolved : pathlib.Path
            Canonical candidate path.
        roots : tuple[pathlib.Path, pathlib.Path]
            The candidate and the worktree that contains it.

        Returns
        -------
        bool
            Whether any recorded location points at the candidate.
        """
        if any_within((self.cwd, *self.command_paths), roots):
            return True
        return any_overlaps(self.named_outputs, resolved)


def is_build_process(command: str) -> bool:
    """Recognize build executables whose cache ownership must be protected.

    Parameters
    ----------
    command : str
        Executable name recorded in a process's ``comm`` entry.

    Returns
    -------
    bool
        Whether the executable is associated with a Rust build.
    """
    name = Path(command).name.casefold()
    return name in _BUILD_COMMANDS or name.startswith(_BUILD_PREFIXES)


def read_process_command(process: Path) -> str | None:
    """Read a live process's command, ignoring process-exit races.

    The kernel cuts ``comm`` at 15 bytes, which can split a character. Build
    names are ASCII, so bytes that do not decode are replaced rather than
    treated as a failure.

    Parameters
    ----------
    process : pathlib.Path
        Process entry whose ``comm`` file is read.

    Returns
    -------
    str | None
        The command name, or ``None`` when the process exited during inspection.

    Raises
    ------
    ProcInspectionError
        If the process cannot be inspected safely.
    """
    try:
        return (process / "comm").read_bytes().decode(errors="replace").strip()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ProcInspectionError from error


def _cargo_arguments(arguments: list[str]) -> list[str]:
    """Return the arguments that belong to Cargo rather than a run program.

    Returns
    -------
    list[str]
        The arguments up to, but excluding, the first ``--`` marker.
    """
    for index, argument in enumerate(arguments):
        if argument in _ARGUMENT_SEPARATORS:
            return arguments[:index]
    return arguments


def _target_dir_argument(arguments: list[str]) -> list[str]:
    """Return every output directory named by ``--target-dir``.

    Both spellings Cargo accepts are read.

    Returns
    -------
    list[str]
        The raw option values, still relative to the process's working
        directory when Cargo would treat them that way.
    """
    return option_values(arguments, TARGET_DIR_OPTION)


def _environment_target_dirs(environment: bytes) -> list[str]:
    """Return every output directory Cargo's environment variables name.

    Cargo accepts both spellings, and which one wins is Cargo's business, so
    each value that is set names an output worth protecting. Each entry is
    split on the first ``=`` only, so a directory whose name contains one
    survives intact.

    Returns
    -------
    list[str]
        The raw values Cargo would read, in the order the spellings are
        declared. A spelling that is unset or repeated contributes nothing
        after its first occurrence.
    """
    entries = environment.split(b"\0")
    found: list[str] = []
    for variable in TARGET_DIR_ENVS:
        wanted = variable.encode()
        for entry in entries:
            name, separator, value = entry.partition(b"=")
            if separator and name == wanted:
                found.append(value.decode(errors="surrogateescape"))
                break
    return found


def _resolve_output(value: str, cwd: Path) -> Path:
    """Resolve an output directory the way Cargo interprets it.

    Returns
    -------
    Path
        The absolute output directory the value names.
    """
    output = Path(value)
    return output.resolve() if output.is_absolute() else (cwd / output).resolve()


def _read_environment(process: Path, command_line: bytes) -> bytes | None:
    """Read one process's environment, telling ``execve`` from an exit.

    ``execve`` clears a process's argument and environment areas in one
    operation. A process caught being replaced therefore reports an empty
    command line and an environment that cannot be read, which is a race rather
    than a process whose output cannot be established: it names no output, and
    its working directory still protects the build it is becoming. Treating
    that as uncertainty would protect every candidate on the host, and build
    processes are replaced often enough for a sweep to then clean nothing.

    An environment that cannot be read while the command line is intact is a
    different fact - the process is there and what it names is unknown - so it
    stays uncertain.

    A process with no memory is not in ``execve``. A main thread exiting while
    its workers run shows the same empty command line, and the workers hold the
    arguments never seen, so it counts only once every thread has ended, and
    then the process holds nothing, as one whose ``cwd`` is gone does. Memory
    that cannot be read shows neither, so it is not taken for ``execve``.

    Returns
    -------
    bytes | None
        The environment block, an empty block when the process was caught
        mid-replacement, or ``None`` when the process exited or every thread of
        it has ended.

    Raises
    ------
    ProcInspectionError
        If the command line is intact but the environment cannot be read, or
        the process has no memory and is not established as ended, or its memory
        cannot be read.
    """
    try:
        environment = (process / "environ").read_bytes()
    except FileNotFoundError:
        return None
    except OSError as error:
        if command_line:
            raise ProcInspectionError from error
        environment = b""
    if command_line:
        return environment
    memory = memory_sign(process)
    if memory is Sign.HELD:
        return environment
    ended = memory is Sign.LACKING and (
        judge_process(process, memory_gone=True) is Liveness.ENDED
    )
    if ended:
        return None
    raise ProcInspectionError


def _named_outputs(arguments: list[str], environment: bytes) -> list[str]:
    """Return every output directory the process names, without resolving.

    Returns
    -------
    list[str]
        Each environment value followed by each ``--target-dir`` value.
    """
    named = _target_dir_argument(_cargo_arguments(arguments))
    return [*_environment_target_dirs(environment), *named]


def _command_paths(
    cargo_arguments: list[str], resolve: cabc.Callable[[str], Path]
) -> tuple[Path, ...]:
    """Resolve the absolute command-line arguments Cargo was given.

    Returns
    -------
    tuple[pathlib.Path, ...]
        Canonical paths of the absolute arguments, in command-line order.
    """
    return tuple(
        resolve(argument) for argument in cargo_arguments if argument.startswith("/")
    )


def _resolved_outputs(
    arguments: list[str], environment: bytes, cwd: Path
) -> tuple[Path, ...]:
    """Resolve every output directory the process names against ``cwd``.

    Returns
    -------
    tuple[pathlib.Path, ...]
        Canonical output directories, in the order they were named.
    """
    return tuple(
        _resolve_output(value, cwd) for value in _named_outputs(arguments, environment)
    )


def read_process_location(
    process: Path, resolve: cabc.Callable[[str], Path] = resolve_argument
) -> ProcessLocation | None:
    """Read one build process's cwd, command paths, and named outputs.

    An output directory named by ``CARGO_TARGET_DIR``,
    ``CARGO_BUILD_TARGET_DIR``, or ``--target-dir`` is resolved against the
    process's working directory, which is what Cargo does with a relative
    value. The command line is read before the working directory, so a process
    that has exited is recognized as gone; a live process whose working
    directory no longer resolves is uninspectable unless every thread of it has
    ended (:mod:`rust_cleanup.proc_exit`). Any other unreadable entry
    leaves the process uninspectable too, except that an unreadable
    environment beside an empty command line is the ``execve`` window and
    contributes no output, provided the process still has its memory.

    Parameters
    ----------
    process : pathlib.Path
        Process entry whose ``cwd``, ``cmdline``, and ``environ`` are read.
    resolve : collections.abc.Callable[[str], pathlib.Path]
        Resolver of absolute arguments, which one snapshot shares between its
        processes.

    Returns
    -------
    ProcessLocation | None
        The locations the process may be writing, or ``None`` when the process
        has exited.

    Raises
    ------
    ProcInspectionError
        If the process cannot be inspected safely.
    """
    try:
        raw_command_line = (process / "cmdline").read_bytes()
    except FileNotFoundError:
        # The process exited between the caller's listing and this read.
        return None
    except OSError as error:
        raise ProcInspectionError from error
    try:
        cwd = (process / "cwd").resolve(strict=True)
    except _RESOLUTION_FAILURES as error:
        # A live process can still be running after its working directory is
        # removed. That leaves a named output unresolvable, so the detector
        # treats the process as uncertain rather than dropping it. An exited
        # one, not yet reaped, is gone.
        if judge_process(process) is Liveness.ENDED:
            return None
        raise ProcInspectionError from error
    command_line = raw_command_line.split(b"\0")
    environment = _read_environment(process, raw_command_line)
    if environment is None:
        return None
    arguments = [
        argument.decode(errors="surrogateescape")
        for argument in command_line
        if argument
    ]
    try:
        command_paths = _command_paths(_cargo_arguments(arguments), resolve)
        named_outputs = _resolved_outputs(arguments, environment, cwd)
    except _RESOLUTION_FAILURES as error:
        raise ProcInspectionError from error
    return ProcessLocation(cwd, command_paths, named_outputs)
