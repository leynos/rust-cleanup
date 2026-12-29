"""Persist registry interlocks before acknowledging custody.

The custodian uses hard links to preserve deletion refusal after process loss.
Armed links are removed only after the original scope is confirmed empty.
Failed preparation unwinds its own links before any acknowledgement.
"""

import os
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import pathlib

    from rust_cleanup.custody_diagnostics import CustodyCategory

from rust_cleanup.custody_environment import KERNEL, CustodyEnvironment
from rust_cleanup.custody_process import PROCESS


def _fence(
    directory: pathlib.Path,
    locks: tuple[int, ...],
    kernel: CustodyEnvironment = KERNEL,
    report: cabc.Callable[[CustodyCategory], None] = PROCESS.report,
) -> list[pathlib.Path]:
    """Pin each locked inode with a unique, crash-persistent registry link.

    Returns
    -------
    list[pathlib.Path]
        Links belonging to this invocation only.

    Raises
    ------
    OSError
        Refuse acknowledgement on any uncertain identity or persistence.
    """
    pending: list[pathlib.Path] = []
    try:
        for descriptor in locks:
            source = kernel.readlink(descriptor)
            _require_registry_source(source, directory)
            marker = directory / f"{source.stem}.{kernel.token()}.pending"
            kernel.link(source, marker)
            pending.append(marker)
            _require_identity(marker, descriptor, kernel)
        kernel.sync_directory(directory)
    except OSError:
        # No acknowledgement was sent, so a failed preparation cannot have
        # authorized a writer. Unwind only links created by this invocation.
        _discard_unarmed(pending, kernel, report)
        raise
    return pending


def _remove_fences(
    pending: list[pathlib.Path], kernel: CustodyEnvironment = KERNEL
) -> None:
    """Remove this custodian's persistent lock links after scope completion.

    After all attempts, propagate the first removal error other than a link
    that is already absent.

    Examples
    --------
    Each path recorded by ``_fence`` is unlinked once its original scope is
    known to be empty.
    """
    first_error = None
    for marker in pending:
        try:
            kernel.unlink(marker)
        except FileNotFoundError:
            continue
        except OSError as error:
            if first_error is None:
                first_error = error
    if first_error is not None:
        raise first_error


def _require_registry_source(source: pathlib.Path, directory: pathlib.Path) -> None:
    """Reject a descriptor outside the producer registry.

    Raises
    ------
    OSError
        When the descriptor is not a registry lock.
    """
    if source.parent != directory.resolve() or source.suffix != ".lock":
        message = "unrecognized registry lock"
        raise OSError(message)


def _require_identity(
    marker: pathlib.Path, descriptor: int, kernel: CustodyEnvironment
) -> None:
    """Verify the new fence names the inode whose lease was offered.

    Raises
    ------
    OSError
        When a registry path changed before publication.
    """
    if not os.path.samestat(kernel.stat(marker), kernel.descriptor_stat(descriptor)):
        message = "registry lock changed"
        raise OSError(message)


def _discard_unarmed(
    pending: list[pathlib.Path],
    kernel: CustodyEnvironment,
    report: cabc.Callable[[CustodyCategory], None],
) -> None:
    """Report whether a failed preparation removed all its own links."""
    try:
        _remove_fences(pending, kernel)
    except OSError:
        report("preparation-cleanup-failed")
    else:
        report("preparation-cleanup-complete")
