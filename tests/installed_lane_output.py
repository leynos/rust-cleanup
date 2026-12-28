"""Bound the installed qualification's streamed evidence, not command semantics.

Only the installed lane uses this sink. Deadlines and cancellation remain in
checked_run; Cuprum echo mode disables its additional in-memory capture. A
truncated stream is drained but cannot qualify a result.
"""

import dataclasses
import hashlib
import io
import json
import typing as typ

from checked_run import run_within
from cuprum import current_context, sh
from installed_lane_results import LOG_LIMIT, MIB, small
from installed_lane_results import MIB as RECEIPT_LIMIT
from installed_utf8 import Echo
from installed_wheel import CATALOGUE, ENV, require

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cuprum import CommandResult, ExecutionContext, SafeCmd

BUNDLE_LIMIT = 32 * MIB


class BoundedLog(io.TextIOBase):
    """Keep a finite UTF-8 prefix and report any lost output.

    For example, writing five bytes to a four-byte sink sets overflow even
    though the caller continues draining the command's pipes.
    """

    def __init__(self, stream: typ.TextIO, limit: int = LOG_LIMIT) -> None:
        """Bind an already owned file; its caller retains ownership."""
        super().__init__()
        self.stream = stream
        require(limit > 0, "positive output budget required")
        self.limit = limit
        self.written = 0
        self.overflow = False

    def write(self, text: str) -> int:
        """Drain one chunk while retaining at most the byte budget.

        Returns
        -------
        int
            Consumed characters; overflow is a separate mandatory verdict.
        """
        if self.overflow:
            return len(text)
        data = text.encode("utf-8")
        remaining = self.limit - self.written
        self.overflow |= len(data) > remaining
        prefix = data[:remaining].decode("utf-8", errors="ignore")
        self.stream.write(prefix)
        self.written += len(prefix.encode("utf-8"))
        return len(text)

    def flush(self) -> None:
        """Flush the owned evidence while its enclosing file remains open."""
        if not self.stream.closed:
            self.stream.flush()


def logged(
    command: SafeCmd,
    context: ExecutionContext,
    sink: BoundedLog,
    seconds: float,
) -> int:
    """Stream one catalogued qualification command through the existing deadline.

    Returns
    -------
    int
        Its actual exit code. For example, exit five is never converted to zero.
    """
    require(
        not current_context().observe_hooks, "unbounded qualification line observer"
    )
    stdout, stderr = Echo(sink), Echo(sink)
    context = dataclasses.replace(
        context,
        stdout_sink=typ.cast("typ.IO[str]", stdout),
        stderr_sink=typ.cast("typ.IO[str]", stderr),
        errors="strict",
    )
    # Cuprum overlays the parent environment. Reuse the existing installed
    # harness's env -i boundary so only the explicitly selected values survive.
    assignments = tuple(
        f"{key}={value}" for key, value in sorted((context.env or {}).items())
    )
    isolated = sh.make(ENV, catalogue=CATALOGUE)(
        "-i", *assignments, *command.argv_with_program
    )
    result = run_within(isolated, context=context, timeout=seconds, echo=True)
    stdout.buffer.finish()
    stderr.buffer.finish()
    require(not sink.overflow, "qualification log overflow")
    return result.exit_code


def captured(
    command: SafeCmd, context: ExecutionContext, seconds: float = 120
) -> CommandResult:
    """Bound both streams before constructing a captured command result.

    Returns
    -------
    CommandResult
        At most one MiB per stream; excess output is drained and refused.
    """
    require(
        not current_context().observe_hooks, "unbounded qualification line observer"
    )
    with (
        io.StringIO() as output,
        io.StringIO() as error,
        BoundedLog(output, MIB) as stdout,
        BoundedLog(error, MIB) as stderr,
    ):
        out_echo, err_echo = Echo(stdout), Echo(stderr)
        selected = dataclasses.replace(
            context, stdout_sink=out_echo, stderr_sink=err_echo, errors="strict"
        )
        result = run_within(command, context=selected, timeout=seconds, echo=True)
        out_echo.buffer.finish()
        err_echo.buffer.finish()
        require(not (stdout.overflow or stderr.overflow), "command capture overflow")
        return dataclasses.replace(
            result, stdout=output.getvalue(), stderr=error.getvalue()
        )


def record(path: Path, value: dict) -> None:
    """Write one immutable bounded qualification record.

    For example, a second write refuses instead of replacing prior evidence.
    """
    data = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    require(len(data) <= RECEIPT_LIMIT, "qualification receipt overflow")
    with path.open("xb") as stream:
        stream.write(data)


def manifest(directory: Path, names: tuple[str, ...], identity: dict) -> None:
    """Hash only the explicit evidence files and refuse an oversized bundle.

    For example, an unrelated file in the scratch task is never uploaded by
    implication; the workflow must use this same allowlist.
    """
    require(
        len(names) == len(set(names))
        and all("/" not in name and name not in {"", ".", ".."} for name in names),
        "invalid evidence allowlist",
    )
    files = {}
    total = 0
    for name in names:
        data = small(directory / name, LOG_LIMIT)
        total += len(data)
        files[name] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    require(total <= BUNDLE_LIMIT - RECEIPT_LIMIT, "qualification bundle overflow")
    record(
        directory / "manifest.json",
        {"identity": identity, "files": files, "total_bytes": total},
    )
