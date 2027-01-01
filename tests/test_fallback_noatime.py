"""The fallback survey reads fingerprint records without renewing them.

A record's access time is age evidence for its group (design §11.7), and the
survey reads records on every sweep. An access time can only be shown to stay
where a plain read moves it, so the witness runs that control first; on a hosted
runner a mount that shows nothing is a failure, not a skip.
"""

import errno
import functools
import os
import time
import typing as typ
import warnings
from pathlib import Path

import mount_entry
import pytest
from cargo_fixture_support import write_incremental_session
from ext4_support import requires_git
from fallback_support import partial_target
from git_repo_support import init_repository
from hypothesis import example, given
from hypothesis import strategies as st
from sweep_support import inert_sweep

from rust_cleanup import bounded_reads, cargo_artefacts, cli, fallback, fallback_survey
from rust_cleanup.provenance_store import ProvenanceStore
from rust_cleanup.read_notices import ReadNotices

if typ.TYPE_CHECKING:
    import collections.abc as cabc

DAY = 86400


def _backdate(path: Path) -> None:
    """Set an access time that a plain read of a ``relatime`` mount moves."""
    now = time.time()
    os.utime(path, (now - 10 * DAY, now - 5 * DAY))


def _records(candidate: Path) -> dict[Path, int]:
    """Read every fingerprint file's access time.

    Returns
    -------
    dict[Path, int]
        In nanoseconds; never empty.
    """
    found = {
        path: path.stat().st_atime_ns
        for path in candidate.glob("*/.fingerprint/*/*")
        if path.is_file()
    }
    assert found, "there is no fingerprint file to watch"
    return found


def _admitted(tmp_path: Path) -> tuple[Path, Path]:
    """Make a repository with a backdated candidate only the fallback admits.

    Returns
    -------
    tuple[Path, Path]
        The repository and the candidate.
    """
    repository = init_repository(tmp_path / "repo")
    candidate = partial_target(repository)
    for path in _records(candidate):
        _backdate(path)
    return repository, candidate


def _cannot_witness(reason: str) -> typ.NoReturn:
    """Skip, or fail on a hosted runner, where the witness has to run."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        pytest.fail(reason)
    pytest.skip(reason)


def _require_moving_times(
    directory: Path, read: cabc.Callable[[Path], object] = Path.read_bytes
) -> None:
    """Read an old file made for the purpose, and require its time to move."""
    probe = directory / "atime-control"
    probe.write_bytes(b"x")
    _backdate(probe)
    before = probe.stat().st_atime_ns
    read(probe)
    if probe.stat().st_atime_ns <= before:
        kind = mount_entry.filesystem_type(directory)
        _cannot_witness(f"a plain read on this {kind} mount did not move a time")
    probe.unlink()


# No ``requires_git``: a skip would hide this witness, so without git it fails.
def test_a_dry_run_and_a_recheck_leave_access_times(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``INV-noatime``: admission by the fallback renews no record."""
    repository, candidate = _admitted(tmp_path)
    _require_moving_times(tmp_path)
    before = _records(candidate)

    assert cli.main([str(repository), "--dry-run", "--verbose"]) == 0, "dry run"
    printed = capsys.readouterr().out
    vetoed = fallback.veto_token(candidate)

    assert str(candidate.resolve()) in printed, printed
    assert "Not a target" not in printed, "the fallback did not admit it"
    assert vetoed is None, "the re-check declined it"
    assert _records(candidate) == before, "an access time moved"
    if os.environ.get("GITHUB_ACTIONS") == "true":
        # A passing run prints nothing else: the warnings summary names what
        # the witness ran on.
        kind = mount_entry.filesystem_type(tmp_path)
        warnings.warn(f"INV-noatime was witnessed on {kind}", stacklevel=1)


@pytest.mark.parametrize(("hosted", "outcome"), [("true", "fail"), ("", "skip")])
def test_a_control_that_shows_nothing_cannot_pass(
    hosted: str, outcome: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Where no read moves a time, the witness does not report success."""
    monkeypatch.setenv("GITHUB_ACTIONS", hosted)
    expected = pytest.fail.Exception if outcome == "fail" else pytest.skip.Exception

    with pytest.raises(expected, match="did not move a time"):
        _require_moving_times(tmp_path, lambda _: None)


def _opener_refusing(code: int, asked: list[bool]) -> cabc.Callable[..., int]:
    """Make an opener that fails any request not to renew an access time.

    Returns
    -------
    collections.abc.Callable[..., int]
        It notes each request in ``asked``, and whether it had the flag.
    """

    def refusing(path: Path, flags: int) -> int:
        """Refuse the flag, and otherwise open.

        Returns
        -------
        int
            The descriptor.

        Raises
        ------
        OSError
            With ``code``, for a request with the flag.
        """
        asked.append(bool(flags & os.O_NOATIME))
        if asked[-1]:
            raise OSError(code, os.strerror(code), str(path))
        return os.open(path, flags)

    return refusing


def _refuse(monkeypatch: pytest.MonkeyPatch, code: int, asked: list[bool]) -> None:
    """Give the fingerprint reader a kernel that refuses the flag with ``code``."""
    reader = functools.partial(
        bounded_reads.read_record, opener=_opener_refusing(code, asked)
    )
    monkeypatch.setattr(cargo_artefacts, "read_record", reader)


def _checked(candidate: Path) -> tuple[str | None, set[Path]]:
    """Ask the sweep's checker, and read which targets its sink kept.

    Returns
    -------
    tuple[str | None, set[Path]]
        The decline token and the targets read in a way that renews them.
    """
    notices = ReadNotices()
    check = fallback_survey.checker_for(None, notices=notices)
    return check(candidate), notices.refused_targets


@requires_git
def test_a_read_without_renewal_notes_nothing(tmp_path: Path) -> None:
    """Where the flag is accepted there is nothing to report."""
    _repository, candidate = _admitted(tmp_path)

    assert _checked(candidate) == (None, set()), "admitted and noted nothing"


@requires_git
def test_a_refused_flag_is_read_normally_and_noted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``EPERM`` leaves the decision as it was, and names the target."""
    _repository, candidate = _admitted(tmp_path)
    asked: list[bool] = []
    _refuse(monkeypatch, errno.EPERM, asked)

    assert _checked(candidate) == (None, {candidate}), "admitted and noted"
    assert True in asked, "no record was asked for without renewal"


@requires_git
def test_another_error_is_not_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only ``EPERM`` means the flag was refused; the rest is no evidence."""
    _repository, candidate = _admitted(tmp_path)
    asked: list[bool] = []
    _refuse(monkeypatch, errno.EACCES, asked)

    assert _checked(candidate) == (fallback.OMIT_FALLBACK_FAMILIES, set()), (
        "the record was read some other way"
    )
    assert asked, "nothing was refused"
    assert False not in asked, "the read was retried without the flag"


@requires_git
def test_another_error_leaves_the_other_evidence_to_admit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unread record does not decline a target that has enough without it."""
    _repository, candidate = _admitted(tmp_path)
    write_incremental_session(candidate / "debug")
    asked: list[bool] = []
    _refuse(monkeypatch, errno.EACCES, asked)

    assert _checked(candidate) == (None, set()), "not admitted on the rest"
    assert asked, "nothing was refused"


@example(code=errno.EPERM)
@example(code=errno.ENOENT)
@example(code=errno.EACCES)
@example(code=errno.ELOOP)
@example(code=errno.EIO)
@example(code=errno.EBUSY)
@given(code=st.sampled_from(sorted(errno.errorcode)))
def test_only_eperm_is_retried_without_the_flag(code: int) -> None:
    """``EPERM`` gives one plain retry; another error comes back as it was."""
    asked: list[bool] = []

    def refusing(_path: Path, flags: int) -> int:
        """Refuse the flag, and otherwise answer with a stand-in descriptor.

        Returns
        -------
        int
            The stand-in.

        Raises
        ------
        OSError
            With ``code``, for a request with the flag.
        """
        asked.append(bool(flags & os.O_NOATIME))
        if asked[-1]:
            raise OSError(code, "refused")
        return 7

    opened, refused = bounded_reads.open_without_renewal(Path("record"), refusing)

    if code == errno.EPERM:
        assert (asked, opened, refused) == ([True, False], 7, True), (
            "EPERM was not retried once, plainly"
        )
    else:
        assert isinstance(opened, OSError), "another error was swallowed"
        assert (asked, opened.errno, refused) == ([True], code, False), (
            "another error was retried or changed"
        )


class _Events:
    """Keep each record a sweep emits."""

    def __init__(self) -> None:
        """Start with none."""
        self.seen: list[tuple[str, dict[str, object]]] = []

    def emit(self, operation: str, _lifecycle: str, /, **fields: object) -> None:
        """Keep one."""
        self.seen.append((operation, fields))


@requires_git
def test_a_refused_flag_leaves_the_sweep_as_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole-target result of a fallback target does not change."""
    repository, candidate = _admitted(tmp_path)
    _refuse(monkeypatch, errno.EPERM, [])
    events = _Events()

    outcome = inert_sweep(repository, tmp_path, events=events)

    reported = [
        (fields["outcome"], fields["error"], bool(fields["count"]))
        for operation, fields in events.seen
        if operation == "evidence_read"
    ]
    assert reported == [("refused", "eperm", True)], "the sweep said nothing"

    assert outcome.filesystems[0].deleted_paths == [candidate.resolve()], (
        "the target was not handled as before"
    )


class _NoRecords(ProvenanceStore):
    """A store that answers no record, as where one could not be written."""

    def read(self, directory: Path) -> None:
        """Answer nothing."""


class _Recheck(typ.NamedTuple):
    """How the record fails before deletion, and what that should leave."""

    code: int
    recorded: bool
    kept: bool


@requires_git
@pytest.mark.parametrize(
    "case",
    [
        _Recheck(errno.EACCES, recorded=False, kept=True),
        _Recheck(errno.EACCES, recorded=True, kept=False),
        _Recheck(errno.EPERM, recorded=False, kept=False),
    ],
    ids=["failed-no-record-kept", "failed-record-stands-in", "refused-is-deleted"],
)
def test_the_check_before_deletion_reads_the_record_again(
    case: _Recheck, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A target left short of evidence by an unread record is not deleted.

    The sweep records the targets it admits, and a matched record stands in for
    one family, so only a target without one is short.
    """
    repository, candidate = _admitted(tmp_path)
    failed: list[bool] = []
    store = ProvenanceStore if case.recorded else _NoRecords

    def active(_path: Path) -> float:
        """Start the failure once discovery is over, and report old activity.

        Returns
        -------
        float
            A time long before the sweep's.
        """
        _refuse(monkeypatch, case.code, failed)
        return 1.0

    outcome = inert_sweep(
        repository,
        tmp_path,
        activity_getter=active,
        provenance=store(tmp_path / "records"),
    )

    assert outcome.scanned == 1, "discovery did not admit the target"
    assert failed, "no record was read again"
    assert candidate.exists() is case.kept, "the check before deletion decided wrongly"
    deleted = [] if case.kept else [candidate.resolve()]
    assert outcome.filesystems[0].deleted_paths == deleted, "the sweep's report"
