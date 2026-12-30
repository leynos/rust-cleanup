"""Distinguish actual metadata failures from modelled writeback/crash histories."""

import contextlib
import datetime as dt
import errno
import fcntl
import os
import stat
import typing as typ
from functools import partial

import managed_podman_journal as journal
import pytest
from test_managed_podman import NOW, OBJECT, TOKEN, _another, _now
from test_managed_podman import intent as intent
from test_managed_podman import task as task

from rust_cleanup.errors import CleanupError

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


class SyncCase(typ.NamedTuple):
    """Specify the durable record, failing boundary and prior controller state."""

    record: str
    phase: str
    failure: type[Exception]
    recovery: bool = False
    confirmed: bool = False


@pytest.mark.parametrize(
    "case",
    [
        SyncCase("intent", "file", OSError),
        SyncCase("intent", "directory", CleanupError),
        SyncCase("retired", "file", OSError),
        SyncCase("retired", "directory", CleanupError),
        SyncCase("retired", "file", OSError, recovery=True),
        SyncCase("retired", "directory", CleanupError, recovery=True),
        SyncCase("retired", "file", OSError, confirmed=True),
        SyncCase("retired", "directory", CleanupError, confirmed=True),
    ],
)
def test_failed_record_sync_never_returns_admission_authority(
    task: Path, intent: dict, monkeypatch: pytest.MonkeyPatch, case: SyncCase
) -> None:
    """Actual owned metadata writes cannot skip file or containing-directory sync."""
    if case.recovery:
        with journal.controller(task, _now) as owned:
            owned.begin(intent)
            owned.created(TOKEN, OBJECT)
    with journal.controller(task, _now, recovery=case.recovery) as owned:
        if case.record == "retired" and not case.recovery:
            owned.begin(intent)
            owned.created(TOKEN, OBJECT)
        if case.confirmed:
            owned.retired(TOKEN, OBJECT, absent=True, quiescent=True)
            assert not owned.pending(), "the first confirmation was not established"
        actual = os.fsync

        def sync(descriptor: int) -> None:
            """Fail only this attempt's selected real descriptor before durability.

            Raises
            ------
            OSError
                At the injected file or directory synchronization point.
            """
            path = task / TOKEN
            selected = (
                [item for item in path.iterdir() if item.name.startswith(case.record)]
                if case.phase == "file"
                else [path]
            )
            opened = os.fstat(descriptor)
            if any(os.path.samestat(opened, item.stat()) for item in selected):
                message = "injected record sync failure"
                raise OSError(message)
            actual(descriptor)

        monkeypatch.setattr(os, "fsync", sync)
        action = (
            partial(owned.begin, intent)
            if case.record == "intent"
            else partial(owned.retired, TOKEN, OBJECT, absent=True, quiescent=True)
        )
        with pytest.raises(case.failure, match="injected record sync"):
            action()
        if case.confirmed:
            assert owned.pending() == (TOKEN,), "failed sync retained old authority"
            with pytest.raises(ValueError, match="unresolved"):
                owned.begin(_another(intent))
            assert not (task / ("f" * 32)).exists(), "failed sync published new intent"
    with (
        journal.controller(task, _now) as owned,
        pytest.raises(ValueError, match="unresolved"),
    ):
        owned.begin(_another(intent))
    monkeypatch.setattr(os, "fsync", actual)
    if case.record == "retired":
        with journal.controller(task, _now) as owned:
            assert owned.pending() == (TOKEN,), "sync retry restored authority"
            owned.retired(TOKEN, OBJECT, absent=True, quiescent=True)
            assert not owned.pending(), "fresh confirmation did not retire the attempt"


@pytest.mark.parametrize("when", ["empty", "before", "history", "validated"])
def test_clock_expiry_while_held_refuses_new_work(
    task: Path, intent: dict, monkeypatch: pytest.MonkeyPatch, when: str
) -> None:
    """Lease expiry after valid history cannot reuse an earlier admission clock."""
    instant = [NOW]
    with journal.controller(task, lambda: instant[0]) as owned:
        if when != "empty":
            owned.begin(intent)
            owned.created(TOKEN, OBJECT)
            owned.retired(TOKEN, OBJECT, absent=True, quiescent=True)
        assert not owned.pending(), "the history was not valid and resolved"
        if when in {"empty", "before"}:
            instant[0] += dt.timedelta(days=3)
        if when == "history":
            enumerate_directory = os.scandir

            @contextlib.contextmanager
            def scan(path: Path) -> cabc.Generator[cabc.Iterator[os.DirEntry[str]]]:
                """Expire the lease after enumeration.

                Yields
                ------
                Iterator
                    The original directory entries.
                """
                with enumerate_directory(path) as entries:
                    yield entries
                if path == task:
                    instant[0] = NOW + dt.timedelta(days=3)

            monkeypatch.setattr(os, "scandir", scan)
        if when == "validated":
            validate = journal.contract.retirement

            def checked(value: dict, original: dict) -> None:
                """Expire the lease only after the real retirement check."""
                validate(value, original)
                instant[0] += dt.timedelta(days=3)

            monkeypatch.setattr(journal.contract, "retirement", checked)
        with pytest.raises(ValueError, match="expired"):
            owned.begin(_another(intent))
        assert not (task / ("f" * 32)).exists(), "expired admission published an intent"


def test_cached_failed_writeback_cannot_confirm_a_restarted_controller(
    task: Path, intent: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A deterministic page-cache/loss model is separate from native crash proof."""
    actual = os.fsync
    failed = []

    def writeback(descriptor: int) -> None:
        """Report one modelled error while keeping cached bytes readable.

        Raises
        ------
        OSError
            The modelled first writeback failed; later sync returns success.
        """
        info = os.fstat(descriptor)
        path = task / TOKEN / "retired.json"
        matches = path.exists() and info.st_ino == path.stat().st_ino
        if matches and not failed:
            failed.append(True)
            raise OSError(errno.EIO, "modelled cached writeback failure")
        actual(descriptor)

    with journal.controller(task, _now) as owned:
        owned.begin(intent)
        owned.created(TOKEN, OBJECT)
        monkeypatch.setattr(os, "fsync", writeback)
        with pytest.raises(OSError, match="modelled cached"):
            owned.retired(TOKEN, OBJECT, absent=True, quiescent=True)
    record = task / TOKEN / "retired.json"
    assert record.read_bytes(), "the model did not leave readable cached bytes"
    with record.open("rb") as stream:
        os.fsync(stream.fileno())
    for lose_cached_bytes in (False, True):
        if lose_cached_bytes:
            # This is deliberate loss in an owned model, not a real power failure.
            record.unlink()
        with (
            journal.controller(task, _now) as owned,
            pytest.raises(ValueError, match="unresolved"),
        ):
            owned.begin(_another(intent))


def test_durability_uses_the_original_writable_description(
    task: Path, intent: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The old close-and-open-readonly sync cannot satisfy the writer boundary."""
    actual = os.fsync
    modes = []

    def sync(descriptor: int) -> None:
        """Observe real file access modes while retaining actual synchronization."""
        if stat.S_ISREG(os.fstat(descriptor).st_mode):
            modes.append(fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE)
        actual(descriptor)

    monkeypatch.setattr(os, "fsync", sync)
    with journal.controller(task, _now) as owned:
        owned.begin(intent)
        owned.created(TOKEN, OBJECT)
        owned.retired(TOKEN, OBJECT, absent=True, quiescent=True)
    assert modes == [os.O_WRONLY] * 3, "a writing description was lost before sync"


def test_exhausted_generations_revoke_prior_confirmation(
    task: Path, intent: dict
) -> None:
    """Eight historical generations are preserved; exhaustion cannot reuse authority."""
    with journal.controller(task, _now) as owned:
        owned.begin(intent)
        owned.created(TOKEN, OBJECT)
        for _ in range(8):
            owned.retired(TOKEN, OBJECT, absent=True, quiescent=True)
        with pytest.raises(ValueError, match="generations exhausted"):
            owned.retired(TOKEN, OBJECT, absent=True, quiescent=True)
        with pytest.raises(ValueError, match="unresolved"):
            owned.begin(_another(intent))
    assert len(list((task / TOKEN).glob("retired*.json"))) == 8, (
        "history was overwritten"
    )
