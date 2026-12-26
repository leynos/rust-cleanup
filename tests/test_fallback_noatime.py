"""The fallback survey reads fingerprint records without renewing them.

A record's access time is age evidence for its group (design §11.7), and the
survey reads records on every sweep. An access time can only be shown to stay
where a plain read moves it, so the witness runs that control first; on a hosted
runner a mount that shows nothing is a failure, not a skip.
"""

import errno
import os
import time
import typing as typ
import warnings
from pathlib import Path

import artefact_trees
import mount_entry
import pytest
from cargo_fixture_support import write_incremental_session
from ext4_support import requires_git
from fallback_support import partial_target
from fault_doubles import raises_oserror
from git_repo_support import init_repository
from hypothesis import example, given
from hypothesis import strategies as st
from sweep_support import inert_sweep

from rust_cleanup import bounded_reads, cli, fallback, fallback_survey
from rust_cleanup.artefact_vocabulary import PreservationReason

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


def _open_refusing(code: int, asked: list[Path]) -> cabc.Callable[..., int]:
    """Make an ``os.open`` that fails any request not to renew an access time.

    Returns
    -------
    collections.abc.Callable[..., int]
        It notes each such request in ``asked``.
    """
    opened = os.open

    def refusing(path: Path, flags: int, *rest: int, **named: int) -> int:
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
        if flags & os.O_NOATIME:
            asked.append(Path(path))
            raise OSError(code, os.strerror(code), str(path))
        return opened(path, flags, *rest, **named)

    return refusing


def _checked(candidate: Path) -> tuple[str | None, set[Path]]:
    """Ask the sweep's checker, noting targets whose records a read renewed.

    Returns
    -------
    tuple[str | None, set[Path]]
        Its decline token and the targets it noted.
    """
    renewed: set[Path] = set()
    check = fallback_survey.checker_for(
        None, on_normal_read=renewed.add, on_unread_record=lambda *_: None
    )
    return check(candidate), renewed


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
    asked: list[Path] = []
    monkeypatch.setattr(os, "open", _open_refusing(errno.EPERM, asked))

    assert _checked(candidate) == (None, {candidate}), "admitted and noted"
    assert asked, "no record was asked for without renewal"


@requires_git
def test_another_error_is_not_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only ``EPERM`` means the flag was refused; the rest is no evidence."""
    _repository, candidate = _admitted(tmp_path)
    asked: list[Path] = []
    monkeypatch.setattr(os, "open", _open_refusing(errno.EACCES, asked))

    assert _checked(candidate) == (fallback.OMIT_FALLBACK_FAMILIES, set()), (
        "the record was read some other way"
    )
    assert asked, "nothing was refused"


@requires_git
def test_another_error_leaves_the_other_evidence_to_admit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unread record does not decline a target that has enough without it."""
    _repository, candidate = _admitted(tmp_path)
    write_incremental_session(candidate / "debug")
    asked: list[Path] = []
    monkeypatch.setattr(os, "open", _open_refusing(errno.EACCES, asked))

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
    """``EPERM`` gives one plain retry and one notice; other errors give neither."""
    asked: list[bool] = []
    notices: list[None] = []
    failed: int | None = None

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

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(os, "open", refusing)
        try:
            bounded_reads.open_without_renewal(
                Path("record"), os.O_RDONLY, lambda: notices.append(None)
            )
        except OSError as error:
            failed = error.errno

    if code == errno.EPERM:
        assert (asked, len(notices), failed) == ([True, False], 1, None), (
            "EPERM was not retried once, plainly, with one notice"
        )
    else:
        assert (asked, notices, failed) == ([True], [], code), (
            "another error was retried, noted or swallowed"
        )


@requires_git
def test_a_refused_flag_leaves_the_sweep_as_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole-target result of a fallback target does not change."""
    repository, candidate = _admitted(tmp_path)
    refusing = _open_refusing(errno.EPERM, [])
    monkeypatch.setattr(os, "open", refusing)

    outcome = inert_sweep(repository, tmp_path)

    assert outcome.filesystems[0].deleted_paths == [candidate.resolve()], (
        "the target was not handled as before"
    )


@requires_git
@pytest.mark.parametrize("refused", [False, True], ids=["accepted", "refused"])
def test_a_target_read_normally_supplies_no_group(
    refused: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - pytest
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """From the sweep's checker to the inventory: renewed times are no evidence."""
    _repository, candidate = _admitted(tmp_path)
    for lock in (".cargo-lock", ".cargo-build-lock"):
        (candidate / "debug" / lock).touch()
    if refused:
        monkeypatch.setattr(os, "open", _open_refusing(errno.EPERM, []))
    _, renewed = _checked(candidate)

    found = artefact_trees.ten_days_on(candidate, renewed=candidate in renewed)

    reason = PreservationReason.ATIME_EVIDENCE_READ_REFUSED if refused else None
    assert found.unavailable == reason, found
    assert bool(found.preserved_groups or found.groups) is not refused, found


@requires_git
@pytest.mark.parametrize(
    ("code", "warned"),
    [(errno.EACCES, True), (errno.EIO, True), (errno.EPERM, False)],
    ids=["EACCES", "EIO", "refused-flag"],
)
def test_a_sweep_counts_the_records_it_could_not_read(
    code: int,
    warned: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - pytest
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Once for each target, however often it was asked about; never for EPERM."""
    repository, candidate = _admitted(tmp_path)
    records = len(_records(candidate))
    warnings_given: list[str] = []
    monkeypatch.setattr(os, "open", _open_refusing(code, []))

    inert_sweep(repository, tmp_path, dry_run=True, warn=warnings_given.append)

    found = [text for text in warnings_given if "could not read" in text]
    said = f"could not read {records} fingerprint record(s)"
    expected = [f"Warning: {said} under {candidate.resolve()}; they are no evidence"]
    assert found == (expected if warned else []), warnings_given


def test_a_read_that_fails_is_reported_as_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file that opens and then cannot be read is missing evidence too."""
    record = tmp_path / "record"
    record.write_bytes(b"{}")
    unread: list[Path] = []
    notices = bounded_reads.ReadNotices(lambda: None, unread.append)
    monkeypatch.setattr(os, "read", raises_oserror("cannot read"))

    assert bounded_reads.read_prefix(record, 16, notices) is None, "read"
    assert unread == [record], unread
