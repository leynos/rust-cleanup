"""Exercise a planned group through the production guard and relisting.

ORDER defines the expected operation sequence independently of the remover.
Disturbed injects changes at attempt boundaries. With a stand-in remover,
reached collects the checked input. With real removal it collects the final
disposition so a test can compare that record with the surviving files.
"""

import dataclasses
import types
import typing as typ

import relisting_support as planning
from relisting_support import HASH

from rust_cleanup import artefact_contracts as contracts
from rust_cleanup import artefact_vocabulary as vocabulary
from rust_cleanup import atime_mounts, deletion_checks, group_attempt, reclaim

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.artefact_contracts import ArtefactGroup
    from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
    from rust_cleanup.group_attempt import Stops

_RECORDING = atime_mounts.MountClass(atime_mounts.AtimeClass.COALESCED)


# One unit's names by layout, in the order removal takes them: outputs in path
# order, then fingerprint files, then directories, the deepest first.
ORDER: typ.Final = {
    vocabulary.GroupLayout.LEGACY: (
        f"debug/build/p-{HASH}/out/deep/generated",
        f"debug/deps/libp-{HASH}.rlib",
        f"debug/native/p-{HASH}",
        f"debug/p-{HASH}.d",
        f"debug/.fingerprint/p-{HASH}/lib-p",
        f"debug/.fingerprint/p-{HASH}/lib-p.json",
        f"debug/build/p-{HASH}/out/deep",
        f"debug/build/p-{HASH}/out",
        f"debug/.fingerprint/p-{HASH}",
        f"debug/build/p-{HASH}",
    ),
    vocabulary.GroupLayout.PER_UNIT: (
        f"debug/build/p/{HASH}/out/deep/libp.rlib",
        f"debug/build/p/{HASH}/run/stdout",
        f"debug/build/p/{HASH}/fingerprint/lib-p",
        f"debug/build/p/{HASH}/out/deep",
        f"debug/build/p/{HASH}/fingerprint",
        f"debug/build/p/{HASH}/out",
        f"debug/build/p/{HASH}/run",
        f"debug/build/p/{HASH}",
    ),
}


class Disturbed(typ.NamedTuple):
    """What one attempt meets that differs from a quiet target."""

    atime: atime_mounts.MountClass = _RECORDING
    detect: cabc.Callable[[Path], reclaim.BuildStatus] = lambda _target: (
        reclaim.BuildStatus.FREE
    )
    before_guard: cabc.Callable[[], object] = lambda: None
    remove_for_real: bool = False
    # Given every record, the one made as an exception passes through too.
    kept: cabc.Callable[[contracts.GroupDisposition], object] = lambda _record: None


def _identity(target: Path) -> reclaim.FileIdentity:
    """Read a directory's device and inode.

    Returns
    -------
    FileIdentity
        The pair.
    """
    found = target.stat()
    return reclaim.FileIdentity(found.st_dev, found.st_ino)


def marked(directory: Path) -> None:
    """Give a directory below a target the marker of a target of its own."""
    (directory / ".rustc_info.json").touch()


def stub(**answers: object) -> typ.Any:  # ruff: ignore[any-type] - stands in for any port's object.
    """Make an object with these attributes, for a port that wants one.

    Returns
    -------
    typing.Any
        The object.
    """
    return types.SimpleNamespace(**answers)


def attempt(
    group: ArtefactGroup, reached: list[object], disturbed: Disturbed | None = None
) -> tuple[Reason | None, Stops]:
    """Attempt a planned group, ten days on.

    ``reached`` collects what a stand-in remover is given, or the record itself
    when the production remover is left in place.

    Returns
    -------
    tuple[PreservationReason | None, Stops]
        The reason recorded and what the attempt stops.
    """
    disturbed = disturbed or Disturbed()
    checks = deletion_checks.DeletionChecks(
        detector_factory=lambda: stub(detect=disturbed.detect),
        lock_probe=typ.cast("typ.Any", None),
        path_identity=_identity,
        activity_getter=typ.cast("typ.Any", None),
        evidence=lambda _target: None,
        scope_resolver=typ.cast(
            "typ.Any", lambda *_asked: reclaim.ScopeStatus.IN_SCOPE
        ),
        roots=(group.target.parent,),
        mount_check=lambda _target: None,
    )
    records: list[contracts.GroupDisposition] = []
    ports = group_attempt.AttemptPorts(
        checks=checks,
        # As planning saw it: a mount that records use.
        invocation=planning.invocation()._replace(
            mounts=stub(classify=lambda _directory: _RECORDING)
        ),
        record=lambda record: (records.append(record), disturbed.kept(record)),
        # Asked between the target's questions and the guard.
        classifier=lambda: stub(
            classify=lambda _directory: disturbed.before_guard() or disturbed.atime
        ),
    )
    if not disturbed.remove_for_real:
        ports = dataclasses.replace(
            ports, remove=lambda checked, _completed: reached.append(checked)
        )
    planned = contracts.GroupDisposition(group, vocabulary.GroupState.PLANNED)
    result = group_attempt.attempt_group(planned, _identity(group.target), ports)
    assert records == [result.record], "recorded other than once"  # ruff: ignore[assert] - test support.
    if disturbed.remove_for_real:
        reached.append(result.record)
    return result.record.reason, result.stops
