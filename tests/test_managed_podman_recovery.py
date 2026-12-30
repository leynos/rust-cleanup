"""Distinguish actual metadata failures from modelled writeback/crash histories."""

import datetime as dt
import errno
import fcntl
import functools
import os
import stat
import typing as typ

import managed_podman_journal as journal
import pytest
from test_managed_podman import NOW, OBJECT, TOKEN, _another, _now
from test_managed_podman import intent as intent
from test_managed_podman import task as task

from rust_cleanup.errors import CleanupError

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    "case",
    [
        ("intent", "file", OSError),
        ("intent", "directory", CleanupError),
        ("retired", "file", OSError),
        ("retired", "directory", CleanupError),
        ("retired-recovery", "file", OSError),
        ("retired-recovery", "directory", CleanupError),
        ("retired-again", "file", OSError),
        ("retired-again", "directory", CleanupError),
    ],
)
def test_failed_record_sync_never_returns_admission_authority(
    task: Path,
    intent: dict,
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, str, type[Exception]],
) -> None:
    """Actual owned metadata writes cannot skip file or containing-directory sync."""
    kind, phase, failure = case
    record_kind = kind.split("-")[0]
    is_recovery = kind.endswith("-recovery")
    if is_recovery:
        with journal.controller(task, _now) as owned:
            owned.begin(intent)
            owned.created(TOKEN, OBJECT)
    with journal.controller(task, _now, recovery=is_recovery) as owned:
        if record_kind == "retired" and not is_recovery:
            owned.begin(intent)
            owned.created(TOKEN, OBJECT)
        if kind.endswith("-again"):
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
                [item for item in path.iterdir() if item.name.startswith(record_kind)]
                if phase == "file"
                else [path]
            )
            opened = os.fstat(descriptor)
            if any(
                (opened.st_dev, opened.st_ino)
                == (item.stat().st_dev, item.stat().st_ino)
                for item in selected
            ):
                message = "injected record sync failure"
                raise OSError(message)
            actual(descriptor)

        monkeypatch.setattr(os, "fsync", sync)
        action = (
            functools.partial(owned.begin, intent)
            if record_kind == "intent"
            else functools.partial(
                owned.retired, TOKEN, OBJECT, absent=True, quiescent=True
            )
        )
        with pytest.raises(failure, match="injected record sync"):
            action()
        if kind.endswith("-again"):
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
    if record_kind == "retired":
        with journal.controller(task, _now) as owned:
            assert owned.pending() == (TOKEN,), "sync retry restored authority"
            owned.retired(TOKEN, OBJECT, absent=True, quiescent=True)
            assert not owned.pending(), "fresh confirmation did not retire the attempt"


@pytest.mark.parametrize("when", ["empty", "before", "history"])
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
        if when == "history":
            history = owned.pending

            def delayed_history() -> tuple[str, ...]:
                """Return valid history after advancing the deterministic clock.

                Returns
                -------
                tuple
                    The real history, before the admission clock is re-read.
                """
                result = history()
                instant[0] += dt.timedelta(days=3)
                return result

            monkeypatch.setattr(owned, "pending", delayed_history)
        else:
            instant[0] += dt.timedelta(days=3)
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
            owned.begin(_another(intent))
        with pytest.raises(ValueError, match="generations exhausted"):
            owned.retired(TOKEN, OBJECT, absent=True, quiescent=True)
        with pytest.raises(ValueError, match="unresolved"):
            owned.begin(_another(intent))
    assert len(list((task / TOKEN).glob("retired*.json"))) == 8, (
        "history was overwritten"
    )


@pytest.mark.parametrize("created", [False, True])
def test_retirement_requires_live_creation_record(
    task: Path, intent: dict, *, created: bool
) -> None:
    """Never interpret a stray retirement or lost creation as usable history."""
    with journal.controller(task, _now) as owned:
        directory = task / owned.begin(intent)
        if created:
            owned.created(TOKEN, OBJECT)
            owned.retired(TOKEN, OBJECT, absent=True, quiescent=True)
            (directory / "created.json").unlink()
        else:
            (directory / "retired-4.json").write_bytes(b"{}")
        reason = "missing historical record" if created else "without creation"
        with pytest.raises(ValueError, match=reason):
            owned.pending()


def test_missing_confirmed_attempt_refuses_admission(task: Path, intent: dict) -> None:
    """Losing the directory must not free another generation in a live journal."""
    with journal.controller(task, _now) as owned:
        owned.begin(intent)
        owned.created(TOKEN, OBJECT)
        owned.retired(TOKEN, OBJECT, absent=True, quiescent=True)
        (task / TOKEN).rename(task.parent / "moved")
        with pytest.raises(ValueError, match="missing confirmed"):
            owned.begin(_another(intent))


@pytest.mark.parametrize("lost", ["record", "attempt", "intact"])
def test_confirmation_checks_other_attempts(
    task: Path, intent: dict, lost: str
) -> None:
    """Pending siblings may be confirmed in either order, missing ones may not."""
    with journal.controller(task, _now) as owned:
        first = owned.begin(intent)
        owned.created(first, OBJECT)
        owned.retired(first, OBJECT, absent=True, quiescent=True)
        second = owned.begin(_another(intent))
        owned.created(second, OBJECT)
    with journal.controller(task, _now) as fresh:
        if lost == "intact":
            pending = {first, second}
            assert set(fresh.pending()) == pending, "inherited a confirmation"
            for token in (second, first):
                fresh.retired(token, OBJECT, absent=True, quiescent=True)
                pending.remove(token)
                assert set(fresh.pending()) == pending, "incorrect pending history"
            return
        if lost == "record":
            (task / first / "retired.json").unlink()
        else:
            (task / first).rename(task.parent / "lost")
        with pytest.raises(ValueError, match="missing"):
            fresh.retired(second, OBJECT, absent=True, quiescent=True)
        assert not (task / second / "retired.json").exists(), "wrote a confirmation"
        assert second not in fresh.confirmed, "accepted incomplete history"
