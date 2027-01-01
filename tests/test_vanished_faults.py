"""Discovery fails closed when it cannot confirm that something has gone.

Each test injects one fault into the checks behind the vanished count: the
root's identity, the second look at a path, and the inspection of a link.

The root's identity and the second look are injected through ``Probes``. Three
faults are patched instead, each a deliberate boundary the scan has no port
for: ``os.scandir`` for a listing that is refused, whoever runs the test;
``holding.is_holding`` for a change made between two steps of the walk; and
``Path.stat`` for the inspection of a link.
"""

import os
import shutil
import typing as typ
from pathlib import Path

import pytest

from rust_cleanup import holding
from rust_cleanup.discovery import scan_target_dirs
from rust_cleanup.scan_errors import REAL_PROBES, Probes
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


def _from_call(
    first: int,
    action: cabc.Callable[[], None],
    *,
    times: int = 99,
) -> Probes:
    """Return probes whose root identity runs ``action`` from call ``first``.

    The walk identifies its root once as it starts, once for each lost path it
    confirms, and once as it ends.

    Returns
    -------
    Probes
        The real probes, but for what ``action`` does or raises.
    """
    calls = [0]

    def identify(root: Path) -> tuple[int, int]:
        """Act, if this is one of the chosen calls, then answer truthfully.

        Returns
        -------
        tuple[int, int]
            What the real probe answered.
        """
        calls[0] += 1
        if first <= calls[0] < first + times:
            action()
        return REAL_PROBES.identify(root)

    return Probes(identify=identify)


def _restoring(call: int, away: Path, root: Path) -> Probes:
    """Return probes that put a root back for its ``call``-th identification.

    Returns
    -------
    Probes
        The real probes, after the rename.
    """
    return _from_call(call, lambda: away.rename(root) and None, times=1)


def _raise(error: OSError, path: Path) -> None:
    """Raise a copy of ``error`` naming ``path``.

    Raises
    ------
    OSError
        Always.
    """  # ruff: ignore[extraneous-docstring-exception] - raised by type.
    raise type(error)(error.errno, error.strerror, str(path))


def _looks(path: Path, *answers: OSError | None, then: OSError | None = None) -> Probes:
    """Return probes whose looks at ``path`` give ``answers`` and then ``then``.

    ``None`` stands for the real answer.

    Returns
    -------
    Probes
        The real probes, but for those looks.
    """
    left = list(answers)

    def look(asked: Path) -> object:
        """Raise the next scripted error for ``path``.

        Returns
        -------
        object
            The real answer otherwise.
        """
        if asked == path:
            error = left.pop(0) if left else then
            if error is not None:
                _raise(error, asked)
        return REAL_PROBES.look(asked)

    return Probes(look=look)


def _outcome(scan: DiscoveryScan) -> tuple[tuple[Path, ...], int, dict[str, int]]:
    """Return what a test here asserts about a scan.

    Returns
    -------
    tuple[tuple[pathlib.Path, ...], int, dict[str, int]]
        The targets, the vanished count and the failures by class.
    """
    return scan.targets, scan.vanished, dict(scan.causes)


@pytest.mark.parametrize(("error", "cause"), _ERRORS)
@pytest.mark.parametrize("asked", ["root-as-it-starts", "candidate-once-judged"])
def test_a_question_that_cannot_be_answered_is_a_classed_failure(
    tmp_path: Path, asked: str, error: OSError, cause: str
) -> None:
    """A root never identified keeps its targets; a candidate is dropped.

    A look that fails is not evidence that the candidate is still there.
    """
    root = tmp_path / "root"
    target = make_target(root, "kept", 1.0)
    if asked == "root-as-it-starts":
        probes = _from_call(1, lambda: _raise(error, root), times=1)
        expected = (target,)
    else:
        probes, expected = _looks(target, then=error), ()

    scan = scan_target_dirs(root, probes=probes)

    assert _outcome(scan) == (expected, 0, {cause: 1}), "the error must be kept"


@pytest.mark.parametrize(("error", "cause"), _ERRORS)
def test_a_closing_root_stat_that_fails_keeps_its_class(
    tmp_path: Path, error: OSError, cause: str
) -> None:
    """A root that cannot be asked at the end is not reported as missing."""
    root = tmp_path / "root"
    (root / "brief").mkdir(parents=True)

    scan = scan_target_dirs(root, probes=_from_call(2, lambda: _raise(error, root)))

    assert scan.causes == {cause: 1}, "the closing error must keep its class"


@pytest.mark.parametrize("replaced", [False, True], ids=["removed", "replaced"])
def test_a_root_lost_after_the_walk_is_caught_by_the_closing_check(
    tmp_path: Path,
    replaced: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - parametrized
) -> None:
    """The walk met no error, so only the last look can notice."""
    root = tmp_path / "root"
    make_target(root, "kept", 1.0)

    def losing() -> None:
        """Move the root away."""
        root.rename(tmp_path / "away")
        if replaced:
            root.mkdir()

    scan = scan_target_dirs(root, probes=_from_call(2, losing))

    assert scan.causes == {"missing": 1}, "the loss must be seen"


def test_a_closing_root_failure_counts_beside_one_below_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A child and the root refused alike are two failed inspections."""
    root = tmp_path / "root"
    brief = root / "brief"
    brief.mkdir(parents=True)
    error = _ERRORS[0][0]

    _once_listed(monkeypatch, brief, lambda: _refuse_listing(monkeypatch, brief, error))

    scan = scan_target_dirs(root, probes=_from_call(2, lambda: _raise(error, root)))

    assert scan.causes == {"denied": 2}, "each failed inspection must count"


def test_a_root_lost_and_restored_during_the_walk_is_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing is counted as vanished while the root is not the one listed."""
    root, away = tmp_path / "root", tmp_path / "away"
    brief = root / "brief"
    brief.mkdir(parents=True)
    _once_listed(monkeypatch, brief, lambda: root.rename(away) and None)
    # The third identification is the closing one.
    probes = _restoring(3, away, root)

    scan = scan_target_dirs(root, probes=probes)

    assert (scan.vanished, set(scan.causes)) == (0, {"missing"}), (
        "a skipped child must make the scan incomplete"
    )


def test_a_candidate_lost_with_its_root_is_not_counted_as_vanished(
    tmp_path: Path,
) -> None:
    """The same rule holds for the look that follows a judgement."""
    root, away = tmp_path / "root", tmp_path / "away"
    make_target(root, "kept", 1.0)
    probes = _restoring(3, away, root)

    scan = scan_target_dirs(
        root, mount_check=lambda _: root.rename(away) and None, probes=probes
    )

    assert _outcome(scan) == ((), 0, {"missing": 1}), "the loss must be a failure"


@pytest.mark.parametrize(
    "case",
    [
        # One not-found answer is not enough to call a candidate vanished.
        (False, (FileNotFoundError(2, "gone"),), None, "missing"),
        # The second look at a candidate that has gone must also be able to fail.
        (True, (None,), _ERRORS[0][0], "denied"),
    ],
    ids=["found-again", "second-look-refused"],
)
def test_a_judged_candidate_that_is_not_confirmed_gone_is_a_failure(
    tmp_path: Path,
    case: tuple[bool, tuple[OSError | None, ...], OSError | None, str],
) -> None:
    """It is looked at again, and dropped as a failure."""
    removed, answers, then, cause = case
    root = tmp_path / "root"
    target = make_target(root, "kept", 1.0)

    scan = scan_target_dirs(
        root,
        mount_check=lambda _: shutil.rmtree(target) if removed else None,
        probes=_looks(target, *answers, then=then),
    )

    assert _outcome(scan) == ((), 0, {cause: 1}), "the failure must be kept"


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
