"""What is asked again, what is classed, and the one interval left open.

The property covers how one reported error is classed. The scripted cases
cover a candidate listed again, an entry whose kind cannot be asked, and a
root that is away between the two looks, which is accepted.
"""

import errno
import shutil
import tempfile
from pathlib import Path

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from rust_cleanup.cargo_layout import OMIT_SOURCE
from rust_cleanup.discovery import scan_target_dirs
from rust_cleanup.scan_errors import (
    REAL_PROBES,
    ListedRoot,
    Probes,
    failure_of,
    list_root,
    vanish_failure,
)
from tests.conftest import make_target
from tests.test_vanished_faults import (
    _ERRORS,
    _fail,
    _once_listed,
    _outcome,
    _restoring,
)

_CLASSES = {
    errno.ENOENT: "missing",
    errno.EACCES: "denied",
    errno.EPERM: "denied",
    errno.ESTALE: "stale",
    errno.EIO: "io",
    errno.EBUSY: "other",
}


@example(code=errno.ENOENT, present=False, root_state="same")
@example(code=errno.ENOENT, present=True, root_state="same")
@example(code=errno.ENOENT, present=False, root_state="replaced")
@given(
    code=st.sampled_from(sorted(_CLASSES)),
    present=st.booleans(),
    root_state=st.sampled_from(["same", "replaced", "gone"]),
)
def test_only_a_confirmed_loss_below_the_same_root_is_vanished(
    code: int,
    present: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - generated
    root_state: str,
) -> None:
    """Every other answer is a failure in its own class."""
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch) / "root"
        path = root / "entry"
        root.mkdir()
        if present:
            path.mkdir()
        listed = list_root(root, REAL_PROBES.identify)
        if root_state != "same":
            root.rename(Path(scratch) / "away")
        if root_state == "replaced":
            root.mkdir()
            if present:
                path.mkdir()

        error = OSError(code, "injected", str(path))
        failure = failure_of(error, listed, REAL_PROBES)

    # A path that went with its root is not found either.
    found = present and root_state != "gone"
    lost = code == errno.ENOENT and not found and root_state == "same"
    expected = None if lost else _CLASSES[code]
    assert failure == expected, f"misclassified: {code=} {present=} {root_state=}"


def test_the_root_itself_is_never_vanished() -> None:
    """Not even when both questions would let a path below it vanish."""

    def gone(path: Path) -> object:
        """Answer that nothing is there.

        Raises
        ------
        FileNotFoundError
            Always.
        """
        raise FileNotFoundError(errno.ENOENT, "gone", str(path))

    listed = ListedRoot(Path("/srv"), (1, 2))
    probes = Probes(identify=lambda _: (1, 2), look=gone)

    assert vanish_failure(listed.path, listed, probes) == "missing", "it vanished"


def test_a_root_away_between_the_two_checks_is_accepted_as_vanished(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The documented limit: one sweep can miss a target, and nothing more.

    The root is away for the walk error and the look at the path, and back for
    the look at the root. No order of two looks closes that interval.
    """
    root, away = tmp_path / "root", tmp_path / "away"
    brief = root / "outer" / "brief"
    missed = make_target(brief, "missed", 1.0)
    kept = make_target(root, "kept", 1.0)
    _once_listed(monkeypatch, brief, lambda: root.rename(away) and None)
    # The second identification confirms the lost path; the root is back for it.
    scan = scan_target_dirs(root, probes=_restoring(2, away, root))

    assert _outcome(scan) == ((kept,), 1, {}), "the interval is not detected"
    assert scan.complete, "the scan is taken as complete"
    assert missed.is_dir(), "the missed target is left where it was"


def test_a_candidate_is_listed_again_before_its_second_judgement(
    tmp_path: Path,
) -> None:
    """What appeared while the first judgement failed must be seen."""
    root = tmp_path / "root"
    target = make_target(root, "changing", 1.0)
    nested = make_target(target, "nested", 1.0)
    profile = target / "debug"
    profile.mkdir()

    def changing(path: Path) -> None:
        """Lose the profile and gain a source marker, once.

        Raises
        ------
        FileNotFoundError
            As the judgement would for the lost profile.
        """
        if path == target and profile.exists():
            profile.rmdir()
            (target / "Cargo.toml").touch()
            raise FileNotFoundError(2, "gone", str(profile / "deps"))

    scan = scan_target_dirs(root, mount_check=changing)

    assert scan.targets == (nested,), "the refused candidate was not descended into"
    assert [(o.path, o.reason) for o in scan.omissions] == [(target, OMIT_SOURCE)], (
        "the source marker was not seen"
    )
    assert scan.complete, "one loss and a clean second look is not a failure"


def _tree_asking(tmp_path: Path, where: str) -> tuple[Path, Path]:
    """Make a root whose scan asks what one entry is.

    Returns
    -------
    tuple[pathlib.Path, pathlib.Path]
        The root, and the entry: a linked ``target``, or a target's profile.
    """
    root = tmp_path / "root"
    if where == "link":
        root.mkdir()
        asked = root / "target"
        asked.symlink_to(tmp_path, target_is_directory=True)
    else:
        asked = root / "target" / "debug"
        (asked / "deps").mkdir(parents=True)
        (root / "target" / ".rustc_info.json").write_text("{}", encoding="utf-8")
    return root, asked


@pytest.mark.parametrize("failure", _ERRORS, ids=["denied", "io"])
@pytest.mark.parametrize("where", ["profile", "link"])
def test_a_kind_that_cannot_be_asked_is_a_classed_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    where: str,
    failure: tuple[OSError, str],
) -> None:
    """An error asking what an entry is must not read as "not that kind"."""
    error, cause = failure
    root, asked = _tree_asking(tmp_path, where)
    _fail(monkeypatch, ("lstat", asked), error)

    scan = scan_target_dirs(root)

    assert (scan.targets, dict(scan.causes)) == ((), {cause: 1}), (
        "the failure was swallowed"
    )


@pytest.mark.parametrize("where", ["profile", "link"])
def test_an_entry_gone_when_its_kind_is_asked_is_vanished(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    """A lost entry goes through the vanished rule, not into silence."""
    root, asked = _tree_asking(tmp_path, where)
    real = Path.lstat
    gone = [False]

    def removing(self: Path) -> object:
        """Remove the entry as it is first asked about.

        Returns
        -------
        object
            The real answer.
        """
        if self == asked and not gone[0]:
            gone[0] = True
            if asked.is_symlink():
                asked.unlink()
            else:
                shutil.rmtree(asked)
        return real(self)

    monkeypatch.setattr(Path, "lstat", removing)

    scan = scan_target_dirs(root)

    assert gone[0], "the entry was never asked about"
    assert not scan.causes, "a confirmed loss is not a failure"
    assert scan.vanished == 1, "the loss was not counted"
