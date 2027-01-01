"""Discovery fails closed when it cannot confirm that something has gone.

Each test injects one fault into the checks behind the vanished count: the
root's identity, the second look at a path, and the inspection of a link.
"""

import os
import shutil
import typing as typ
from pathlib import Path

import pytest

from rust_cleanup import holding
from rust_cleanup.discovery import scan_target_dirs
from rust_cleanup.scan_errors import ScanErrors
from tests.conftest import make_target

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.discovery import DiscoveryScan

_ERRORS = [
    (PermissionError(13, "denied"), "denied"),
    (OSError(5, "input/output error"), "io"),
]


def _fail(
    monkeypatch: pytest.MonkeyPatch,
    call: tuple[str, Path],
    error: OSError,
    *,
    times: int = 99,
) -> None:
    """Make ``Path.<method>`` raise ``error`` for ``path``, ``times`` times."""
    method, path = call
    real: cabc.Callable[..., object] = getattr(Path, method)
    left = [times]

    def failing(self: Path, *args: object, **kwargs: object) -> object:
        """Raise the injected error while any is left.

        Returns
        -------
        object
            The real answer for any other path or call.

        Raises
        ------
        OSError
            The injected error.
        """  # ruff: ignore[extraneous-docstring-exception] - raised by type.
        if self == path and left[0]:
            left[0] -= 1
            raise type(error)(error.errno, error.strerror, str(path))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, method, failing)


def _refuse_listing(
    monkeypatch: pytest.MonkeyPatch, path: Path, error: OSError
) -> None:
    """Make listing ``path`` raise ``error``, whoever runs the test."""
    real = os.scandir

    def refusing(asked: str) -> object:
        """Raise for ``path`` and list anything else.

        Returns
        -------
        object
            The real listing.

        Raises
        ------
        OSError
            The injected error.
        """  # ruff: ignore[extraneous-docstring-exception] - raised by type.
        if Path(asked) == path:
            raise type(error)(error.errno, error.strerror, str(path))
        return real(asked)

    monkeypatch.setattr(os, "scandir", refusing)


def _once_listed(
    monkeypatch: pytest.MonkeyPatch, listed: Path, action: cabc.Callable[[], None]
) -> None:
    """Run ``action`` as the walk, having listed ``listed``, checks it."""
    real = holding.is_holding

    def acting(path: Path) -> bool:
        """Act between two steps of the walk.

        Returns
        -------
        bool
            What the real check answered.
        """
        held = real(path)
        if path == listed:
            action()
        return held

    monkeypatch.setattr(holding, "is_holding", acting)


def _restore_before_close(
    monkeypatch: pytest.MonkeyPatch, away: Path, root: Path
) -> None:
    """Put a root renamed to ``away`` back just before the walk is closed."""
    real = ScanErrors.close

    def restoring(self: ScanErrors) -> None:
        """Restore the root, then close as usual."""
        away.rename(root)
        real(self)

    monkeypatch.setattr(ScanErrors, "close", restoring)


def _outcome(scan: DiscoveryScan) -> tuple[tuple[Path, ...], int, dict[str, int]]:
    """Return what a test here asserts about a scan.

    Returns
    -------
    tuple[tuple[pathlib.Path, ...], int, dict[str, int]]
        The targets, the vanished count and the failures by class.
    """
    return scan.targets, scan.vanished, dict(scan.causes)


@pytest.mark.parametrize(("error", "cause"), _ERRORS)
def test_a_root_whose_first_stat_fails_leaves_the_scan_incomplete(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error: OSError,
    cause: str,
) -> None:
    """The walk may succeed afterwards; the identity was never recorded."""
    root = tmp_path / "root"
    target = make_target(root, "kept", 1.0)
    _fail(monkeypatch, ("stat", root), error, times=1)

    scan = scan_target_dirs(root)

    assert _outcome(scan) == ((target,), 0, {cause: 1}), "the error must be kept"


@pytest.mark.parametrize(("error", "cause"), _ERRORS)
def test_a_closing_root_stat_that_fails_keeps_its_class(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error: OSError,
    cause: str,
) -> None:
    """A root that cannot be asked at the end is not reported as missing."""
    root = tmp_path / "root"
    brief = root / "brief"
    brief.mkdir(parents=True)
    _once_listed(monkeypatch, brief, lambda: _fail(monkeypatch, ("stat", root), error))

    scan = scan_target_dirs(root)

    assert scan.causes == {cause: 1}, "the closing error must keep its class"


@pytest.mark.parametrize("replaced", [False, True], ids=["removed", "replaced"])
def test_a_root_lost_after_the_walk_is_caught_by_the_closing_check(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    replaced: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - parametrized
) -> None:
    """The walk met no error, so only the last look can notice."""
    root = tmp_path / "root"
    make_target(root, "kept", 1.0)
    real = ScanErrors.close

    def losing(self: ScanErrors) -> None:
        """Move the root away, then close as usual."""
        root.rename(tmp_path / "away")
        if replaced:
            root.mkdir()
        real(self)

    monkeypatch.setattr(ScanErrors, "close", losing)

    assert scan_target_dirs(root).causes == {"missing": 1}, "the loss must be seen"


def test_a_closing_root_failure_counts_beside_one_below_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A child and the root refused alike are two failed inspections."""
    root = tmp_path / "root"
    brief = root / "brief"
    brief.mkdir(parents=True)
    error = _ERRORS[0][0]

    def refusing() -> None:
        """Refuse both the child's listing and the root's closing check."""
        _fail(monkeypatch, ("stat", root), error)
        _refuse_listing(monkeypatch, brief, error)

    _once_listed(monkeypatch, brief, refusing)

    scan = scan_target_dirs(root)

    assert scan.causes == {"denied": 2}, "each failed inspection must count"


def test_a_root_lost_and_restored_during_the_walk_is_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing is counted as vanished while the root is not the one listed."""
    root, away = tmp_path / "root", tmp_path / "away"
    brief = root / "brief"
    brief.mkdir(parents=True)
    _once_listed(monkeypatch, brief, lambda: root.rename(away) and None)
    _restore_before_close(monkeypatch, away, root)

    scan = scan_target_dirs(root)

    assert (scan.vanished, set(scan.causes)) == (0, {"missing"}), (
        "a skipped child must make the scan incomplete"
    )


def test_a_candidate_lost_with_its_root_is_not_counted_as_vanished(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same rule holds for the look that follows a judgement."""
    root, away = tmp_path / "root", tmp_path / "away"
    make_target(root, "kept", 1.0)
    _restore_before_close(monkeypatch, away, root)

    scan = scan_target_dirs(root, mount_check=lambda _: root.rename(away) and None)

    assert _outcome(scan) == ((), 0, {"missing": 1}), "the loss must be a failure"


@pytest.mark.parametrize(("error", "cause"), _ERRORS)
def test_a_judged_candidate_that_cannot_be_looked_at_is_dropped(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error: OSError,
    cause: str,
) -> None:
    """A look that fails is not evidence that the candidate is still there."""
    root = tmp_path / "root"
    target = make_target(root, "kept", 1.0)

    scan = scan_target_dirs(
        root, mount_check=lambda _: _fail(monkeypatch, ("lstat", target), error)
    )

    assert _outcome(scan) == ((), 0, {cause: 1}), "it must never be accepted"


def test_a_judged_candidate_found_again_is_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One not-found answer is not enough to call a candidate vanished."""
    root = tmp_path / "root"
    target = make_target(root, "kept", 1.0)
    gone = FileNotFoundError(2, "gone")

    scan = scan_target_dirs(
        root,
        mount_check=lambda _: _fail(monkeypatch, ("lstat", target), gone, times=1),
    )

    assert _outcome(scan) == ((), 0, {"missing": 1}), "it must be a failure"


def test_a_judged_candidate_that_has_gone_is_looked_at_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The second look must also be able to fail."""
    root = tmp_path / "root"
    target = make_target(root, "kept", 1.0)

    def removing(_: Path) -> None:
        """Remove the candidate and refuse the second look at it."""
        shutil.rmtree(target)
        real = Path.lstat

        def second(self: Path) -> object:
            """Answer the first look truthfully, then refuse.

            Returns
            -------
            object
                The real answer.
            """
            try:
                return real(self)
            finally:
                if self == target:
                    _fail(monkeypatch, ("lstat", target), _ERRORS[0][0])

        monkeypatch.setattr(Path, "lstat", second)

    scan = scan_target_dirs(root, mount_check=removing)

    assert _outcome(scan) == ((), 0, {"denied": 1}), "the refusal must be kept"


@pytest.mark.parametrize(("error", "cause"), _ERRORS)
def test_a_link_that_cannot_be_inspected_keeps_the_class_of_its_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error: OSError,
    cause: str,
) -> None:
    """The failure counters name the cause for links too."""
    root = tmp_path / "root"
    root.mkdir()
    (root / "linked").symlink_to(tmp_path)
    _fail(monkeypatch, ("stat", root / "linked" / ".rustc_info.json"), error)

    scan = scan_target_dirs(root)

    assert scan.causes == {cause: 1}, "the link's error must keep its class"
