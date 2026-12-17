"""Contracts for the enrolment policy that runs after discovery accepts a target.

Enrolment must record only a directory that is still the one discovery verified,
never fail a sweep, and stay silent under a dry run. These contracts exercise
the policy over scripted ports, so each branch is pinned without a real
provenance store or lease registry.
"""

import typing as typ

import pytest

from rust_cleanup import sweep_enrolment
from rust_cleanup.filesystem import ResolvedTarget
from rust_cleanup.provenance_identity import DirectoryIdentity
from rust_cleanup.reclaim import FileIdentity
from rust_cleanup.sweep_enrolment import Enrolment

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.discovery import FallbackChecker
    from rust_cleanup.pressure import FilesystemIdentity
    from rust_cleanup.provenance_store import ProvenanceStore

_TARGET_IDENTITY = FileIdentity(1, 2)


class _Store:
    """A provenance store recording the paths it enrols.

    Attributes
    ----------
    enrolled : list[Path]
        Paths the sweep tried to record.
    result : object | None
        What :meth:`enrol` returns.
    """

    def __init__(self, result: object | None = None) -> None:
        """Start with nothing enrolled and a configurable result."""
        self.enrolled: list[Path] = []
        self.identities: list[object] = []
        self.result = result

    def enrol(self, path: Path, identity: object = None) -> object | None:
        """Record ``path`` and the identity it was given.

        Returns
        -------
        object | None
            The configured result, standing in for a stored record or ``None``.
        """
        self.enrolled.append(path)
        self.identities.append(identity)
        return self.result


def _target(path: Path, identity: FileIdentity = _TARGET_IDENTITY) -> ResolvedTarget:
    """Return one resolved target with the given path and identity.

    Returns
    -------
    ResolvedTarget
        The candidate the enrolment policy reads.
    """
    return ResolvedTarget(
        path=path,
        filesystem=typ.cast("FilesystemIdentity", None),
        identity=identity,
    )


def _no_fallback(_path: Path, _fallback: object = None) -> str | None:
    """Stand in for the admission port, accepting every directory.

    Returns
    -------
    str | None
        Always ``None``.
    """
    return None


@pytest.fixture(autouse=True)
def _accept_admission(monkeypatch: pytest.MonkeyPatch) -> None:
    """Treat every directory as still accepted build output.

    The enrolment policy reads admission through ``_admission_reason``, which
    otherwise calls the real discovery rule. These contracts are about the
    enrolment branches, so admission is scripted to accept.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture used to replace the admission lookup.
    """
    monkeypatch.setattr(sweep_enrolment, "_admission_reason", lambda _path, _a: None)


def _enrolment(
    store: _Store,
    *,
    identity_of: cabc.Callable[[Path], FileIdentity | None],
    warn: cabc.Callable[[str], None],
    dry_run: bool,
) -> Enrolment:
    """Build the enrolment policy over the scripted ports.

    Returns
    -------
    Enrolment
        The policy under test.
    """
    return Enrolment(
        provenance=typ.cast("ProvenanceStore", store),
        admission=typ.cast("FallbackChecker", _no_fallback),
        identity_of=identity_of,
        warn=warn,
        dry_run=dry_run,
    )


_RECORDED_IDENTITY = DirectoryIdentity(1, 2, 3, 1)


class EnrolmentCase(typ.NamedTuple):
    """One scripted enrolment scenario and its outcome.

    Attributes
    ----------
    live_identity : FileIdentity | None
        The device and inode the live reader reports.
    target_identity : FileIdentity
        The identity discovery recorded.
    record_identity : object | None
        What the identity reader returns, or ``None`` for an unreadable one.
    dry_run : bool
        Whether the sweep is a dry run.
    store_result : object | None
        What the store returns from ``enrol``.
    is_recorded : bool
        Whether the store must have been asked to enrol.
    warns : bool
        Whether a bounded warning is expected.
    second_identity : FileIdentity | None
        The identity the reader reports on its second call, or ``None`` to keep
        returning ``live_identity``.
    """

    live_identity: FileIdentity | None
    target_identity: FileIdentity
    record_identity: object
    dry_run: bool
    store_result: object
    is_recorded: bool
    warns: bool
    second_identity: FileIdentity | None = None


_CASES = {
    "dry-run": EnrolmentCase(
        live_identity=_TARGET_IDENTITY,
        target_identity=_TARGET_IDENTITY,
        record_identity=_RECORDED_IDENTITY,
        dry_run=True,
        store_result=object(),
        is_recorded=False,
        warns=False,
    ),
    "changed-identity": EnrolmentCase(
        live_identity=FileIdentity(9, 9),
        target_identity=_TARGET_IDENTITY,
        record_identity=_RECORDED_IDENTITY,
        dry_run=False,
        store_result=object(),
        is_recorded=False,
        warns=False,
    ),
    "unreadable-identity": EnrolmentCase(
        live_identity=_TARGET_IDENTITY,
        target_identity=_TARGET_IDENTITY,
        record_identity=None,
        dry_run=False,
        store_result=object(),
        is_recorded=False,
        warns=False,
    ),
    "failed-write": EnrolmentCase(
        live_identity=_TARGET_IDENTITY,
        target_identity=_TARGET_IDENTITY,
        record_identity=_RECORDED_IDENTITY,
        dry_run=False,
        store_result=None,
        is_recorded=True,
        warns=True,
    ),
    "verified": EnrolmentCase(
        live_identity=_TARGET_IDENTITY,
        target_identity=_TARGET_IDENTITY,
        record_identity=_RECORDED_IDENTITY,
        dry_run=False,
        store_result=object(),
        is_recorded=True,
        warns=False,
    ),
    "replaced-between-checks": EnrolmentCase(
        live_identity=_TARGET_IDENTITY,
        target_identity=_TARGET_IDENTITY,
        record_identity=_RECORDED_IDENTITY,
        dry_run=False,
        store_result=object(),
        is_recorded=False,
        warns=False,
        second_identity=FileIdentity(9, 9),
    ),
}


@pytest.mark.parametrize("case", _CASES.values(), ids=_CASES.keys())
def test_enrolment_records_only_a_still_verified_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: EnrolmentCase
) -> None:
    """Enrolment records a verified directory and skips every other case.

    Parameters
    ----------
    tmp_path : Path
        Test directory the target path is built under.
    monkeypatch : pytest.MonkeyPatch
        Fixture used to script the identity reader.
    case : EnrolmentCase
        The scenario and the outcome it must produce.
    """
    store = _Store(result=case.store_result)
    warnings: list[str] = []
    monkeypatch.setattr(
        sweep_enrolment, "directory_identity", lambda _path: case.record_identity
    )
    calls = {"count": 0}

    def identity_of(_path: Path) -> FileIdentity | None:
        """Report the first/second identity the case scripts.

        Returns
        -------
        FileIdentity | None
            ``live_identity`` on the first call, then ``second_identity`` when
            the case sets one.
        """
        calls["count"] += 1
        if calls["count"] > 1 and case.second_identity is not None:
            return case.second_identity
        return case.live_identity

    enrolment = _enrolment(
        store,
        identity_of=identity_of,
        warn=warnings.append,
        dry_run=case.dry_run,
    )
    candidate = tmp_path / "t"

    enrolment.enrol_targets([_target(candidate, case.target_identity)])

    assert bool(store.enrolled) is case.is_recorded, (
        f"recording disagreed for {case!r}: {store.enrolled!r}"
    )
    if case.is_recorded:
        assert store.identities == [case.record_identity], (
            "the verified identity was not passed to the store"
        )
    assert bool(warnings) is case.warns, f"warning disagreed for {case!r}: {warnings!r}"
