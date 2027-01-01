"""A directory that vanishes during the walk must not refuse the sweep.

Each test removes a real directory between two steps of discovery, by wrapping
the check the walk makes on every name it has just listed, or the mount check it
makes on a candidate it has just judged.
"""

import os
import shutil
import typing as typ
from pathlib import Path

import pytest

from rust_cleanup import cli, holding
from rust_cleanup.discovery import scan_target_dirs
from rust_cleanup.sweep_discovery import scan_roots
from tests.conftest import InactiveBuilds, make_target, recorded_lines

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _remove_once_listed(
    monkeypatch: pytest.MonkeyPatch, listed: Path, doomed: Path
) -> None:
    """Remove ``doomed`` as the walk, having listed ``listed``, checks it."""
    real = holding.is_holding

    def removing(path: Path) -> bool:
        """Remove the directory between two steps of the walk.

        Returns
        -------
        bool
            What the real check answered.
        """
        held = real(path)
        if path == listed:
            shutil.rmtree(doomed)
        return held

    monkeypatch.setattr(holding, "is_holding", removing)


def _tree(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Build a root holding a short-lived directory and a target.

    Returns
    -------
    tuple[Path, Path, Path]
        The root, the short-lived directory and the target.
    """
    root = tmp_path / "root"
    brief = root / "brief"
    brief.mkdir(parents=True)
    return root, brief, make_target(root, "kept", 1.0)


def test_a_subdirectory_removed_after_listing_is_counted_as_vanished(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The scan completes and still finds the other targets."""
    root, brief, target = _tree(tmp_path)
    _remove_once_listed(monkeypatch, brief, brief)

    scan = scan_target_dirs(root)

    assert scan.complete, "a removed directory must not stop the scan"
    assert scan.vanished == 1, "it must be counted as vanished"
    assert scan.targets == (target,), "the other target must still be found"


def test_a_root_removed_during_the_walk_makes_the_scan_incomplete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its children look vanished, but the root's own loss is a failure."""
    root, brief, _ = _tree(tmp_path)
    _remove_once_listed(monkeypatch, brief, root)

    scan = scan_target_dirs(root)

    assert not scan.complete, "losing the root must make the scan incomplete"
    assert (scan.vanished, set(scan.causes)) == (0, {"missing"}), (
        "the loss must be a missing-path failure, with nothing counted as vanished"
    )


def test_a_root_replaced_during_the_walk_makes_the_scan_incomplete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new directory under the old name is not the root that was listed."""
    root, brief, _ = _tree(tmp_path)
    real = holding.is_holding

    def replacing(path: Path) -> bool:
        """Swap the root for a new directory of the same name.

        Returns
        -------
        bool
            What the real check answered.
        """
        held = real(path)
        if path == brief:
            root.rename(tmp_path / "elsewhere")
            root.mkdir()
        return held

    monkeypatch.setattr(holding, "is_holding", replacing)

    assert not scan_target_dirs(root).complete, (
        "a replaced root must make the scan incomplete"
    )


def test_a_root_that_never_existed_is_still_one_failure(tmp_path: Path) -> None:
    """Only a path below a root can vanish."""
    scan = scan_target_dirs(tmp_path / "absent")

    assert (scan.failures, scan.vanished, scan.causes) == (1, 0, {"missing": 1}), (
        "a missing root must stay a failure"
    )


def test_a_candidate_removed_during_inspection_is_never_accepted(
    tmp_path: Path,
) -> None:
    """A passing judgement about a directory that has gone is dropped."""
    root, _, target = _tree(tmp_path)

    scan = scan_target_dirs(root, mount_check=shutil.rmtree)

    assert not target.exists(), "the hook must have removed the candidate"
    assert (scan.targets, scan.omissions, scan.vanished) == ((), (), 1), (
        "a vanished candidate must be dropped"
    )
    assert scan.complete, "and must not make the scan incomplete"


def test_nothing_inside_a_candidate_that_keeps_losing_paths_is_offered(
    tmp_path: Path,
) -> None:
    """A second loss inside it drops the candidate and fails the scan."""
    root, _, target = _tree(tmp_path)
    make_target(target, "nested", 1.0)

    def losing(directory: Path) -> None:
        """Report a path inside the candidate as gone.

        Raises
        ------
        FileNotFoundError
            Always.
        """
        raise FileNotFoundError(2, "gone", str(directory / "gone"))

    scan = scan_target_dirs(root, mount_check=losing)

    assert (scan.targets, scan.causes) == ((), {"missing": 1}), (
        "nothing inside may be offered, and the scan must be incomplete"
    )


def test_a_candidate_that_loses_one_path_is_judged_again(tmp_path: Path) -> None:
    """The loss is counted and the candidate is still offered."""
    root, _, target = _tree(tmp_path)
    judged: list[Path] = []

    def losing_once(directory: Path) -> str | None:
        """Report a path inside as gone, then answer that something is mounted.

        Returns
        -------
        str | None
            The second judgement's reason to omit the candidate.

        Raises
        ------
        FileNotFoundError
            On the first call.
        """
        judged.append(directory)
        if len(judged) == 1:
            raise FileNotFoundError(2, "gone", str(directory / "gone"))
        return "mounted"

    scan = scan_target_dirs(root, mount_check=losing_once)

    assert judged == [target, target], "the candidate must be judged again"
    assert (scan.targets, scan.vanished, scan.complete) == ((), 1, True), (
        "the second judgement must decide"
    )
    assert [omission.reason for omission in scan.omissions] == ["mounted"], (
        "its reason to omit must be kept"
    )


@pytest.mark.parametrize(
    ("error", "cause"),
    [
        (PermissionError(13, "denied"), "denied"),
        (OSError(5, "input/output error"), "io"),
        (OSError(116, "stale file handle"), "stale"),
        (FileNotFoundError(2, "still there"), "missing"),
        (OSError(40, "too many links"), "other"),
    ],
)
def test_every_other_error_is_a_failure_with_its_class(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error: OSError,
    cause: str,
) -> None:
    """An existing directory that cannot be listed is never called vanished."""
    root, brief, _ = _tree(tmp_path)
    real: cabc.Callable[..., object] = os.scandir

    def failing(path: str) -> object:
        """Raise the case's error for the short-lived directory.

        Returns
        -------
        object
            The real listing of any other directory.
        """
        if Path(path) == brief:
            raise type(error)(error.errno, error.strerror, path)
        return real(path)

    monkeypatch.setattr(os, "scandir", failing)

    scan = scan_target_dirs(root)

    assert (scan.failures, scan.vanished, scan.causes) == (1, 0, {cause: 1}), (
        "an existing path must be a classed failure"
    )


def test_an_error_other_than_not_found_is_a_failure_even_on_a_gone_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stale handle stays a failure although the directory is absent."""
    root, brief, _ = _tree(tmp_path)
    real: cabc.Callable[..., object] = os.scandir

    def failing(path: str) -> object:
        """Remove the short-lived directory, then report a stale handle.

        Returns
        -------
        object
            The real listing of any other directory.

        Raises
        ------
        OSError
            For the short-lived directory.
        """
        if Path(path) == brief:
            brief.rmdir()
            raise OSError(116, "stale file handle", path)
        return real(path)

    monkeypatch.setattr(os, "scandir", failing)

    scan = scan_target_dirs(root)

    assert (scan.vanished, scan.causes) == (0, {"stale": 1}), "it must be a failure"


def test_failures_of_one_class_are_counted_across_directories_and_roots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Three refused listings, two of them in one root, count as three."""
    roots = (tmp_path / "one", tmp_path / "two")
    refused = {roots[0] / "a", roots[0] / "b", roots[1] / "c"}
    for directory in refused:
        directory.mkdir(parents=True)
    real: cabc.Callable[..., object] = os.scandir

    def denying(path: str) -> object:
        """Refuse to list the chosen directories.

        Returns
        -------
        object
            The real listing of any other directory.

        Raises
        ------
        PermissionError
            For a chosen directory.
        """
        if Path(path) in refused:
            raise PermissionError(13, "denied", path)
        return real(path)

    monkeypatch.setattr(os, "scandir", denying)

    scan = scan_roots(roots)

    assert (scan.failures, scan.causes) == (3, {"denied": 3}), "each must count"


def test_vanished_paths_are_added_up_across_roots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One directory removed below each of two roots counts as two."""
    roots = (tmp_path / "one", tmp_path / "two")
    briefs = tuple(root / "brief" for root in roots)
    for brief in briefs:
        brief.mkdir(parents=True)
        _remove_once_listed(monkeypatch, brief, brief)

    scan = scan_roots(roots)

    assert (scan.vanished, scan.complete) == (2, True), "each root must count"


@pytest.mark.parametrize("vanishing", [True, False], ids=["vanished", "unreadable"])
def test_a_sweep_deletes_past_a_vanished_directory_but_not_an_unreadable_one(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    vanishing: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - parametrized
) -> None:
    """The discovery event records the count or the class, never a path."""
    root, brief, target = _tree(tmp_path)
    if vanishing:
        _remove_once_listed(monkeypatch, brief, brief)
    else:
        real = os.scandir

        def denying(path: str) -> object:
            """Refuse to list the short-lived directory.

            Returns
            -------
            object
                The real listing of any other directory.

            Raises
            ------
            PermissionError
                For the short-lived directory.
            """
            if Path(path) == brief:
                raise PermissionError(13, "denied", path)
            return real(path)

        monkeypatch.setattr(os, "scandir", denying)

    status = cli.main(
        ["--verbose", str(root)],
        usage_getter=lambda _: 50.0,
        active_build_detector=InactiveBuilds(),
    )

    captured = capsys.readouterr()
    finish = next(
        record
        for record in recorded_lines(captured.err)
        if record["operation"] == "discovery"
    )
    assert target.exists() is not vanishing, "only the vanished case may delete"
    assert status == (0 if vanishing else 1), "only the unreadable case may fail"
    assert finish["vanished"] == int(vanishing), "the event must count vanished paths"
    assert finish.get("failed_denied", 0) == int(not vanishing), (
        "the event must count the failure class"
    )
    assert str(brief) not in str(finish), "the event must not name the path"
