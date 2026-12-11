"""Re-check Cargo's output set immediately before a workload starts.

The launcher may wait behind a cleaner's exclusive lease. Configuration can
change during that wait, so the lease set is resolved again immediately before
the workload starts; a different set cannot be covered by the leases already
held. Each refusal is a value the composition point prints, keeping these
helpers free of output.
"""

import dataclasses
import typing as typ
from pathlib import Path

from rust_cleanup.cargo_dirs import build_lease_units
from rust_cleanup.lease_identity import LeaseIdentityError

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@dataclasses.dataclass(frozen=True, slots=True)
class Refusal:
    """One bounded reason a leased launch must not start.

    Attributes
    ----------
    message : str
        Human-readable reason, printed by the composition point.
    """

    message: str


def working_directory_changed(cwd: Path) -> bool:
    """Report whether the process working directory no longer names ``cwd``.

    Returns
    -------
    bool
        Whether the directory moved, vanished, or cannot be read.
    """
    try:
        return Path.cwd() != cwd
    except OSError:
        return True


def outputs_changed(
    cwd: Path,
    command: cabc.Sequence[str],
    units: cabc.Sequence[Path],
    environment: cabc.Mapping[str, str],
) -> Refusal | None:
    """Report whether Cargo's output directories changed after the wait.

    Returns
    -------
    Refusal | None
        The refusal reason, or ``None`` when the start may proceed.
    """
    try:
        current = build_lease_units(cwd, command, environment)
    except LeaseIdentityError as error:
        return Refusal(str(error))
    if current == tuple(units):
        return None
    return Refusal(
        "refusing to start: Cargo's output directories changed after the "
        "lease was acquired"
    )


def environment_changed(
    cwd: Path,
    command: cabc.Sequence[str],
    units: cabc.Sequence[Path],
    environment: cabc.Mapping[str, str],
) -> Refusal | None:
    """Report whether the leased environment no longer matches the workload.

    Returns
    -------
    Refusal | None
        The refusal reason, or ``None`` when the start may proceed.
    """
    if working_directory_changed(cwd):
        return Refusal(
            "refusing to start: the working directory changed after the "
            "lease was acquired"
        )
    return outputs_changed(cwd, command, units, environment)
