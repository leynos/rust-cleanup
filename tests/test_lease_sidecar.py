"""A unit sidecar is written once, and rewritten only when it is not right.

Every build start takes a lease, so publication that syncs each time makes
each build wait for the disk.
"""

import errno
import os
import stat
import threading
import typing as typ

import pytest
from lease_support import make_unit

from rust_cleanup import lease_sidecar
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def _counted(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Note every write and sync made through ``os``.

    Returns
    -------
    list[str]
        The names of the calls, in order.
    """
    calls: list[str] = []
    for name in ("write", "fsync"):
        real = getattr(os, name)

        def noting(
            *args: object,
            _name: str = name,
            _real: cabc.Callable[..., object] = real,
        ) -> object:
            """Note the call and make it.

            Returns
            -------
            object
                What the real call returns.
            """
            calls.append(_name)
            return _real(*args)

        monkeypatch.setattr(os, name, noting)
    return calls


def _take(registry: LeaseRegistry, unit: Path) -> None:
    """Acquire a shared lease and give it back."""
    status, lease = registry.acquire_shared(unit, wait=False)
    assert status is LeaseStatus.ACQUIRED, "the lease was refused"
    assert lease is not None, "no holder"
    lease.release()


def test_a_second_acquisition_neither_writes_nor_syncs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The sidecar from the first is read and left alone."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")
    _take(registry, unit)
    sidecar = registry.directory / f"{lease_sidecar.digest(unit)}.unit"
    before = sidecar.stat()
    calls = _counted(monkeypatch)

    _take(registry, unit)

    assert not calls, "the second acquisition wrote or synced"
    after = sidecar.stat()
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns), (
        "the sidecar was replaced"
    )


def _assert_complete(directory: Path, unit: Path) -> None:
    """Assert the sidecar of ``unit`` is a whole regular file, with no leftover."""
    sidecar = directory / f"{lease_sidecar.digest(unit)}.unit"
    assert stat.S_ISREG(sidecar.lstat().st_mode), "it is not a regular file"
    expected = os.fsencode(str(unit)) + b"\n"
    assert sidecar.read_bytes() == expected, "the content is incomplete or wrong"
    assert not list(directory.glob(".*.tmp")), "a temporary was left"


def _published(directory: Path) -> tuple[Path, Path]:
    """Publish the sidecar of a new unit.

    Returns
    -------
    tuple[pathlib.Path, pathlib.Path]
        The unit and its sidecar.
    """
    unit = make_unit(directory, "build-tree")
    outcome = lease_sidecar.publish_unit(directory, unit)
    assert outcome is lease_sidecar.Publication.PUBLISHED, "not published"
    return unit, directory / f"{lease_sidecar.digest(unit)}.unit"


def _assert_written_again(
    monkeypatch: pytest.MonkeyPatch, directory: Path, unit: Path
) -> None:
    """Publish ``unit``, and assert that its sidecar was written and synced."""
    calls = _counted(monkeypatch)

    published = lease_sidecar.publish_unit(directory, unit)

    assert published is lease_sidecar.Publication.PUBLISHED, "not written again"
    assert "fsync" in calls, "what was there was relied on"
    _assert_complete(directory, unit)


def _linked(sidecar: Path, content: bytes) -> None:
    """Leave a link to a file that holds the right content."""
    elsewhere = sidecar.with_name("elsewhere")
    elsewhere.write_bytes(content)
    sidecar.symlink_to(elsewhere)


@pytest.mark.parametrize(
    "damage",
    [
        pytest.param(lambda _sidecar, _content: None, id="missing"),
        pytest.param(lambda sidecar, _c: sidecar.write_bytes(b""), id="empty"),
        pytest.param(lambda sidecar, c: sidecar.write_bytes(c[:-1]), id="short"),
        pytest.param(lambda sidecar, c: sidecar.write_bytes(c + b"x"), id="long"),
        pytest.param(lambda sidecar, c: sidecar.write_bytes(c[::-1]), id="other"),
        pytest.param(_linked, id="symlink"),
        pytest.param(lambda sidecar, _c: os.mkfifo(sidecar), id="fifo"),
    ],
)
def test_a_damaged_sidecar_is_written_again(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    damage: cabc.Callable[[Path, bytes], object],
) -> None:
    """Anything but our own file with exactly the right bytes is replaced."""
    unit = make_unit(tmp_path, "build-tree")
    content = os.fsencode(str(unit)) + b"\n"
    sidecar = tmp_path / f"{lease_sidecar.digest(unit)}.unit"
    damage(sidecar, content)

    _assert_written_again(monkeypatch, tmp_path, unit)


def test_a_sidecar_that_cannot_be_read_is_written_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The open is refused here, as a mode of zero does not refuse root."""
    unit, sidecar = _published(tmp_path)
    real = os.open

    def refusing(
        path: str | Path, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        """Refuse to open the sidecar, and open anything else.

        Returns
        -------
        int
            The descriptor.

        Raises
        ------
        PermissionError
            For the sidecar.
        """
        if path == sidecar:
            raise PermissionError(errno.EACCES, "refused", str(path))
        return real(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", refusing)

    _assert_written_again(monkeypatch, tmp_path, unit)


def test_a_sidecar_of_another_owner_is_written_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Right bytes in a file that is not ours are not relied on."""
    unit, _ = _published(tmp_path)
    owner = os.geteuid()
    monkeypatch.setattr(os, "geteuid", lambda: owner + 1)
    calls = _counted(monkeypatch)

    lease_sidecar.publish_unit(tmp_path, unit)

    assert "fsync" in calls, "another owner's file was accepted"


def test_a_directory_in_the_way_is_reported_not_raised(tmp_path: Path) -> None:
    """Publication stays advisory when it cannot replace what is there."""
    unit = make_unit(tmp_path, "build-tree")
    (tmp_path / f"{lease_sidecar.digest(unit)}.unit").mkdir()

    outcome = lease_sidecar.publish_unit(tmp_path, unit)

    assert outcome is lease_sidecar.Publication.FAILED, "a directory passed"


def _refused(*_args: object, **_kwargs: object) -> typ.NoReturn:
    """Fail as a full or read-only filesystem would.

    Raises
    ------
    OSError
        Always.
    """
    raise OSError(errno.ENOSPC, "refused")


@pytest.mark.parametrize(
    ("fault", "step"),
    [
        (("rust_cleanup.lease_sidecar.open_temporary", lambda *_a: None), "create"),
        (("rust_cleanup.lease_sidecar.write_all", lambda *_a: False), "write"),
        (("os.fsync", _refused), "sync"),
        (("os.replace", _refused), "replace"),
    ],
    ids=["create", "write", "sync", "replace"],
)
def test_a_failure_names_the_digest_and_the_step(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: tuple[str, cabc.Callable[..., object]],
    step: str,
) -> None:
    """Whoever is told learns which unit and where, never its path."""
    unit = make_unit(tmp_path, "build-tree")
    monkeypatch.setattr(*fault)
    told: list[tuple[str, str]] = []

    outcome = lease_sidecar.publish_unit(
        tmp_path, unit, on_failure=lambda *words: told.append(words)
    )

    assert outcome is lease_sidecar.Publication.FAILED, "the failure was not said"
    assert told == [(lease_sidecar.digest(unit), step)], f"misreported: {told}"
    assert not list(tmp_path.glob(".*.tmp")), "a temporary was left"


def test_a_right_sidecar_is_answered_as_unchanged(tmp_path: Path) -> None:
    """Nothing failed, so nobody is told."""
    unit, _ = _published(tmp_path)
    told: list[tuple[str, str]] = []

    outcome = lease_sidecar.publish_unit(
        tmp_path, unit, on_failure=lambda *words: told.append(words)
    )

    assert outcome is lease_sidecar.Publication.UNCHANGED, "it was written again"
    assert not told, "a right sidecar was reported"


def test_concurrent_first_publications_both_end_complete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both have written before either is put in place."""
    unit = make_unit(tmp_path, "build-tree")
    both = threading.Barrier(2, timeout=30)
    real = os.fsync

    def meet_then_sync(descriptor: int) -> None:
        """Wait for the other writer, then sync."""
        both.wait()
        real(descriptor)

    monkeypatch.setattr(os, "fsync", meet_then_sync)
    results: list[lease_sidecar.Publication] = []
    writers = [
        threading.Thread(
            target=lambda: results.append(lease_sidecar.publish_unit(tmp_path, unit))
        )
        for _ in range(2)
    ]
    for writer in writers:
        writer.start()
    for writer in writers:
        writer.join(60)

    assert results == [lease_sidecar.Publication.PUBLISHED] * 2, (
        f"one failed: {results}"
    )
    _assert_complete(tmp_path, unit)


def test_a_short_read_of_a_longer_file_is_not_believed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first part of a file being right says nothing about the rest."""
    unit, sidecar = _published(tmp_path)
    whole = sidecar.stat().st_size
    with sidecar.open("ab") as longer:
        longer.write(b"trailing")
    real = os.read
    monkeypatch.setattr(
        os, "read", lambda descriptor, size: real(descriptor, min(size, whole))
    )

    lease_sidecar.publish_unit(tmp_path, unit)

    _assert_complete(tmp_path, unit)
